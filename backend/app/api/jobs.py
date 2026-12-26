from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from starlette.responses import Response

from app.adapters.company_research import CompanyResearch
from app.api.dependencies import (
    provide_applied_service,
    provide_document_service,
    provide_inbox_service,
    provide_research_service,
    provide_scoring_service,
)
from app.api.job_dependencies import provide_rescore_launcher
from app.core.config import load_settings
from app.modules.applied import AppliedJobsService
from app.modules.documents import DocumentService, LetterRecord
from app.modules.inbox import (
    CleanReport,
    FitDetails,
    InboxService,
    JobRecord,
    NewJob,
    PastedAd,
)
from app.modules.rescore import RescoreLauncher
from app.modules.research import ResearchService
from app.modules.scoring import ScoringReport, ScoringService, build_scoring_rules

DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class JobFilters(BaseModel):
    include_excluded: bool = False
    min_score: int = 0


router = APIRouter(prefix="/jobs", tags=["jobs"])

AppliedServiceDependency = Annotated[AppliedJobsService, Depends(provide_applied_service)]
InboxServiceDependency = Annotated[InboxService, Depends(provide_inbox_service)]
ScoringServiceDependency = Annotated[ScoringService, Depends(provide_scoring_service)]
ResearchServiceDependency = Annotated[ResearchService, Depends(provide_research_service)]
DocumentServiceDependency = Annotated[DocumentService, Depends(provide_document_service)]


@router.post("", status_code=201)
def add_job(new: NewJob, service: InboxServiceDependency) -> JobRecord:
    return service.add_job(new)


@router.get("")
def list_jobs(
    service: InboxServiceDependency,
    applied: AppliedServiceDependency,
    filters: Annotated[JobFilters, Query()],
) -> list[JobRecord]:
    jobs = service.list_jobs(filters.include_excluded)
    min_score = filters.min_score
    shown = [job for job in jobs if (job.fit_score or 0) >= min_score] if min_score else jobs
    return applied.annotate(shown)


@router.get("/top")
def top_jobs(
    scoring: ScoringServiceDependency, applied: AppliedServiceDependency, limit: int = 10
) -> list[JobRecord]:
    qualified = scoring.qualified_jobs(load_settings().fit_score_threshold)
    return applied.recommendable(qualified)[:limit]


@router.post("/score-new")
def score_new_jobs(
    service: ScoringServiceDependency, applied: AppliedServiceDependency, limit: int = 20
) -> ScoringReport:
    skipped = applied.applied_job_ids(service.waiting_jobs())
    rules = build_scoring_rules(load_settings(), limit).model_copy(update={"skip_job_ids": skipped})
    return service.score_new(rules)


@router.post("/rerank")
def rerank_jobs(service: ScoringServiceDependency) -> dict[str, int]:
    rules = build_scoring_rules(load_settings(), batch_limit=0)
    return {"changed": service.rerank(rules)}


@router.post("/rescore", status_code=202)
def rescore_jobs(
    launcher: Annotated[RescoreLauncher, Depends(provide_rescore_launcher)],
    minimum_score: int = 50,
) -> JSONResponse:
    return JSONResponse(launcher.launch(minimum_score).model_dump(mode="json"), status_code=202)


@router.post("/clean")
def clean_inbox(service: InboxServiceDependency) -> CleanReport:
    return service.clean()


@router.post("/exclude-training-programs")
def exclude_training_programs(service: InboxServiceDependency) -> dict[str, int]:
    return {"excluded": service.exclude_training_programs()}


@router.get("/{job_id}")
def read_job(job_id: int, service: InboxServiceDependency) -> JobRecord:
    return service.get_job(job_id)


@router.put("/{job_id}/ad")
def paste_full_ad(job_id: int, ad: PastedAd, service: InboxServiceDependency) -> JobRecord:
    service.record_full_description(job_id, ad.description)
    return service.get_job(job_id)


@router.post("/{job_id}/score")
def score_job(job_id: int, service: ScoringServiceDependency) -> FitDetails:
    return service.score_job(job_id, build_scoring_rules(load_settings(), batch_limit=1))


@router.get("/{job_id}/research")
def read_cached_research(job_id: int, service: ResearchServiceDependency) -> CompanyResearch | None:
    return service.cached_research(job_id)


@router.post("/{job_id}/dismiss", status_code=204)
def dismiss_job(job_id: int, service: InboxServiceDependency) -> Response:
    service.dismiss(job_id)
    return Response(status_code=204)


@router.put("/{job_id}/pin", status_code=204)
def pin_job(job_id: int, service: InboxServiceDependency) -> Response:
    service.set_pinned(job_id, True)
    return Response(status_code=204)


@router.delete("/{job_id}/pin", status_code=204)
def unpin_job(job_id: int, service: InboxServiceDependency) -> Response:
    service.set_pinned(job_id, False)
    return Response(status_code=204)


@router.post("/{job_id}/research")
def research_company(job_id: int, service: ResearchServiceDependency) -> CompanyResearch:
    return service.research_company(job_id)


@router.post("/{job_id}/cover-letter", status_code=201)
def draft_cover_letter(job_id: int, service: DocumentServiceDependency) -> LetterRecord:
    return service.draft_cover_letter(job_id)


@router.post("/{job_id}/title-based-letter", status_code=201)
def draft_title_based_letter(job_id: int, service: DocumentServiceDependency) -> LetterRecord:
    return service.draft_title_based_letter(job_id)


@router.get("/{job_id}/cover-letters")
def list_cover_letters(job_id: int, service: DocumentServiceDependency) -> list[LetterRecord]:
    return service.list_letters(job_id)


@router.get("/{job_id}/cover-letter/file")
def download_cover_letter(
    job_id: int, service: DocumentServiceDependency, version: int | None = None
) -> FileResponse:
    path = service.create_cover_letter_file(job_id, version)
    return FileResponse(path, media_type=DOCX_MEDIA_TYPE, filename=path.name)
