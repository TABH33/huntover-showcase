from datetime import UTC, datetime

from app.adapters.mailbox import MailMessage
from app.core.config import DEFAULT_JOB_SENDER_DOMAINS
from app.modules.email_watcher import JobMailFilter


def message_from(sender: str) -> MailMessage:
    return MailMessage("1", sender, "Subject", "Text", datetime(2026, 12, 20, tzinfo=UTC))


def build_filter(*reply_addresses: str) -> JobMailFilter:
    return JobMailFilter(DEFAULT_JOB_SENDER_DOMAINS, list(reply_addresses))


def test_known_job_senders_and_their_subdomains_are_accepted() -> None:
    job_filter = build_filter()

    assert job_filter.accepts(message_from("noreply@seek.com.au"))
    assert job_filter.accepts(message_from("jobs@mail.linkedin.com"))
    assert job_filter.accepts(message_from("no-reply@hire.lever.co"))


def test_other_mail_is_rejected() -> None:
    job_filter = build_filter()

    assert not job_filter.accepts(message_from("friend@gmail.com"))
    assert not job_filter.accepts(message_from("billing@bank.example"))


def test_lookalike_domains_are_rejected() -> None:
    assert not build_filter().accepts(message_from("jobs@notseek.com.au"))


def test_mail_mentioning_a_company_applied_to_is_accepted_from_any_sender() -> None:
    job_filter = JobMailFilter(DEFAULT_JOB_SENDER_DOMAINS, [], ["Acme Pty Ltd"])
    mention = MailMessage(
        "1", "hr@unknown.example", "Your Acme application", "", datetime(2026, 12, 20, tzinfo=UTC)
    )

    assert job_filter.accepts(mention)
    assert not job_filter.accepts(message_from("hr@unknown.example"))
    assert job_filter.keywords == ("Acme",)


def test_company_names_too_short_to_search_are_dropped() -> None:
    assert JobMailFilter([], [], ["IT", "Pty Ltd"]).keywords == ()


def test_replies_from_the_domain_we_applied_to_are_accepted() -> None:
    job_filter = build_filter("jobs@acme.example")

    assert job_filter.accepts(message_from("sarah.recruiter@acme.example"))
    assert not job_filter.accepts(message_from("sarah@other.example"))


def test_a_free_mail_address_only_matches_that_exact_address() -> None:
    job_filter = build_filter("hiring.manager@gmail.com")

    assert job_filter.accepts(message_from("hiring.manager@gmail.com"))
    assert not job_filter.accepts(message_from("someone.else@gmail.com"))


def test_search_patterns_cover_job_senders_and_reply_addresses() -> None:
    patterns = build_filter("jobs@acme.example", "boss@gmail.com").sender_patterns

    assert "seek.com.au" in patterns
    assert "acme.example" in patterns
    assert "boss@gmail.com" in patterns
    assert "gmail.com" not in patterns
