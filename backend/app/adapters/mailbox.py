from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from email.utils import parseaddr
from typing import Protocol


@dataclass(frozen=True)
class MailMessage:
    message_id: str
    sender: str
    subject: str
    excerpt: str
    received_at: datetime
    body: str = ""
    recipient: str = ""


@dataclass(frozen=True)
class MailQuery:
    since: datetime
    sender_patterns: tuple[str, ...]
    limit: int
    skip_ids: frozenset[str] = frozenset()
    keywords: tuple[str, ...] = ()
    sent: bool = False
    recipients: tuple[str, ...] = ()


@dataclass(frozen=True)
class MailFetch:
    messages: list[MailMessage]
    token: str


@dataclass(frozen=True)
class AuthorizationStart:
    url: str
    state: str
    data: dict


class MailboxReader(Protocol):
    name: str

    def missing_setup(self) -> list[str]: ...

    def start_authorization(self, redirect_uri: str) -> AuthorizationStart: ...

    def finish_authorization(self, data: dict, params: Mapping[str, str]) -> str: ...

    def fetch_messages(self, token: str, query: MailQuery) -> MailFetch: ...


def extract_address(header_value: str) -> str:
    return parseaddr(header_value)[1].lower()
