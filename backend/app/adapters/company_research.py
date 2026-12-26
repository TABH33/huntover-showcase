from typing import Protocol

from pydantic import BaseModel

from app.core.ai import AiRequest, TaskAi, TaskType
from app.core.company_facts import CompanyFact

BASIS = "The AI model's general knowledge, not a live web search. Verify before relying on it."
SITE_BASIS = "Text of the company website read on {day}, summarised by the AI model."
INSTRUCTIONS = (
    "You research companies for a job seeker. You have no web access: use only what you reliably "
    "know and write 'unknown' instead of guessing. Reply with only a JSON object: "
    '{"summary": <string>, "product": <string>, "tech_stack": [<strings>], '
    '"recent_news": [<strings>], "hiring_manager": <string>, '
    '"facts": [{"statement": <string>, "source_url": <string>}]}. '
    "Under WEBSITE TEXT every page starts with a line 'PAGE <address>'. Put in facts the "
    "concrete things about the company that those pages state (size, counts, locations, "
    "products, history), at most 8, each as one short sentence copied faithfully, with the "
    "address of the page that states it as source_url. Copy numbers exactly as the page prints "
    "them. If the pages give different figures for the same thing, use the lower one with "
    "'more than'. Never put anything from memory in facts."
)
EVIDENCE_VERSION = 2


class CompanyResearch(BaseModel):
    summary: str
    product: str
    tech_stack: list[str]
    recent_news: list[str]
    hiring_manager: str
    basis: str = BASIS
    website: str = ""
    facts: list[CompanyFact] = []
    evidence_version: int = 0


class CompanyResearcher(Protocol):
    def research(self, company: str, job_text: str, site_text: str = "") -> CompanyResearch: ...


class AiCompanyResearcher:
    def __init__(self, ai: TaskAi) -> None:
        self._ai = ai

    def research(self, company: str, job_text: str, site_text: str = "") -> CompanyResearch:
        prompt = f"COMPANY\n{company}\n\nJOB\n{job_text}"
        if site_text:
            prompt += f"\n\nWEBSITE TEXT (use this, not memory)\n{site_text}"
        request = AiRequest(TaskType.DEEP_RESEARCH, INSTRUCTIONS, prompt, subject=company)
        return self._ai.complete_structured(request, CompanyResearch)
