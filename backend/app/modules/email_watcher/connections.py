from collections.abc import Mapping
from dataclasses import dataclass

from app.adapters.mail_sender import MailSender, OutgoingMail, SentMail
from app.adapters.mailbox import MailboxReader, MailMessage, MailQuery
from app.adapters.secret_cipher import SecretCipher
from app.core.errors import MailAccessError, MailSetupError, UnknownMailProviderError
from app.modules.email_watcher.repository import AuthorizationStore, ConnectionStore
from app.modules.email_watcher.schemas import (
    AuthorizationLink,
    PendingAuthorization,
    ProviderStatus,
)


@dataclass(frozen=True)
class ConnectionStores:
    connections: ConnectionStore
    authorizations: AuthorizationStore


class ConnectionService:
    def __init__(
        self,
        stores: ConnectionStores,
        providers: Mapping[str, MailboxReader],
        cipher: SecretCipher,
    ) -> None:
        self._stores = stores
        self._providers = providers
        self._cipher = cipher
        self._senders: Mapping[str, MailSender] = {}

    def with_senders(self, senders: Mapping[str, MailSender]) -> "ConnectionService":
        copy = ConnectionService(self._stores, self._providers, self._cipher)
        copy._senders = senders
        return copy

    def can_send(self, provider: str) -> bool:
        stored = self._stores.connections.find(provider)
        sender = self._senders.get(provider)
        if stored is None or sender is None:
            return False
        return sender.can_send(self._cipher.decrypt(stored.encrypted_token))

    def send_message(self, provider: str, mail: OutgoingMail) -> SentMail:
        stored = self._stores.connections.find(provider)
        sender = self._senders.get(provider)
        if stored is None or sender is None or not self.can_send(provider):
            raise MailAccessError(f"{provider} is not connected with permission to send.")
        sent = sender.send(self._cipher.decrypt(stored.encrypted_token), mail)
        self._stores.connections.save(provider, self._cipher.encrypt(sent.token))
        return sent.sent

    def list_status(self) -> list[ProviderStatus]:
        return [self._describe(name) for name in self._providers]

    def start(self, provider: str, redirect_base: str) -> AuthorizationLink:
        reader = self._reader(provider)
        missing = self._missing_setup(reader)
        if missing:
            raise MailSetupError(f"Cannot connect {provider}: " + "; ".join(missing) + ".")
        redirect_uri = f"{redirect_base}/mail/callback/{provider}"
        started = reader.start_authorization(redirect_uri)
        self._stores.authorizations.save(
            started.state, PendingAuthorization(provider, started.data)
        )
        return AuthorizationLink(provider=provider, authorization_url=started.url)

    def complete(self, provider: str, params: Mapping[str, str]) -> None:
        reader = self._reader(provider)
        if "error" in params:
            raise MailAccessError(f"The sign-in was cancelled or refused: {params['error']}")
        pending = self._stores.authorizations.take(params.get("state", ""))
        if pending is None or pending.provider != provider:
            raise MailAccessError("This sign-in link is unknown or has expired. Start again.")
        token = reader.finish_authorization(pending.data, params)
        self._stores.connections.save(provider, self._cipher.encrypt(token))

    def connected_providers(self) -> list[str]:
        return [name for name in self._providers if self._stores.connections.find(name)]

    def read_messages(self, provider: str, query: MailQuery) -> list[MailMessage]:
        stored = self._stores.connections.find(provider)
        if stored is None:
            raise MailAccessError(f"{provider} is not connected.")
        fetched = self._reader(provider).fetch_messages(
            self._cipher.decrypt(stored.encrypted_token), query
        )
        self._stores.connections.save(provider, self._cipher.encrypt(fetched.token))
        return fetched.messages

    def last_synced_at(self, provider: str):
        stored = self._stores.connections.find(provider)
        return None if stored is None else stored.last_synced_at

    def mark_synced(self, provider: str, moment) -> None:
        self._stores.connections.mark_synced(provider, moment)

    def _describe(self, provider: str) -> ProviderStatus:
        missing = self._missing_setup(self._providers[provider])
        stored = self._stores.connections.find(provider)
        return ProviderStatus(
            provider=provider,
            configured=not missing,
            connected=stored is not None,
            missing=missing,
            last_synced_at=None if stored is None else stored.last_synced_at,
        )

    def _missing_setup(self, reader: MailboxReader) -> list[str]:
        missing = reader.missing_setup()
        if not self._cipher.ready:
            missing.append("SECRET_KEY is not set in .env (needed to store tokens encrypted)")
        return missing

    def _reader(self, provider: str) -> MailboxReader:
        if provider not in self._providers:
            raise UnknownMailProviderError(provider, list(self._providers))
        return self._providers[provider]
