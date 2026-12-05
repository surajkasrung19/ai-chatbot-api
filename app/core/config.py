
import os

from dotenv import load_dotenv

load_dotenv()

SUPPORTED_PROVIDERS = {"rule-based", "groq"}


def validate_settings() -> None:
    """Validate required configuration before serving requests."""

    secret = os.getenv("JWT_SECRET_KEY", "")

    if len(secret) < 32:
        raise RuntimeError(
            "JWT_SECRET_KEY must contain at least 32 characters"
        )

    provider = os.getenv(
        "CHATBOT_PROVIDER", "rule-based"
    ).strip().lower()

    if provider not in SUPPORTED_PROVIDERS:
        raise RuntimeError(
            f"Unsupported CHATBOT_PROVIDER: {provider}"
        )

    if provider == "groq" and not os.getenv("GROQ_API_KEY"):
        raise RuntimeError(
            "GROQ_API_KEY is required when using Groq"
        )

    environment = os.getenv(
        "APP_ENV", "development"
    ).strip().lower()

    if environment not in {"development", "production"}:
        raise RuntimeError(
            "APP_ENV must be development or production"
        )

    if environment == "production":
        database_url = os.getenv("DATABASE_URL", "")

        if not database_url.startswith(
            "postgresql+asyncpg://"
        ):
            raise RuntimeError(
                "Production requires a PostgreSQL DATABASE_URL"
            )