from enum import StrEnum
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.ai import ProviderTier, TaskType
from app.core.role_families import DEFAULT_ROLE_FAMILIES, UNLISTED_ROLE_WEIGHT, RoleFamily
from app.core.role_keywords import (
    DEFAULT_HOME_PLACES,
    DEFAULT_OTHER_PLACES,
    DEFAULT_REJECT_KEYWORDS,
    DEFAULT_TITLE_KEYWORDS,
)

DEFAULT_JOB_SENDER_DOMAINS = [
    "seek.com.au",
    "seek.com",
    "linkedin.com",
    "indeed.com",
    "jora.com",
    "gradconnection.com",
    "workable.com",
    "smartrecruiters.com",
    "ashbyhq.com",
    "greenhouse.io",
    "greenhouse-mail.io",
    "lever.co",
    "jobadder.com",
]


class PremiumMode(StrEnum):
    NONE = "none"
    API_KEY = "api_key"
    SUBSCRIPTION = "subscription"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./data/huntover.db"
    documents_dir: str = "./data/tmp/documents"
    premium_effort: str = ""
    premium_responses_dir: str = "./data/premium_responses"
    cv_dir: str = "./data/cv"
    tavily_api_key: str = ""
    document_file_days: int = 7
    letter_retention_days: int = 90
    default_user_id: int = 1
    secret_key: str = ""
    public_base_url: str = "http://localhost:8000"

    google_oauth_client_file: str = "./data/secrets/google_oauth_client.json"
    outlook_enabled: bool = False
    ms_client_id: str = ""
    mail_job_sender_domains: list[str] = DEFAULT_JOB_SENDER_DOMAINS
    discovery_names_per_run: int = 60
    watchlist_seed: list[str] = [
        "Canva", "Atlassian", "Leonardo.ai", "SafetyCulture", "Airwallex", "Employment Hero",
        "Linktree", "Culture Amp", "Rokt", "Immutable", "PlaySide", "SMG Studio", "Halfbrick",
    ]  # fmt: skip
    research_top_matches: int = 10
    daily_pipeline_hour: int = 20
    nightly_cleanup_hour: int = 3
    research_cache_days: int = 30
    fit_score_threshold: int = 60
    scoring_batch_limit: int = 40
    scoring_backlog_limit: int = 5000
    applied_company_cooldown_days: int = 30
    daily_application_target: int = 15
    autopilot_min_fit_score: int = 70
    title_letters_per_run: int = 15
    letter_batch_size: int = 1
    resolver_jobs_per_run: int = 40
    resolver_jobs_per_day: int = 80
    resolver_request_budget: int = 150
    resolver_render_pages: bool = True
    resolver_render_budget: int = 12
    search_queries_per_day: int = 30
    search_cache_days: int = 30
    email_apply_enabled: bool = False
    email_daily_cap: int = 10
    email_company_cooldown_days: int = 30
    email_spacing_minutes_min: int = 10
    email_spacing_minutes_max: int = 30
    email_window_start_hour: int = 9
    email_window_end_hour: int = 17
    email_preview_days: int = 7
    daily_report_enabled: bool = True
    dashboard_url: str = "http://localhost:5173"
    speculative_weekly_cap: int = 3
    speculative_company_days: int = 90
    follow_up_after_days: int = 10
    follow_up_batch_limit: int = 5
    follow_up_hour: int = 8
    scoring_title_keywords: list[str] = DEFAULT_TITLE_KEYWORDS
    scoring_reject_keywords: list[str] = DEFAULT_REJECT_KEYWORDS
    scoring_home_places: list[str] = DEFAULT_HOME_PLACES
    scoring_other_places: list[str] = DEFAULT_OTHER_PLACES
    scoring_role_families: list[RoleFamily] = DEFAULT_ROLE_FAMILIES
    scoring_unlisted_role_weight: float = UNLISTED_ROLE_WEIGHT
    title_only_score_cap: int = 70
    training_program_sender_domains: list[str] = ["trainco.example", "bootcamp.example"]
    training_program_title_phrases: list[str] = ["start your tech career"]
    mail_lookback_days: int = 30
    daily_sync_hour: int = 19
    scheduler_timezone: str = "Australia/Sydney"
    mail_max_messages_per_sync: int = 100

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:4b"
    ollama_fast_model: str = "qwen3:1.7b"
    ollama_writing_model: str = "qwen2.5:3b-instruct"
    ollama_embedding_model: str = "nomic-embed-text"
    answer_similarity_threshold: float = 0.8
    local_model_concurrency: int = 1

    premium_provider: PremiumMode = PremiumMode.NONE
    premium_model: str = "claude-sonnet-5-5"
    anthropic_api_key: str = ""
    subscription_owner_user_id: int = 1
    routing_overrides: dict[TaskType, ProviderTier] = {}

    premium_calls_per_day: int = 20
    premium_tokens_per_day: int = 200_000
    premium_monthly_budget_aud: float = 10.0
    premium_input_aud_per_million: float = 4.5
    premium_output_aud_per_million: float = 22.5
    limit_pause_hours: int = 5


@lru_cache
def load_settings() -> Settings:
    return Settings()
