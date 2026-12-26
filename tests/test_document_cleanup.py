import os
from datetime import timedelta
from pathlib import Path

from app.db.models import ApplicationStatus, ChangeSource, current_time
from app.modules.documents import DocumentCleanup, DocumentRules
from app.modules.documents.schemas import NewLetter
from app.modules.tracker import NewApplication, StatusUpdate, TrackerService
from fakes import InMemoryApplicationRepository, InMemoryLetterRepository

NOW = current_time()


def build(tmp_path: Path):
    letters = InMemoryLetterRepository()
    tracker = TrackerService(InMemoryApplicationRepository())
    rules = DocumentRules(directory=tmp_path, file_days=7, retention_days=90)
    return DocumentCleanup(letters, tracker, rules), letters, tracker


def add_letter(letters: InMemoryLetterRepository, path: Path, age_days: int = 0) -> Path:
    job_id = int(path.stem.split("-")[1])
    letter = letters.add(job_id, NewLetter(provider="p", text="Dear team", word_count=2))
    path.write_bytes(b"x")
    stamp = (NOW - timedelta(days=age_days)).timestamp()
    os.utime(path, (stamp, stamp))
    letters.set_file_name(letter.id, path.name)
    return path


def test_a_file_is_removed_after_seven_days_but_the_letter_stays(tmp_path: Path) -> None:
    cleanup, letters, _ = build(tmp_path)
    old = add_letter(letters, tmp_path / "letter-1.docx", 8)
    fresh = add_letter(letters, tmp_path / "letter-2.docx", 1)

    report = cleanup.run(NOW)

    assert (report.files_removed, old.exists(), fresh.exists()) == (1, False, True)
    assert letters.letters[0].text == "Dear team"
    assert letters.letters[0].file_name == ""


def test_a_file_is_removed_once_the_application_is_submitted(tmp_path: Path) -> None:
    cleanup, letters, tracker = build(tmp_path)
    path = add_letter(letters, tmp_path / "letter-1.docx")
    tracker.record_application(
        NewApplication(title="Dev", company="Acme", status=ApplicationStatus.APPLIED)
    )

    assert cleanup.run(NOW).files_removed == 1
    assert not path.exists()


def test_a_file_for_a_prepared_but_unsent_application_is_kept(tmp_path: Path) -> None:
    cleanup, letters, tracker = build(tmp_path)
    path = add_letter(letters, tmp_path / "letter-1.docx")
    tracker.record_application(
        NewApplication(title="Dev", company="Acme", status=ApplicationStatus.NEEDS_ACTION)
    )

    assert cleanup.run(NOW).files_removed == 0
    assert path.exists()


def test_letter_text_is_deleted_90_days_after_the_application_ended(tmp_path: Path) -> None:
    cleanup, letters, tracker = build(tmp_path)
    letters.add(1, NewLetter(provider="p", text="Dear team", word_count=2))
    tracker.record_application(NewApplication(title="Dev", company="Acme"))
    tracker.change_status(
        1, StatusUpdate(status=ApplicationStatus.REJECTED, source=ChangeSource.MANUAL)
    )

    assert cleanup.run(NOW + timedelta(days=89)).letters_cleared == 0
    assert cleanup.run(NOW + timedelta(days=91)).letters_cleared == 1
    assert (letters.letters[0].text, letters.letters[0].text_deleted_at is not None) == ("", True)
    assert letters.letters[0].version == 1


def test_letters_of_live_applications_are_kept(tmp_path: Path) -> None:
    cleanup, letters, tracker = build(tmp_path)
    letters.add(1, NewLetter(provider="p", text="Dear team", word_count=2))
    tracker.record_application(
        NewApplication(title="Dev", company="Acme", status=ApplicationStatus.INTERVIEW)
    )

    assert cleanup.run(NOW + timedelta(days=400)).letters_cleared == 0
