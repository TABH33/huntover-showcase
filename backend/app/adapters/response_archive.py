import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.adapters.llm_provider import TokenUsage

KEEP_SECONDS = 14 * 24 * 3600
INSTRUCTIONS_PREVIEW = 80


@dataclass(frozen=True)
class RawReply:
    instructions: str
    text: str
    stop_reason: str
    usage: TokenUsage


class ResponseArchive(Protocol):
    def save(self, reply: RawReply) -> None: ...


class NoResponseArchive:
    def save(self, reply: RawReply) -> None:
        return None


class FileResponseArchive:
    """Raw premium replies kept for two weeks so a rejected reply can be replayed offline."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def save(self, reply: RawReply) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        self._remove_old_files()
        name = f"{time.strftime('%Y%m%dT%H%M%S')}-{time.monotonic_ns() % 10**6:06d}.json"
        record = {
            "instructions_start": reply.instructions[:INSTRUCTIONS_PREVIEW],
            "text": reply.text,
            "stop_reason": reply.stop_reason,
            "input_tokens": reply.usage.input_tokens,
            "output_tokens": reply.usage.output_tokens,
            "cache_read_tokens": reply.usage.cache_read_tokens,
        }
        (self._directory / name).write_text(json.dumps(record, indent=2), encoding="utf-8")

    def _remove_old_files(self) -> None:
        oldest = time.time() - KEEP_SECONDS
        for file in self._directory.glob("*.json"):
            if file.stat().st_mtime < oldest:
                file.unlink()
