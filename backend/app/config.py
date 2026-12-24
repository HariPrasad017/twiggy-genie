import os
from pathlib import Path
from functools import lru_cache
from pydantic import BaseModel, Field


ROOT_DIR = Path(__file__).resolve().parent.parent.parent


def _load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


_load_dotenv(ROOT_DIR / ".env")
_load_dotenv(ROOT_DIR / "backend" / ".env")


class Settings(BaseModel):
    APP_NAME: str = os.getenv("APP_NAME", "Twiggy Genie")
    ENV: str = os.getenv("ENV", "development")
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"

    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(ROOT_DIR / 'twiggy_genie.db').as_posix()}",
    )

    JWT_SECRET: str = os.getenv("JWT_SECRET", "twiggy-genie-dev-secret-change-in-production")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))

    LLM_PROVIDER: str = Field(default_factory=lambda: os.getenv("LLM_PROVIDER", "auto"))
    GEMINI_API_KEY: str = Field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    GEMINI_MODEL: str = Field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))
    GROQ_API_KEY: str = Field(default_factory=lambda: os.getenv("GROQ_API_KEY", ""))
    GROQ_MODEL: str = Field(default_factory=lambda: os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"))
    GROQ_MAX_COMPLETION_TOKENS: int = Field(default_factory=lambda: int(os.getenv("GROQ_MAX_COMPLETION_TOKENS", "450")))
    GROQ_MAX_RETRIES: int = Field(default_factory=lambda: int(os.getenv("GROQ_MAX_RETRIES", "2")))
    GROQ_MAX_RETRY_WAIT_SECONDS: float = Field(default_factory=lambda: float(os.getenv("GROQ_MAX_RETRY_WAIT_SECONDS", "10.0")))

    DELIVERY_SPEED_KMH: float = float(os.getenv("DELIVERY_SPEED_KMH", "24.0"))
    BASE_HANDOFF_MINUTES: int = int(os.getenv("BASE_HANDOFF_MINUTES", "5"))
    DELIVERY_FEE_RUPEES: float = float(os.getenv("DELIVERY_FEE_RUPEES", "30.0"))
    FREE_DELIVERY_THRESHOLD: float = float(os.getenv("FREE_DELIVERY_THRESHOLD", "499.0"))
    TAX_RATE: float = float(os.getenv("TAX_RATE", "0.05"))
    CONFIRMATION_TTL_SECONDS: int = int(os.getenv("CONFIRMATION_TTL_SECONDS", "300"))
    OVER_2000_THRESHOLD: float = float(os.getenv("OVER_2000_THRESHOLD", "2000.0"))
    ORDER_STATUS_DELAY_SECONDS: float = float(os.getenv("ORDER_STATUS_DELAY_SECONDS", "8.0"))

    # CORS
    CORS_ORIGINS: str = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
    )

    # Password Reset & SMTP Email Delivery
    FRONTEND_BASE_URL: str = os.getenv("FRONTEND_BASE_URL", "http://localhost:5173").rstrip("/")
    PASSWORD_RESET_EXPIRE_MINUTES: int = int(os.getenv("PASSWORD_RESET_EXPIRE_MINUTES", "20"))
    PASSWORD_RESET_RATE_LIMIT_MAX: int = int(os.getenv("PASSWORD_RESET_RATE_LIMIT_MAX", "5"))
    PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS: int = int(os.getenv("PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS", "900"))
    SMTP_HOST: str = os.getenv("SMTP_HOST", "")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USERNAME: str = os.getenv("SMTP_USERNAME", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM_EMAIL: str = os.getenv("SMTP_FROM_EMAIL", "")
    SMTP_USE_TLS: bool = os.getenv("SMTP_USE_TLS", "true").lower() == "true"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
