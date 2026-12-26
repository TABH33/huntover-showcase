from enum import StrEnum

from pydantic import BaseModel, field_validator


class EmailCategory(StrEnum):
    REJECTION = "rejection"
    INTERVIEW_INVITE = "interview_invite"
    ASSESSMENT = "assessment"
    OFFER = "offer"
    ACKNOWLEDGEMENT = "acknowledgement"
    CLOSED = "closed"
    EMPLOYER_ACTIVITY = "employer_activity"
    JOB_ALERT = "job_alert"
    OTHER = "other"


class JobListing(BaseModel):
    title: str
    company: str
    location: str = ""
    salary: str = ""
    url: str = ""


class EmailClassification(BaseModel):
    category: EmailCategory
    company: str = ""
    role: str = ""
    job_url: str = ""
    listings: list[JobListing] = []
    employer_name: str = ""
    employer_message: str = ""

    @field_validator("category", mode="before")
    @classmethod
    def normalise_category(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower().replace(" ", "_").replace("-", "_")
        return value
