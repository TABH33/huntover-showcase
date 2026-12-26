from collections.abc import Mapping
from datetime import UTC, datetime

import httpx
import msal

from app.adapters.mailbox import (
    AuthorizationStart,
    MailFetch,
    MailMessage,
    MailQuery,
    extract_address,
)
from app.core.errors import MailAccessError

AUTHORITY = "https://login.microsoftonline.com/common"
GRAPH_URL = "https://graph.microsoft.com/v1.0"
# MSAL adds offline_access itself and rejects it when passed explicitly.
SCOPES = ["Mail.Read"]
PAGE_SIZE = 50
FIELDS = "id,subject,from,receivedDateTime,bodyPreview"


class OutlookReader:
    name = "outlook"

    def __init__(self, client_id: str, http: httpx.Client) -> None:
        self._client_id = client_id
        self._http = http

    def missing_setup(self) -> list[str]:
        return [] if self._client_id else ["MS_CLIENT_ID is not set in .env"]

    def start_authorization(self, redirect_uri: str) -> AuthorizationStart:
        flow = self._build_application(msal.SerializableTokenCache()).initiate_auth_code_flow(
            SCOPES, redirect_uri=redirect_uri
        )
        return AuthorizationStart(url=flow["auth_uri"], state=flow["state"], data={"flow": flow})

    def finish_authorization(self, data: dict, params: Mapping[str, str]) -> str:
        cache = msal.SerializableTokenCache()
        result = self._build_application(cache).acquire_token_by_auth_code_flow(
            data["flow"], dict(params)
        )
        if "error" in result:
            raise MailAccessError(f"Microsoft did not accept the sign-in: {result['error']}")
        return cache.serialize()

    def fetch_messages(self, token: str, query: MailQuery) -> MailFetch:
        cache = msal.SerializableTokenCache()
        cache.deserialize(token)
        access_token = self._acquire_access_token(self._build_application(cache))
        messages = self._read_pages(access_token, query)
        return MailFetch(
            messages=messages, token=cache.serialize() if cache.has_state_changed else token
        )

    def _build_application(
        self, cache: msal.SerializableTokenCache
    ) -> msal.PublicClientApplication:
        return msal.PublicClientApplication(self._client_id, authority=AUTHORITY, token_cache=cache)

    @staticmethod
    def _acquire_access_token(application: msal.PublicClientApplication) -> str:
        accounts = application.get_accounts()
        result = application.acquire_token_silent(SCOPES, account=accounts[0]) if accounts else None
        if not result or "access_token" not in result:
            raise MailAccessError("The Outlook sign-in expired. Connect Outlook again.")
        return result["access_token"]

    def _read_pages(self, access_token: str, query: MailQuery) -> list[MailMessage]:
        since = query.since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        url: str | None = f"{GRAPH_URL}/me/messages"
        params: dict | None = {
            "$select": FIELDS,
            "$filter": f"receivedDateTime ge {since}",
            "$orderby": "receivedDateTime desc",
            "$top": PAGE_SIZE,
        }
        messages: list[MailMessage] = []
        while url and len(messages) < query.limit:
            body = self._get_page(url, params, access_token)
            messages.extend(parse_graph_message(item) for item in body.get("value", []))
            url, params = body.get("@odata.nextLink"), None
        return messages[: query.limit]

    def _get_page(self, url: str, params: dict | None, access_token: str) -> dict:
        try:
            response = self._http.get(
                url, params=params, headers={"Authorization": f"Bearer {access_token}"}
            )
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise MailAccessError(f"Outlook request failed: {error}") from error


def parse_graph_message(item: dict) -> MailMessage:
    sender = item.get("from", {}).get("emailAddress", {}).get("address", "")
    return MailMessage(
        message_id=item["id"],
        sender=extract_address(sender),
        subject=item.get("subject", ""),
        excerpt=item.get("bodyPreview", ""),
        received_at=datetime.fromisoformat(item["receivedDateTime"].replace("Z", "+00:00")),
    )
