"""Application configuration loaded from environment / .env file."""

from functools import lru_cache
from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Vincere
    vincere_tenant_id: str = Field(..., description="Vincere tenant slug")
    vincere_api_key: str = Field(..., description="Vincere API key / id-token")
    vincere_base_url: str | None = Field(
        default=None,
        description="Override for Vincere base URL (optional)",
    )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def vincere_api_base(self) -> str:
        if self.vincere_base_url:
            return self.vincere_base_url.rstrip("/")
        return f"https://{self.vincere_tenant_id}.vincere.io/api/v2"

    # Twilio
    twilio_account_sid: str = Field(..., description="Twilio Account SID")
    twilio_auth_token: str = Field(..., description="Twilio Auth Token")
    twilio_from_number: str = Field(..., description="Twilio sender number (E.164)")

    # Database
    database_url: str = Field(
        default="sqlite:///vinny_automate.db",
        description="SQLAlchemy database URL",
    )

    # Scheduler
    poll_cron_minutes: str = Field(
        default="*/15",
        description="Cron minute expression for the polling loop",
    )

    # SMS templates
    template_interview_reminder: str = Field(
        default=(
            "Hi {candidate_name}, just a reminder that you have an interview for "
            "{job_title} at {company} tomorrow at {interview_time}. Best of luck! "
            "– {consultant_name}"
        )
    )
    template_placement_goodluck: str = Field(
        default=(
            "Hi {candidate_name}, wishing you all the best on your first day at "
            "{company} as {job_title}! We're rooting for you. – {consultant_name}"
        )
    )

    # Timezone
    timezone: str = Field(default="Australia/Sydney")

    # Logging
    log_level: str = Field(default="INFO")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
