import io
import json
from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app.adapters.cv_files import read_cv_text
from app.adapters.profile_parsing import AiProfileParser
from app.api.job_dependencies import provide_background_tasks, provide_cv_launcher
from app.core.errors import CvImportError
from app.db.models import current_time
from app.jobs import BackgroundCvLauncher
from app.main import app
from app.modules.background import BackgroundTask, TaskBoard, TaskState
from app.modules.profile import CvUpload, ProfileImportService, ProfileService
from fakes import FakeCvStore, FakeTaskAi, InMemoryProfileRepository

SAMPLE = Path(__file__).parent / "fixtures" / "sample_cv.txt"
PARSED = {
    "full_name": "Jordan Fictional",
    "email": "jordan.fictional@example.com",
    "skills": ["c++", "unity"],
    "target_roles": ["gameplay programmer"],
}


def test_text_and_word_files_are_read() -> None:
    document = Document()
    document.add_paragraph("Jordan Fictional")
    buffer = io.BytesIO()
    document.save(buffer)

    assert read_cv_text("cv.txt", b"hello") == "hello"
    assert "Jordan Fictional" in read_cv_text("cv.docx", buffer.getvalue())


@pytest.mark.parametrize(
    ("name", "data"), [("cv.exe", b"x"), ("cv.txt", b"  "), ("cv.pdf", b"nope")]
)
def test_unreadable_files_are_refused(name: str, data: bytes) -> None:
    with pytest.raises(CvImportError):
        read_cv_text(name, data)


def test_the_parsed_profile_is_checked_against_the_schema() -> None:
    parser = AiProfileParser(FakeTaskAi(json.dumps(PARSED)))

    profile = parser.parse(SAMPLE.read_text(encoding="utf-8"))

    assert (profile.full_name, profile.skills) == ("Jordan Fictional", ["c++", "unity"])


class RecordingLauncher:
    def __init__(self) -> None:
        self.uploads: list[tuple[str, CvUpload]] = []

    def import_cv(self, upload: CvUpload) -> BackgroundTask:
        return self._record("import", upload)

    def replace_cv(self, upload: CvUpload) -> BackgroundTask:
        return self._record("replace", upload)

    def _record(self, kind: str, upload: CvUpload) -> BackgroundTask:
        self.uploads.append((kind, upload))
        return BackgroundTask(id="task-1", kind="cv", label=kind, started_at=current_time())


def build_import_service(
    skills: list[str], profiles: ProfileService | None = None
) -> tuple[ProfileImportService, ProfileService]:
    profiles = profiles or ProfileService(InMemoryProfileRepository())
    parser = AiProfileParser(FakeTaskAi(json.dumps({**PARSED, "skills": skills})))
    return ProfileImportService(parser, profiles, FakeCvStore()), profiles


def test_importing_a_cv_returns_a_task_and_leaves_the_work_to_the_background(
    client: TestClient,
) -> None:
    launcher = RecordingLauncher()
    app.dependency_overrides[provide_cv_launcher] = lambda: launcher

    response = client.post(
        "/profile/import", files={"file": ("cv.txt", SAMPLE.read_bytes(), "text/plain")}
    )

    assert response.status_code == 202
    assert response.json()["id"] == "task-1"
    assert [kind for kind, _ in launcher.uploads] == ["import"]


def test_replacing_a_cv_starts_a_replace_task(client: TestClient) -> None:
    launcher = RecordingLauncher()
    app.dependency_overrides[provide_cv_launcher] = lambda: launcher

    response = client.post("/profile/cv", files={"file": ("new.txt", b"new cv", "text/plain")})

    assert response.status_code == 202
    kind, upload = launcher.uploads[0]
    assert (kind, upload.filename, upload.data) == ("replace", "new.txt", b"new cv")


def test_an_unsupported_upload_is_refused_before_any_task_starts() -> None:
    with pytest.raises(CvImportError):
        BackgroundCvLauncher(1).import_cv(CvUpload(1, "cv.exe", b"x"))


def test_importing_saves_an_editable_profile_and_reports_each_step() -> None:
    service, profiles = build_import_service(["c++"])
    steps: list[str] = []

    service.import_cv(CvUpload(1, "cv.txt", SAMPLE.read_bytes()), steps.append)

    assert profiles.get_profile().email == "jordan.fictional@example.com"
    assert [step.split(" (")[0] for step in steps] == [
        "Reading the file",
        "Extracting skills with the local model",
        "Saving the profile",
    ]


def test_replacing_the_cv_keeps_the_old_file_and_the_owners_edits() -> None:
    service, profiles = build_import_service(["c++"])
    service.import_cv(CvUpload(1, "old.txt", b"old cv text"))
    edited = profiles.get_profile().model_copy(update={"github": "github.com/jordan"})
    profiles.save_profile(edited)
    fresh, _ = build_import_service(["python", "fastapi"], profiles)

    profile = fresh.replace_cv(CvUpload(1, "new.txt", b"new cv"))

    assert (profile.cv_file, profile.previous_cv_file) == ("1/new.txt", "1/old.txt")
    assert profile.skills == ["python", "fastapi"]
    assert (profile.github, profile.background) == ("github.com/jordan", "new cv")


def test_replacing_the_cv_twice_remembers_only_the_latest_previous_file() -> None:
    service, _ = build_import_service(["c++"])
    service.import_cv(CvUpload(1, "a.txt", b"a"))
    service.replace_cv(CvUpload(1, "b.txt", b"b"))

    profile = service.replace_cv(CvUpload(1, "c.txt", b"c"))

    assert (profile.cv_file, profile.previous_cv_file) == ("1/c.txt", "1/b.txt")


def test_the_task_board_tracks_steps_success_and_failure_per_user() -> None:
    board = TaskBoard()
    task = board.start(1, "cv", "Replacing your CV")
    failed = board.start(1, "cv", "Importing your CV")
    board.update(1, task.id, "Extracting skills")

    assert board.list(1)[1].step == "Extracting skills"
    board.finish(1, task.id)
    board.finish(1, failed.id, "no text")

    states = {item.id: (item.state, item.error) for item in board.list(1)}
    assert states[task.id] == (TaskState.DONE, "")
    assert states[failed.id] == (TaskState.FAILED, "no text")
    assert board.list(2) == []


def test_the_tasks_endpoint_lists_the_users_background_tasks(client: TestClient) -> None:
    task = BackgroundTask(id="t1", kind="cv", label="Replacing your CV", started_at=current_time())
    app.dependency_overrides[provide_background_tasks] = lambda: [task]

    listed = client.get("/tasks").json()

    assert [(item["id"], item["state"]) for item in listed] == [("t1", "running")]
