from sqlmodel import SQLModel


class ApplicantFields(SQLModel):
    first_name: str
    last_name: str
    full_name: str
    email: str
    phone: str
    location: str
    linkedin: str
    github: str
    portfolio: str


class AssistPack(SQLModel):
    job_id: int
    title: str
    company: str
    apply_url: str
    applicant: ApplicantFields
    cover_letter: str
    cover_letter_file_url: str
    cv_url: str
    cv_filename: str
