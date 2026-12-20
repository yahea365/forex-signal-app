from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    environment: str = os.getenv("IMI_ENV", "development")
    api_token: str = os.getenv("IMI_API_TOKEN", "")
    database_path: str = os.getenv("IMI_DATABASE_PATH", "./data/imi.sqlite3")
    timezone: str = os.getenv("IMI_TIMEZONE", "Europe/Berlin")
    audit_hour: int = int(os.getenv("IMI_AUDIT_HOUR", "22"))
    audit_minute: int = int(os.getenv("IMI_AUDIT_MINUTE", "30"))
    # Background research scheduling is opt-in; production startup must not
    # silently start recurring work unless the operator explicitly enables it.
    enable_scheduler: bool = os.getenv("IMI_ENABLE_SCHEDULER", "false").strip().lower() in {"1", "true", "yes"}


settings = Settings()
Path(settings.database_path).parent.mkdir(parents=True, exist_ok=True)
