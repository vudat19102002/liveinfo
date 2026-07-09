from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = Field(default="LiveInfo", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    app_debug: bool = Field(default=True, alias="APP_DEBUG")
    app_host: str = Field(default="0.0.0.0", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")

    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/liveinfo",
        alias="DATABASE_URL",
    )
    database_url_direct: str = Field(default="", alias="DATABASE_URL_DIRECT")
    database_url_pgbouncer: str = Field(default="", alias="DATABASE_URL_PGBOUNCER")
    database_use_pgbouncer: bool = Field(default=False, alias="DATABASE_USE_PGBOUNCER")
    database_pool_pre_ping: bool = Field(default=True, alias="DATABASE_POOL_PRE_PING")

    celery_broker_url: str = Field(default="redis://localhost:6379/0", alias="CELERY_BROKER_URL")
    celery_result_backend: str = Field(
        default="redis://localhost:6379/0",
        alias="CELERY_RESULT_BACKEND",
    )

    collector_http_timeout_seconds: float = Field(default=10.0, alias="COLLECTOR_HTTP_TIMEOUT_SECONDS")
    collector_discovery_timeout_seconds: float = Field(
        default=10.0,
        alias="COLLECTOR_DISCOVERY_TIMEOUT_SECONDS",
    )
    collector_retry_attempts: int = Field(default=2, alias="COLLECTOR_RETRY_ATTEMPTS")

    claude_api_key: str = Field(default="", alias="CLAUDE_API_KEY")
    ai_provider_filter: str = Field(default="claude", alias="AI_PROVIDER_FILTER")
    ai_provider_editorial: str = Field(default="claude", alias="AI_PROVIDER_EDITORIAL")
    ai_provider_recheck: str = Field(default="claude", alias="AI_PROVIDER_RECHECK")
    claude_model_summary: str = Field(default="claude-3-5-haiku-latest", alias="CLAUDE_MODEL_SUMMARY")
    claude_model_editor: str = Field(default="claude-3-5-sonnet-latest", alias="CLAUDE_MODEL_EDITOR")
    claude_model_filter: str = Field(default="claude-3-5-haiku-latest", alias="CLAUDE_MODEL_FILTER")
    claude_model_recheck: str = Field(default="claude-3-5-haiku-latest", alias="CLAUDE_MODEL_RECHECK")
    claude_timeout_seconds: float = Field(default=30.0, alias="CLAUDE_TIMEOUT_SECONDS")
    claude_max_retries: int = Field(default=2, alias="CLAUDE_MAX_RETRIES")
    claude_summary_max_tokens: int = Field(default=220, alias="CLAUDE_SUMMARY_MAX_TOKENS")
    claude_editor_max_tokens: int = Field(default=800, alias="CLAUDE_EDITOR_MAX_TOKENS")
    claude_economy_editor_max_tokens: int = Field(default=500, alias="CLAUDE_ECONOMY_EDITOR_MAX_TOKENS")


    claude_filter_max_tokens: int = Field(default=120, alias="CLAUDE_FILTER_MAX_TOKENS")
    claude_recheck_max_tokens: int = Field(default=120, alias="CLAUDE_RECHECK_MAX_TOKENS")
    processor_raw_limit: int = Field(default=10, alias="PROCESSOR_RAW_LIMIT")
    processor_recheck_only_warnings: bool = Field(default=True, alias="PROCESSOR_RECHECK_ONLY_WARNINGS")
    automation_stagger_base_seconds: float = Field(default=1.0, alias="AUTOMATION_STAGGER_BASE_SECONDS")
    ai_rate_limit_enabled: bool = Field(default=False, alias="AI_RATE_LIMIT_ENABLED")
    ai_rate_limit_redis_url: str = Field(default="", alias="AI_RATE_LIMIT_REDIS_URL")
    ai_rate_limit_namespace: str = Field(default="liveinfo:claude", alias="AI_RATE_LIMIT_NAMESPACE")
    ai_rate_limit_requests_per_minute: int = Field(default=60, alias="AI_RATE_LIMIT_REQUESTS_PER_MINUTE")
    ai_rate_limit_tokens_per_minute: int = Field(default=120000, alias="AI_RATE_LIMIT_TOKENS_PER_MINUTE")
    ai_cost_rates_json: str = Field(default="{}", alias="AI_COST_RATES_JSON")
    perplexity_api_key: str = Field(default="", alias="PERPLEXITY_API_KEY")
    grok_api_key: str = Field(default="", alias="GROK_API_KEY")

    telegram_bot_token: str = Field(default="", alias="TELEGRAM_BOT_TOKEN")
    telegram_manager_chat_ids: str = Field(default="", alias="TELEGRAM_MANAGER_CHAT_IDS")
    telegram_aggregated_alerts_only: bool = Field(default=False, alias="TELEGRAM_AGGREGATED_ALERTS_ONLY")
    telegram_alert_interval_minutes: int = Field(default=30, alias="TELEGRAM_ALERT_INTERVAL_MINUTES")

    cms_webhook_url: str = Field(default="", alias="CMS_WEBHOOK_URL")
    cms_output_dir: str = Field(default="/app/output/xml", alias="CMS_OUTPUT_DIR")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
