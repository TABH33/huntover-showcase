from pathlib import Path, PurePath
from typing import Protocol

from app.core.errors import CvFileMissingError


class CvStore(Protocol):
    def save(self, user_id: int, filename: str, data: bytes) -> str:
        """Keeps the original file and returns the name to store on the profile."""
        ...

    def read(self, stored_name: str) -> bytes: ...


class FileCvStore:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def save(self, user_id: int, filename: str, data: bytes) -> str:
        stored_name = f"{user_id}/{PurePath(filename).name}"
        target = self._directory / stored_name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return stored_name

    def read(self, stored_name: str) -> bytes:
        target = (self._directory / stored_name).resolve()
        if not target.is_relative_to(self._directory.resolve()) or not target.is_file():
            raise CvFileMissingError(f"The stored CV file '{stored_name}' was not found.")
        return target.read_bytes()
