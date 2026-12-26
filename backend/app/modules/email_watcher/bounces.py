import re
from typing import Protocol

from app.adapters.mailbox import MailMessage

BOUNCE_SENDERS = ("mailer-daemon", "postmaster")
ADDRESS = r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
FAILED_ADDRESS = re.compile(
    rf"(?:Final-Recipient:\s*rfc822;|wasn't delivered to|couldn't be delivered to"
    rf"|delivery to the following recipient failed[^\n]*\n+)\s*<?({ADDRESS})",
    re.I,
)
SENDER_PATTERN = re.compile("|".join(BOUNCE_SENDERS), re.I)


class BounceHandler(Protocol):
    def mark_bounced(self, address: str, detail: str) -> int: ...


class NoBounceHandler:
    def mark_bounced(self, address: str, detail: str) -> int:
        return 0


def is_bounce(message: MailMessage) -> bool:
    return bool(SENDER_PATTERN.search(message.sender))


def find_bounced_address(message: MailMessage) -> str:
    found = FAILED_ADDRESS.search(f"{message.body}\n{message.excerpt}")
    return found.group(1).lower() if found else ""
