from pydantic_settings import BaseSettings, SettingsConfigDict

# A sentinel that is unmistakably not a real key. In production the app
# (see app/main.py lifespan) refuses to start while the SECRET_KEY is still
# one of these placeholder values.
_INSECURE_KEY_MARKERS = ("CHANGE-THIS", "change-me")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    APP_NAME: str = "realtime-chat-platform"
    APP_ENV: str = "dev"
    SECRET_KEY: str = "CHANGE-THIS-IN-PRODUCTION-USE-SECRETS-MANAGER"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    DATABASE_URL: str = "sqlite:///./chat.db"
    REDIS_URL: str = "redis://localhost:6379/0"
    RATE_LIMIT_PER_MINUTE: int = 60


settings = Settings()
