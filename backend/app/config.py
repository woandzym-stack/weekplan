from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET = "change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WEEKPLAN_", env_file=".env", extra="ignore")

    environment: str = "dev"
    database_url: str = "sqlite:///./data/weekplan.db"
    secret_key: str = DEFAULT_SECRET

    apple_bundle_id: str = "com.example.weekplan"
    apple_team_id: Optional[str] = None
    apple_key_id: Optional[str] = None
    apple_private_key_path: Optional[str] = None

    default_timezone: str = "Asia/Hong_Kong"

    pairing_code_ttl_minutes: int = 10
    pairing_max_attempts: int = 10
    pairing_window_seconds: int = 600

    @property
    def apple_server_calls_enabled(self) -> bool:
        """Token exchange / revoke need the team id, key id and .p8 key."""
        return bool(self.apple_team_id and self.apple_key_id and self.apple_private_key_path)

    def validate_for_runtime(self) -> None:
        if self.environment == "prod":
            if self.secret_key == DEFAULT_SECRET or len(self.secret_key) < 32:
                raise RuntimeError("WEEKPLAN_SECRET_KEY must be set to a long random value in prod")
            if not self.apple_server_calls_enabled:
                raise RuntimeError("Apple team id / key id / private key path are required in prod")


@lru_cache
def get_settings() -> Settings:
    return Settings()
