import base64
from datetime import UTC, datetime

import httplib2
import pytest
from googleapiclient.errors import HttpError

from app.adapters.gmail_reader import build_search, parse_gmail_message, retry_when_rate_limited
from app.adapters.mailbox import MailQuery
from app.adapters.outlook_reader import parse_graph_message


def test_gmail_message_headers_and_snippet_are_read() -> None:
    raw = {
        "id": "abc",
        "snippet": "Thanks for applying",
        "internalDate": "1766000000000",
        "payload": {
            "headers": [
                {"name": "From", "value": "SEEK <NoReply@seek.com.au>"},
                {"name": "Subject", "value": "Application received"},
                {"name": "Date", "value": "Thu, 18 Dec 2025 10:00:00 +1100"},
            ]
        },
    }

    message = parse_gmail_message(raw)

    assert (message.sender, message.subject, message.excerpt) == (
        "noreply@seek.com.au",
        "Application received",
        "Thanks for applying",
    )
    assert message.received_at == datetime(2025, 12, 17, 23, 0, tzinfo=UTC)


def test_gmail_falls_back_to_the_internal_date_when_the_date_header_is_bad() -> None:
    raw = {"id": "abc", "internalDate": "1766000000000", "payload": {"headers": []}}

    assert parse_gmail_message(raw).received_at.year == 2025


def test_gmail_search_is_limited_to_the_given_senders() -> None:
    query = MailQuery(datetime(2026, 12, 1, tzinfo=UTC), ("seek.com.au", "boss@gmail.com"), 10)

    search = build_search(query)

    assert "from:(seek.com.au OR boss@gmail.com)" in search
    assert search.startswith("after:")


def test_gmail_search_also_looks_for_the_names_of_companies_applied_to() -> None:
    query = MailQuery(datetime(2026, 12, 1, tzinfo=UTC), ("seek.com.au",), 10, keywords=("Acme",))

    assert 'from:(seek.com.au) OR "Acme"' in build_search(query)


def test_graph_message_fields_are_read() -> None:
    item = {
        "id": "m1",
        "subject": "Interview",
        "from": {"emailAddress": {"address": "HR@Acme.example"}},
        "receivedDateTime": "2026-12-20T01:02:03Z",
        "bodyPreview": "Are you free?",
    }

    message = parse_graph_message(item)

    assert (message.sender, message.excerpt) == ("hr@acme.example", "Are you free?")
    assert message.received_at == datetime(2026, 12, 20, 1, 2, 3, tzinfo=UTC)


class FlakyCall:
    def __init__(self, failures: int, status: int) -> None:
        self.failures = failures
        self.status = status
        self.calls = 0

    def __call__(self) -> str:
        self.calls += 1
        if self.calls <= self.failures:
            raise HttpError(httplib2.Response({"status": self.status}), b"quota")
        return "message"


def test_a_rate_limited_gmail_read_is_retried_after_a_pause() -> None:
    call = FlakyCall(failures=2, status=403)

    assert retry_when_rate_limited(call, pause=0) == "message"
    assert call.calls == 3


def test_a_rate_limit_that_never_clears_is_reported() -> None:
    with pytest.raises(HttpError):
        retry_when_rate_limited(FlakyCall(failures=10, status=429), pause=0)


def test_other_gmail_errors_are_not_retried() -> None:
    call = FlakyCall(failures=1, status=500)

    with pytest.raises(HttpError):
        retry_when_rate_limited(call, pause=0)
    assert call.calls == 1


def test_the_body_of_a_gmail_message_is_decoded_and_the_excerpt_is_cleaned() -> None:
    text = base64.urlsafe_b64encode(
        b"Hello Sam, see https://example.org/x for the details"
    ).decode()
    raw = {
        "id": "abc",
        "internalDate": "1766000000000",
        "payload": {
            "headers": [{"name": "From", "value": "jobs@acme.example"}],
            "parts": [{"mimeType": "text/plain", "body": {"data": text}}],
        },
    }

    message = parse_gmail_message(raw)

    assert message.body.startswith("Hello Sam")
    assert message.excerpt == "Hello Sam, see for the details"
