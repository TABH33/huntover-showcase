from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import Depends, Query

from app.adapters.email_classification import (
    AiEmailClassifier,
    EmailClassifier,
    TemplateFirstClassifier,
)
from app.adapters.gmail_reader import GmailReader
from app.adapters.mailbox import MailboxReader
from app.adapters.outlook_reader import GRAPH_URL, OutlookReader
from app.adapters.secret_cipher import FernetCipher, SecretCipher, UnavailableCipher
from app.api.dependencies import AiDependency, provide_tracker_service
from app.api.identity import CurrentUserId, SessionDependency
from app.core.config import load_settings
from app.core.errors import MailAccessError
from app.modules.email_watcher import (
    ConnectionService,
    ConnectionStores,
    MailTriage,
    ProposalRules,
    ProposalService,
    ReviewQueue,
    SqlAuthorizationStore,
    SqlConnectionStore,
    SqlMailLedger,
    SyncRules,
    SyncService,
    find_authorization_owner,
)
from app.modules.tracker import TrackerService

GRAPH_TIMEOUT_SECONDS = 30


def provide_secret_cipher() -> SecretCipher:
    secret_key = load_settings().secret_key
    return FernetCipher(secret_key) if secret_key else UnavailableCipher()


def provide_mail_providers() -> dict[str, MailboxReader]:
    settings = load_settings()
    graph = httpx.Client(base_url=GRAPH_URL, timeout=GRAPH_TIMEOUT_SECONDS)
    readers: list[MailboxReader] = [GmailReader(Path(settings.google_oauth_client_file))]
    if settings.outlook_enabled:
        readers.append(OutlookReader(settings.ms_client_id, graph))
    return {reader.name: reader for reader in readers}


def provide_redirect_base() -> str:
    return load_settings().public_base_url.rstrip("/")


@dataclass(frozen=True)
class MailSetup:
    providers: dict[str, MailboxReader]
    cipher: SecretCipher


def provide_mail_setup(
    providers: Annotated[dict[str, MailboxReader], Depends(provide_mail_providers)],
    cipher: Annotated[SecretCipher, Depends(provide_secret_cipher)],
) -> MailSetup:
    return MailSetup(providers, cipher)


MailSetupDependency = Annotated[MailSetup, Depends(provide_mail_setup)]


def build_connection_service(
    session: SessionDependency, user_id: int, setup: MailSetup
) -> ConnectionService:
    stores = ConnectionStores(
        SqlConnectionStore(session, user_id), SqlAuthorizationStore(session, user_id)
    )
    senders = {
        name: reader for name, reader in setup.providers.items() if isinstance(reader, GmailReader)
    }
    return ConnectionService(stores, setup.providers, setup.cipher).with_senders(senders)


def provide_connection_service(
    session: SessionDependency, user_id: CurrentUserId, setup: MailSetupDependency
) -> ConnectionService:
    return build_connection_service(session, user_id, setup)


def provide_callback_connection_service(
    session: SessionDependency, setup: MailSetupDependency, state: Annotated[str, Query()]
) -> ConnectionService:
    owner = find_authorization_owner(session, state)
    if owner is None:
        raise MailAccessError("This sign-in link is unknown or has expired. Start again.")
    return build_connection_service(session, owner, setup)


def provide_email_classifier(ai: AiDependency) -> EmailClassifier:
    return TemplateFirstClassifier(AiEmailClassifier(ai))


def provide_mail_ledger(session: SessionDependency, user_id: CurrentUserId) -> SqlMailLedger:
    return SqlMailLedger(session, user_id)


def provide_mail_triage(
    tracker: Annotated[TrackerService, Depends(provide_tracker_service)],
    classifier: Annotated[EmailClassifier, Depends(provide_email_classifier)],
    ledger: Annotated[SqlMailLedger, Depends(provide_mail_ledger)],
) -> MailTriage:
    platform_domains = load_settings().mail_job_sender_domains
    return MailTriage(classifier, tracker, ledger).with_platform_domains(platform_domains)


def build_sync_rules(max_messages: int | None = None) -> SyncRules:
    settings = load_settings()
    return SyncRules(
        job_sender_domains=settings.mail_job_sender_domains,
        lookback_days=settings.mail_lookback_days,
        max_messages=max_messages or settings.mail_max_messages_per_sync,
    )


def provide_sync_service(
    connections: Annotated[ConnectionService, Depends(provide_connection_service)],
    triage: Annotated[MailTriage, Depends(provide_mail_triage)],
) -> SyncService:
    return SyncService(connections, triage, build_sync_rules())


def provide_triage_for_rematch(
    triage: Annotated[MailTriage, Depends(provide_mail_triage)],
) -> MailTriage:
    return triage


def provide_review_queue(
    ledger: Annotated[SqlMailLedger, Depends(provide_mail_ledger)],
) -> ReviewQueue:
    return ReviewQueue(ledger)


def provide_proposal_service(
    tracker: Annotated[TrackerService, Depends(provide_tracker_service)],
    ledger: Annotated[SqlMailLedger, Depends(provide_mail_ledger)],
) -> ProposalService:
    rules = ProposalRules(platform_domains=load_settings().mail_job_sender_domains)
    return ProposalService(tracker, ledger, rules)
