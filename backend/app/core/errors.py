from datetime import datetime


class HuntOverError(Exception):
    """Base class for every domain error raised by HuntOver."""


class NotFoundError(HuntOverError):
    """Raised when a requested record does not exist."""


class ApplicationMovedOnError(HuntOverError):
    def __init__(self) -> None:
        super().__init__("This application has moved on and can no longer be undone.")


class ProfileNotFoundError(NotFoundError):
    def __init__(self) -> None:
        super().__init__("No profile has been saved yet.")


class ApplicationNotFoundError(NotFoundError):
    def __init__(self, application_id: int) -> None:
        super().__init__(f"Application {application_id} does not exist.")


class RescoreRunNotFoundError(NotFoundError):
    def __init__(self, run_id: int) -> None:
        super().__init__(f"Re-score run {run_id} does not exist.")


class JobNotFoundError(NotFoundError):
    def __init__(self, job_id: int) -> None:
        super().__init__(f"Job {job_id} does not exist.")


class DuplicateJobError(HuntOverError):
    def __init__(self, existing_job_id: int) -> None:
        super().__init__(f"This job is already in the inbox as job {existing_job_id}.")


class TrainingProgramError(HuntOverError):
    def __init__(self, title: str) -> None:
        super().__init__(f"'{title}' is a training program, not a job, so it is not scored.")


class AiUnavailableError(HuntOverError):
    def __init__(self, reason: str) -> None:
        super().__init__(f"AI is unavailable: {reason}.")


class AiReplyError(HuntOverError):
    """Raised when a model cannot be reached or replies with something unusable."""


class UsageLimitReachedError(HuntOverError):
    def __init__(self, retry_after: datetime | None) -> None:
        super().__init__("The premium provider reported a usage or rate limit.")
        self.retry_after = retry_after


class SecretError(HuntOverError):
    """Raised when a secret cannot be encrypted or decrypted."""


class SyncRunNotFoundError(NotFoundError):
    def __init__(self, run_id: str) -> None:
        super().__init__(f"Sync run {run_id} does not exist.")


class MailSetupError(HuntOverError):
    """Raised when a mailbox cannot be connected because setup is incomplete."""


class MailAccessError(HuntOverError):
    """Raised when a mailbox rejects or fails a request."""


class UnknownMailProviderError(NotFoundError):
    def __init__(self, provider: str, available: list[str]) -> None:
        super().__init__(f"Unknown mail provider '{provider}'. Available: {', '.join(available)}.")


class AtsBoardError(HuntOverError):
    def __init__(self, url: str, reason: str) -> None:
        super().__init__(f"Could not read the job board at {url}: {reason}.")


class AtsRateLimitedError(AtsBoardError):
    def __init__(self, url: str, retry_after_seconds: int) -> None:
        super().__init__(url, "rate limited (HTTP 429)")
        self.retry_after_seconds = retry_after_seconds


class AtsNotDetectedError(NotFoundError):
    def __init__(self, company: str) -> None:
        super().__init__(f"No public job board was found for '{company}'.")


class WatchedCompanyNotFoundError(NotFoundError):
    def __init__(self, company_id: int) -> None:
        super().__init__(f"Watched company {company_id} does not exist.")


class JobExcludedError(HuntOverError):
    def __init__(self, job_id: int, reason: str) -> None:
        super().__init__(f"Job {job_id} is excluded ({reason}), so it is not scored.")


class JobAdTooThinError(HuntOverError):
    def __init__(self, job_id: int, length: int) -> None:
        super().__init__(
            f"Job {job_id} has only {length} characters of ad text and the full ad could not be "
            "fetched, so no letter was written from a stub. Paste the full ad to continue."
        )


class CvImportError(HuntOverError):
    """Raised when an uploaded CV cannot be read or understood."""


class WebSearchError(HuntOverError):
    """Raised when the web search service fails or refuses the request."""


class CvFileMissingError(HuntOverError):
    """Raised when the original CV file kept for a profile cannot be found."""


class LetterNotFoundError(NotFoundError):
    def __init__(self, job_id: int, version: int | None) -> None:
        which = "any cover letter" if version is None else f"cover letter version {version}"
        super().__init__(f"Job {job_id} has no {which}. Draft one first.")


class LetterTextDeletedError(HuntOverError):
    def __init__(self, job_id: int, version: int) -> None:
        super().__init__(
            f"The text of cover letter version {version} for job {job_id} was deleted after the "
            "retention period. Draft a new one."
        )


class AnswerNotFoundError(NotFoundError):
    def __init__(self, answer_id: int) -> None:
        super().__init__(f"Saved answer {answer_id} does not exist.")


class FollowUpNotFoundError(NotFoundError):
    def __init__(self, follow_up_id: int) -> None:
        super().__init__(f"Follow-up {follow_up_id} does not exist.")


class ReviewItemNotFoundError(NotFoundError):
    def __init__(self, item_id: int) -> None:
        super().__init__(f"Review item {item_id} does not exist.")
