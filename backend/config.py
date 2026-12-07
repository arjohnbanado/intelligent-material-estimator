from pathlib import Path
from pydantic import Field, SecretStr

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    drawing_storage_dir: Path = Path(__file__).resolve().parent.parent / "storage"
    db_host: str
    db_port: int = 5432
    db_name: str
    db_user: str
    db_password: str

    jwt_secret_key: SecretStr = Field(min_length=32)
    jwt_access_token_expire_minutes: int = Field(default=60, gt=0)
    refresh_token_days: int = Field(default=7, gt=0)
    session_inactivity_days: int = Field(default=3, gt=0)
    refresh_grace_seconds: int = Field(default=5, ge=0)
    auth_cookie_secure: bool = True


    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )


settings = Settings()
