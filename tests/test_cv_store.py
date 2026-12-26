import pytest

from app.adapters.cv_store import FileCvStore
from app.core.errors import CvFileMissingError


def test_the_original_file_is_kept_per_user_and_read_back_unchanged(tmp_path) -> None:
    store = FileCvStore(tmp_path)

    name = store.save(7, "my cv.pdf", b"%PDF-1 original")

    assert name == "7/my cv.pdf"
    assert store.read(name) == b"%PDF-1 original"


def test_a_missing_file_is_reported_with_its_name(tmp_path) -> None:
    with pytest.raises(CvFileMissingError, match="gone.pdf"):
        FileCvStore(tmp_path).read("1/gone.pdf")


def test_a_stored_name_cannot_escape_the_cv_directory(tmp_path) -> None:
    (tmp_path.parent / "secret.txt").write_text("x")

    with pytest.raises(CvFileMissingError):
        FileCvStore(tmp_path).read("../secret.txt")


def test_an_uploaded_file_name_cannot_choose_a_folder(tmp_path) -> None:
    name = FileCvStore(tmp_path).save(3, "../../evil.pdf", b"x")

    assert name == "3/evil.pdf"
