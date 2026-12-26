import base64
import json
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

from google.auth.exceptions import GoogleAuthError
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from oauthlib.oauth2.rfc6749.errors import OAuth2Error

from app.adapters.mail_sender import OutgoingMail, SendResult, SentMail, gmail_send_body
from app.adapters.mail_text import clean_text, html_to_text
from app.adapters.mailbox import (
    AuthorizationStart,
    MailFetch,
    MailMessage,
    MailQuery,
    extract_address,
)
from app.core.errors import MailAccessError

READ_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
SCOPES = [READ_SCOPE, SEND_SCOPE]
EXCERPT_LENGTH = 300
# Reading one message costs 5 of the 250 quota units a user gets per minute.
SECONDS_BETWEEN_READS = 1.3
SECONDS_BEFORE_RETRY = 30
MAXIMUM_ATTEMPTS = 4
RATE_LIMIT_STATUSES = (403, 429)


class GmailReader:
    name = "gmail"

    def __init__(self, client_file: Path) -> None:
        self._client_file = client_file

    def missing_setup(self) -> list[str]:
        if self._client_file.is_file():
            return []
        return [f"Google OAuth client file not found at {self._client_file}"]

    def start_authorization(self, redirect_uri: str) -> AuthorizationStart:
        flow = self._build_flow(redirect_uri)
        url, state = flow.authorization_url(access_type="offline", prompt="consent")
        data = {"redirect_uri": redirect_uri, "code_verifier": flow.code_verifier}
        return AuthorizationStart(url=url, state=state, data=data)

    def finish_authorization(self, data: dict, params: Mapping[str, str]) -> str:
        flow = self._build_flow(data["redirect_uri"])
        flow.code_verifier = data["code_verifier"]
        try:
            flow.fetch_token(code=params["code"])
        except (OAuth2Error, GoogleAuthError, KeyError) as error:
            raise MailAccessError(f"Google did not accept the sign-in: {error}") from error
        return flow.credentials.to_json()

    def fetch_messages(self, token: str, query: MailQuery) -> MailFetch:
        credentials = load_credentials(token)
        try:
            service = build("gmail", "v1", credentials=credentials, cache_discovery=False)
            messages = self._read_matching(service, build_search(query), query)
        except (HttpError, GoogleAuthError) as error:
            raise MailAccessError(f"Gmail request failed: {error}") from error
        return MailFetch(messages=messages, token=credentials.to_json())

    def can_send(self, token: str) -> bool:
        return SEND_SCOPE in (json.loads(token).get("scopes") or [])

    def send(self, token: str, mail: OutgoingMail) -> SendResult:
        credentials = load_credentials(token)
        try:
            service = build("gmail", "v1", credentials=credentials, cache_discovery=False)
            account = service.users().getProfile(userId="me").execute()["emailAddress"]
            sent = (
                service.users()
                .messages()
                .send(userId="me", body=gmail_send_body(mail, account))
                .execute()
            )
            rfc_id = read_rfc_message_id(service, sent["id"])
        except (HttpError, GoogleAuthError) as error:
            raise MailAccessError(f"Gmail could not send the message: {error}") from error
        reply = SentMail(sent["id"], sent.get("threadId", ""), rfc_id)
        return SendResult(sent=reply, token=credentials.to_json())

    def _build_flow(self, redirect_uri: str) -> Flow:
        return Flow.from_client_secrets_file(
            str(self._client_file), scopes=SCOPES, redirect_uri=redirect_uri
        )

    @staticmethod
    def _read_matching(service, search: str, query: MailQuery) -> list[MailMessage]:
        users = service.users().messages()
        listing = users.list(userId="me", q=search, maxResults=query.limit).execute()
        raw_messages = []
        for item in listing.get("messages", []):
            if item["id"] in query.skip_ids:
                continue
            request = users.get(userId="me", id=item["id"], format="full")
            raw_messages.append(retry_when_rate_limited(request.execute))
            time.sleep(SECONDS_BETWEEN_READS)
        return [parse_gmail_message(raw) for raw in raw_messages]


def load_credentials(token: str) -> Credentials:
    info = json.loads(token)
    return Credentials.from_authorized_user_info(info, info.get("scopes") or [READ_SCOPE])


def read_rfc_message_id(service, message_id: str) -> str:
    """The Message-ID header, so a reply can thread under this message; empty if unreadable."""
    try:
        found = (
            service.users()
            .messages()
            .get(userId="me", id=message_id, format="metadata", metadataHeaders=["Message-ID"])
            .execute()
        )
    except (HttpError, GoogleAuthError):
        return ""
    headers = found.get("payload", {}).get("headers", [])
    return next((item["value"] for item in headers if item["name"].lower() == "message-id"), "")


def retry_when_rate_limited(call, pause: float = SECONDS_BEFORE_RETRY):
    for attempt in range(1, MAXIMUM_ATTEMPTS + 1):
        try:
            return call()
        except HttpError as error:
            if error.resp.status not in RATE_LIMIT_STATUSES or attempt == MAXIMUM_ATTEMPTS:
                raise
            time.sleep(pause)
    raise AssertionError("unreachable")


def build_search(query: MailQuery) -> str:
    if query.sent and query.recipients:
        addresses = " OR ".join(query.recipients)
        return f"in:sent after:{int(query.since.timestamp())} to:({addresses})"
    if query.sent:
        return f'in:sent after:{int(query.since.timestamp())} subject:"Re:"'
    senders = " OR ".join(query.sender_patterns)
    terms = [f"from:({senders})", *(f'"{keyword}"' for keyword in query.keywords)]
    excluded = "-from:me -category:promotions -category:social"
    return f"after:{int(query.since.timestamp())} ({' OR '.join(terms)}) {excluded}"


def parse_gmail_message(raw: dict) -> MailMessage:
    headers = {header["name"].lower(): header["value"] for header in raw["payload"]["headers"]}
    received = parse_header_date(headers.get("date", ""), raw.get("internalDate", "0"))
    body = read_body(raw["payload"])
    return MailMessage(
        message_id=raw["id"],
        sender=extract_address(headers.get("from", "")),
        subject=headers.get("subject", ""),
        excerpt=clean_text(body, EXCERPT_LENGTH) or raw.get("snippet", ""),
        received_at=received,
        body=body,
        recipient=extract_address(headers.get("to", "")),
    )


def read_body(payload: dict) -> str:
    texts = list(find_parts(payload, "text/plain"))
    if texts:
        return "\n".join(texts)
    return "\n".join(html_to_text(markup) for markup in find_parts(payload, "text/html"))


def find_parts(part: dict, mime_type: str):
    data = part.get("body", {}).get("data")
    if data and part.get("mimeType") == mime_type:
        yield base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="replace")
    for child in part.get("parts", []):
        yield from find_parts(child, mime_type)


def parse_header_date(header_value: str, internal_milliseconds: str) -> datetime:
    try:
        return parsedate_to_datetime(header_value).astimezone(UTC)
    except (TypeError, ValueError):
        return datetime.fromtimestamp(int(internal_milliseconds) / 1000, UTC)
