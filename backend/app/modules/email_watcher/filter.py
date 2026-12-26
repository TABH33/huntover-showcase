import re
from collections.abc import Sequence

from app.adapters.mailbox import MailMessage
from app.core.job_text import company_key, squash
from app.modules.email_watcher.addresses import FREE_MAIL_DOMAINS, domain_of, is_within_domain

MINIMUM_KEYWORD_LENGTH = 4
COMPANY_NAME_NOISE = re.compile(r"[\"()\[\]]|\b(?:pty|ltd|limited|inc|llc)\b\.?", re.IGNORECASE)


def search_name(company: str) -> str:
    name = " ".join(COMPANY_NAME_NOISE.sub(" ", company).split())
    return name if len(company_key(name)) >= MINIMUM_KEYWORD_LENGTH else ""


class JobMailFilter:
    """Decides which messages may be read at all; everything else is dropped unread."""

    def __init__(
        self,
        job_sender_domains: Sequence[str],
        reply_addresses: Sequence[str],
        company_names: Sequence[str] = (),
    ) -> None:
        self._job_domains = [domain.lower() for domain in job_sender_domains]
        self._reply_addresses = {address.lower() for address in reply_addresses if address}
        self._reply_domains = {
            domain_of(address)
            for address in self._reply_addresses
            if domain_of(address) not in FREE_MAIL_DOMAINS
        }
        names = (search_name(company) for company in company_names)
        self._keywords = tuple(dict.fromkeys(name for name in names if name))

    @property
    def sender_patterns(self) -> tuple[str, ...]:
        patterns = [*self._job_domains, *self._reply_domains]
        patterns += [a for a in self._reply_addresses if domain_of(a) in FREE_MAIL_DOMAINS]
        return tuple(dict.fromkeys(patterns))

    @property
    def keywords(self) -> tuple[str, ...]:
        return self._keywords

    def accepts(self, message: MailMessage) -> bool:
        sender = message.sender.lower()
        domain = domain_of(sender)
        known_domains = [*self._job_domains, *self._reply_domains]
        return (
            sender in self._reply_addresses
            or any(is_within_domain(domain, known) for known in known_domains)
            or self._mentions_applied_company(message)
        )

    def _mentions_applied_company(self, message: MailMessage) -> bool:
        text = squash(f"{message.sender} {message.subject} {message.excerpt}")
        return any(squash(keyword) in text for keyword in self._keywords)
