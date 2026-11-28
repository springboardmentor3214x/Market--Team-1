from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./stockresearch.db"
    jwt_secret: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    cors_origins: str = "http://localhost:5173"
    anthropic_api_key: str | None = None
    llm_model: str = "claude-sonnet-5-5"
    news_api_key: str | None = None      # optional: https://newsapi.org (check their terms for your use)
    sec_user_agent: str = "StockResearchDesk student-project contact@example.com"  # SEC requires a contact
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
