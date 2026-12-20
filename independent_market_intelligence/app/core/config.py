from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    environment: str = os.getenv("IMI_ENV", "production")
    api_token: str = os.getenv("IMI_API_TOKEN", "")
    database_path: str = os.getenv("IMI_DATABASE_PATH", "./data/imi.sqlite3")
    timezone: str = os.getenv("IMI_TIMEZONE", "Europe/Berlin")
    audit_hour: int = int(os.getenv("IMI_AUDIT_HOUR", "22"))
    audit_minute: int = int(os.getenv("IMI_AUDIT_MINUTE", "30"))
    # Nightly research audits are enabled by default; set IMI_ENABLE_SCHEDULER=false to disable.
    enable_scheduler: bool = os.getenv("IMI_ENABLE_SCHEDULER", "true").strip().lower() in {"1", "true", "yes"}


settings = Settings()
Path(settings.database_path).parent.mkdir(parents=True, exist_ok=True)
