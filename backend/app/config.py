"""Central configuration. Every secret comes from the environment; nothing is hard-coded."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "development"  # development | production | test
    database_url: str = "postgresql://postgres:postgres@127.0.0.1:5432/tnai"
    db_pool_size: int = 10
    cors_origins: str = "http://localhost:5173"
    public_api_url: str = "http://localhost:8000"

    # --- auth
    auth_mode: str = "local"  # local | supabase
    jwt_secret: str = "dev-only-change-me-dev-only-change-me"
    jwt_ttl_minutes: int = 720
    supabase_url: str = ""
    supabase_jwt_secret: str = ""  # legacy HS256 projects; leave empty to use JWKS
    super_admin_emails: str = ""  # comma separated

    # --- encryption of tenant secrets at rest (Fernet key, urlsafe base64 32 bytes)
    encryption_key: str = ""

    # --- LLM
    llm_provider: str = "auto"  # auto | gemini | groq | simulated
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    llm_timeout_seconds: float = 30
    # USD per 1M tokens, used only for cost *estimates* shown in dashboards
    llm_price_input_per_m: float = 0.30
    llm_price_output_per_m: float = 2.50
    embedding_price_per_m: float = 0.15

    # --- WhatsApp Cloud API (platform-level Meta app; per-tenant tokens live encrypted in the DB)
    whatsapp_graph_version: str = "v23.0"
    whatsapp_verify_token: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_send_retries: int = 3

    # --- Razorpay (optional)
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""

    # --- limits
    rate_limit_per_minute: int = 240
    auth_rate_limit_per_minute: int = 20
    max_upload_mb: int = 10
    max_inbound_chars: int = 2000
    tool_timeout_seconds: float = 10
    cron_secret: str = ""

    @property
    def is_prod(self) -> bool:
        return self.env == "production"

    @property
    def active_llm(self) -> str:
        if self.llm_provider != "auto":
            return self.llm_provider
        if self.gemini_api_key:
            return "gemini"
        if self.groq_api_key:
            return "groq"
        return "simulated"

    @property
    def admin_emails(self) -> set[str]:
        return {e.strip().lower() for e in self.super_admin_emails.split(",") if e.strip()}

    def validate_for_production(self) -> list[str]:
        problems = []
        if self.is_prod:
            if self.jwt_secret.startswith(("dev-only", "change-me")) or len(self.jwt_secret) < 32:
                problems.append("JWT_SECRET must be set in production")
            if not self.encryption_key:
                problems.append("ENCRYPTION_KEY must be set in production")
            if self.auth_mode == "supabase" and not self.supabase_url:
                problems.append("SUPABASE_URL is required when AUTH_MODE=supabase")
            if not self.whatsapp_app_secret:
                problems.append("WHATSAPP_APP_SECRET must be set so webhook signatures can be verified")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
