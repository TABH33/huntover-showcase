from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import provide_inbox_service, provide_resolver_service
from app.modules.inbox import InboxService, JobResolution
from app.modules.resolver import ResolverLine, ResolverService, ResolverSummary, summarize

router = APIRouter(prefix="/resolver", tags=["resolver"])

InboxDependency = Annotated[InboxService, Depends(provide_inbox_service)]
ResolverDependency = Annotated[ResolverService, Depends(provide_resolver_service)]


@router.get("/summary")
def read_summary(inbox: InboxDependency) -> ResolverSummary:
    return summarize(inbox.list_jobs())


@router.get("/results")
def read_results(inbox: InboxDependency, limit: int = 50) -> list[ResolverLine]:
    checked = [job for job in inbox.list_jobs() if job.resolver_checked_at is not None]
    checked.sort(key=lambda job: job.resolver_checked_at, reverse=True)
    return [
        ResolverLine(
            job_id=job.id,
            title=job.title,
            company=job.company,
            status=job.resolver_status,
            apply_email=job.apply_email,
            ats_kind=job.ats_kind,
        )
        for job in checked[:limit]
    ]


@router.post("/jobs/{job_id}")
def resolve_job(job_id: int, inbox: InboxDependency, resolver: ResolverDependency) -> JobResolution:
    return resolver.resolve(inbox.get_job(job_id))
