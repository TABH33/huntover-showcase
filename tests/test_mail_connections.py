import pytest
from cryptography.fernet import Fernet

from app.adapters.secret_cipher import FernetCipher, UnavailableCipher
from app.core.errors import MailAccessError, MailSetupError, UnknownMailProviderError
from app.modules.email_watcher import ConnectionService, ConnectionStores
from fakes import FakeMailboxReader, InMemoryAuthorizationStore, InMemoryConnectionStore

BASE = "http://localhost:8000"


def build_service(
    reader: FakeMailboxReader, cipher=None
) -> tuple[ConnectionService, InMemoryConnectionStore]:
    store = InMemoryConnectionStore()
    stores = ConnectionStores(store, InMemoryAuthorizationStore())
    cipher = cipher or FernetCipher(Fernet.generate_key().decode())
    return ConnectionService(stores, {reader.name: reader}, cipher), store


def test_status_lists_what_is_missing() -> None:
    reader = FakeMailboxReader(missing=["Google OAuth client file not found"])
    service, _ = build_service(reader, UnavailableCipher())

    status = service.list_status()[0]

    assert (status.configured, status.connected) == (False, False)
    assert status.missing == [
        "Google OAuth client file not found",
        "SECRET_KEY is not set in .env (needed to store tokens encrypted)",
    ]


def test_connecting_is_refused_while_setup_is_missing() -> None:
    service, _ = build_service(FakeMailboxReader(missing=["MS_CLIENT_ID is not set"]))

    with pytest.raises(MailSetupError, match="MS_CLIENT_ID"):
        service.start("gmail", BASE)


def test_the_authorization_link_points_back_to_this_app() -> None:
    service, _ = build_service(FakeMailboxReader())

    link = service.start("gmail", BASE)

    assert f"{BASE}/mail/callback/gmail" in link.authorization_url


def test_completing_the_sign_in_stores_the_token_encrypted() -> None:
    cipher = FernetCipher(Fernet.generate_key().decode())
    service, store = build_service(FakeMailboxReader(), cipher)
    service.start("gmail", BASE)

    service.complete("gmail", {"state": "state-1", "code": "abc"})

    stored = store.find("gmail").encrypted_token
    assert "token-for-abc" not in stored
    assert cipher.decrypt(stored) == "token-for-abc"
    assert service.list_status()[0].connected


def test_an_unknown_or_reused_state_is_rejected() -> None:
    service, _ = build_service(FakeMailboxReader())
    service.start("gmail", BASE)
    service.complete("gmail", {"state": "state-1", "code": "abc"})

    with pytest.raises(MailAccessError):
        service.complete("gmail", {"state": "state-1", "code": "abc"})


def test_a_refused_sign_in_is_reported() -> None:
    service, _ = build_service(FakeMailboxReader())

    with pytest.raises(MailAccessError, match="access_denied"):
        service.complete("gmail", {"error": "access_denied"})


def test_an_unknown_provider_is_reported() -> None:
    service, _ = build_service(FakeMailboxReader())

    with pytest.raises(UnknownMailProviderError):
        service.start("yahoo", BASE)
