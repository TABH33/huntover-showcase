from typing import Annotated

from fastapi import Depends

from app.api.dependencies import (
    provide_answer_service,
    provide_applied_service,
    provide_document_service,
    provide_follow_up_service,
    provide_inbox_service,
    provide_scoring_service,
    provide_tracker_service,
)
from app.api.mail_dependencies import provide_review_queue
from app.core.config import load_settings
from app.modules.action_center import (
    ActionCenterService,
    ActionRules,
    ActionSources,
    AdPasteWorkflow,
    ApplicationActions,
    ApplicationSources,
    ApplyParts,
    CandidateSources,
    PasteParts,
    ReviewActions,
)
from app.modules.answers import AnswerBankService
from app.modules.applied import AppliedJobsService
from app.modules.documents import DocumentService
from app.modules.email_watcher import ReviewQueue
from app.modules.followups import FollowUpService
from app.modules.inbox import InboxService
from app.modules.scoring import ScoringService, build_scoring_rules
from app.modules.tracker import TrackerService

ONE_JOB_AT_A_TIME = 1
READY_LIMIT = 10
QUICK_APPLY_LIMIT = 15


def provide_action_rules() -> ActionRules:
    settings = load_settings()
    return ActionRules(
        threshold=settings.fit_score_threshold,
        quick_apply_limit=QUICK_APPLY_LIMIT,
        ready_limit=READY_LIMIT,
        follow_up_days=settings.follow_up_after_days,
        scoring=build_scoring_rules(settings, ONE_JOB_AT_A_TIME),
    )


def provide_application_sources(
    tracker: Annotated[TrackerService, Depends(provide_tracker_service)],
    follow_ups: Annotated[FollowUpService, Depends(provide_follow_up_service)],
    review: Annotated[ReviewQueue, Depends(provide_review_queue)],
) -> ApplicationSources:
    return ApplicationSources(tracker, follow_ups, review)


def provide_candidate_sources(
    scoring: Annotated[ScoringService, Depends(provide_scoring_service)],
    applied: Annotated[AppliedJobsService, Depends(provide_applied_service)],
    documents: Annotated[DocumentService, Depends(provide_document_service)],
) -> CandidateSources:
    return CandidateSources(scoring, applied, documents)


def provide_action_sources(
    applications: Annotated[ApplicationSources, Depends(provide_application_sources)],
    candidates: Annotated[CandidateSources, Depends(provide_candidate_sources)],
    answers: Annotated[AnswerBankService, Depends(provide_answer_service)],
) -> ActionSources:
    return ActionSources(applications, candidates, answers)


def provide_action_center_service(
    sources: Annotated[ActionSources, Depends(provide_action_sources)],
    rules: Annotated[ActionRules, Depends(provide_action_rules)],
) -> ActionCenterService:
    return ActionCenterService(sources, rules)


def provide_paste_workflow(
    inbox: Annotated[InboxService, Depends(provide_inbox_service)],
    scoring: Annotated[ScoringService, Depends(provide_scoring_service)],
    documents: Annotated[DocumentService, Depends(provide_document_service)],
) -> PasteParts:
    return PasteParts(inbox, scoring, documents)


def provide_ad_paste_workflow(
    parts: Annotated[PasteParts, Depends(provide_paste_workflow)],
    rules: Annotated[ActionRules, Depends(provide_action_rules)],
) -> AdPasteWorkflow:
    return AdPasteWorkflow(parts, rules)


def provide_apply_parts(
    tracker: Annotated[TrackerService, Depends(provide_tracker_service)],
    inbox: Annotated[InboxService, Depends(provide_inbox_service)],
    documents: Annotated[DocumentService, Depends(provide_document_service)],
) -> ApplyParts:
    return ApplyParts(tracker, inbox, documents)


def provide_application_actions(
    parts: Annotated[ApplyParts, Depends(provide_apply_parts)],
    rules: Annotated[ActionRules, Depends(provide_action_rules)],
) -> ApplicationActions:
    return ApplicationActions(parts, rules)


def provide_review_actions(
    queue: Annotated[ReviewQueue, Depends(provide_review_queue)],
    tracker: Annotated[TrackerService, Depends(provide_tracker_service)],
) -> ReviewActions:
    return ReviewActions(queue, tracker)
