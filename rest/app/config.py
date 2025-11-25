import logging
import os
from typing import Optional

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Get the directory of the current file (config.py)
# Then go up one level to the 'app' directory, then one more to 'rest'
# Finally, join with '.env' or '.env.test'
# This ensures we are looking for .env files relative to the project root
# when the app runs, assuming config.py is at rest/app/config.py
PROJECT_ROOT_GUESS = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))

# Determine which env file to load
TESTING_ENV = os.getenv("TESTING", "false").lower() == "true"

env_file_to_load = ""
if TESTING_ENV:
    env_file_to_load = os.path.join(PROJECT_ROOT_GUESS, ".env.test")
else:
    env_file_to_load = os.path.join(PROJECT_ROOT_GUESS, ".env")


class Settings(BaseSettings):
    # Variables for constructing DATABASE_URL if not provided directly
    POSTGRES_USER: Optional[str] = None
    POSTGRES_PASSWORD: Optional[str] = None
    POSTGRES_DB: Optional[str] = None
    POSTGRES_HOST: str = "localhost"  # Default for native development
    POSTGRES_PORT: int = 5432  # Default for native development

    # Testing mode flag - derived from TESTING_ENV at module level
    @property
    def TESTING(self) -> bool:
        """Return whether the application is running in testing mode."""
        return TESTING_ENV

    # DATABASE_URL can be provided directly (e.g., by Docker Compose)
    # or will be constructed by the validator.
    # Using PostgresDsn for validation if it's provided or constructed.
    DATABASE_URL: Optional[str] = None

    CLERK_SECRET_KEY: str
    MOCK_CLERK_AUTH: bool = False  # New setting for enabling mock authentication

    # Base URL for the API service (for constructing absolute URLs)
    API_BASE_URL: Optional[str] = None

    # Development specific URL for portal invitation redirects
    DEV_PORTAL_BASE_URL: Optional[str] = None

    # Base URL for the portal, typically set by the environment (e.g., Cloud Build)
    PORTAL_BASE_URL: Optional[str] = None

    # Path on the portal for accepting Clerk invitations
    PORTAL_INVITE_ACCEPT_PATH: str = "/invitations/accept"  # IMPORTANT: Verify this path matches your frontend route

    # Clerk Webhook Signing Secret
    CLERK_WEBHOOK_SIGNING_SECRET: Optional[str] = None

    # Database Pool Settings
    DATABASE_POOL_TIMEOUT: int = 60  # Pool connection timeout in seconds
    DATABASE_POOL_MIN_SIZE: int = 2  # Minimum pool size
    DATABASE_POOL_MAX_SIZE: int = 10  # Maximum pool size

    # Query Performance Monitoring
    LOG_SLOW_QUERIES: bool = Field(default=True)  # Enable slow query logging
    SLOW_QUERY_THRESHOLD_SECONDS: float = Field(default=10.0)  # Log queries taking longer than 10 seconds
    LOG_ALL_QUERY_TIMES: bool = Field(default=False)  # Log timing for all queries (debug mode)
    QUERY_TIMEOUT_SECONDS: Optional[int] = Field(default=300)  # Individual query timeout (5 minutes)

    # CORS Settings
    # Default origins include local development and production domains
    # Format: comma-separated list of allowed origins
    ALLOWED_ORIGINS: str = "http://localhost:8080,http://127.0.0.1:8080,https://portal.arqe.dev,https://portal.arqe.io"

    @property
    def cors_origins(self) -> list[str]:
        """Parse the ALLOWED_ORIGINS string into a list of origins."""
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]

    @model_validator(mode="before")  # 'before' to allow direct DATABASE_URL to be used if present
    @classmethod
    def assemble_db_url(cls, values):
        if values.get("DATABASE_URL"):
            # If DATABASE_URL is provided with +asyncpg, strip it for direct psycopg use
            # Pydantic's PostgresDsn will re-validate it.
            raw_url = values.get("DATABASE_URL")
            if isinstance(raw_url, str) and raw_url.startswith("postgresql+asyncpg://"):
                values["DATABASE_URL"] = raw_url.replace("postgresql+asyncpg://", "postgresql://", 1)
            return values

        user = values.get("POSTGRES_USER")
        password = values.get("POSTGRES_PASSWORD")
        db_name = values.get("POSTGRES_DB")
        host = values.get("POSTGRES_HOST", "localhost")
        port = values.get("POSTGRES_PORT", 5432)

        if user and password and db_name and host and port:
            # Use standard postgresql:// scheme for psycopg
            values["DATABASE_URL"] = f"postgresql://{user}:{password}@{host}:{port}/{db_name}"
        elif os.getenv("DATABASE_URL"):  # Check env one last time if parts were missing
            raw_url = os.getenv("DATABASE_URL")
            if isinstance(raw_url, str) and raw_url.startswith("postgresql+asyncpg://"):
                values["DATABASE_URL"] = raw_url.replace("postgresql+asyncpg://", "postgresql://", 1)
            else:
                values["DATABASE_URL"] = raw_url

        if not values.get("DATABASE_URL"):
            raise ValueError(
                "DATABASE_URL could not be constructed from POSTGRES_* variables and was not provided directly."
            )

        # Safety check for MOCK_CLERK_AUTH
        if values.get("MOCK_CLERK_AUTH"):
            print("WARNING: MOCK_CLERK_AUTH is enabled.")
            # Check for production indicators
            # 1. K_SERVICE environment variable (provided by Cloud Run)
            k_service = os.getenv("K_SERVICE")
            if k_service and ("prod" in k_service.lower() or "staging" in k_service.lower()):
                print(
                    f"ERROR: K_SERVICE environment variable ('{k_service}') suggests a production/staging environment."
                )
                raise ValueError(
                    "MOCK_CLERK_AUTH cannot be enabled in a production/staging environment (K_SERVICE detected)."
                )

            # 2. CLERK_SECRET_KEY format (GCP Secret Manager path)
            clerk_key_value = values.get("CLERK_SECRET_KEY")
            if clerk_key_value and clerk_key_value.startswith("projects/") and "/secrets/" in clerk_key_value:
                print(
                    "ERROR: CLERK_SECRET_KEY format suggests a GCP Secret Manager path, "
                    "indicative of a non-local environment."
                )
                raise ValueError(
                    "MOCK_CLERK_AUTH cannot be enabled when CLERK_SECRET_KEY is a GCP Secret Manager path."
                )

            # 3. Check for specific known production/staging CLERK_SECRET_KEY values if any (use with extreme caution)
            # Example: if clerk_key_value == "known_production_secret_value_placeholder":
            #    raise ValueError("MOCK_CLERK_AUTH cannot be enabled with this specific CLERK_SECRET_KEY.")

            print(
                "Mock authentication safety checks passed (environment does not appear to be "
                "production/staging based on K_SERVICE or CLERK_SECRET_KEY format)."
            )

        return values

    @model_validator(mode="after")  # Use 'after' to ensure other fields are processed
    @classmethod
    def check_webhook_secret_in_prod(cls, values):
        # Access fields via values.get() or directly if using Pydantic v2 model_dump
        # For Pydantic BaseSettings, direct attribute access on `values` (the model instance) is fine.
        # However, the input to model_validator(mode='after') is the model instance itself.

        clerk_webhook_secret = values.CLERK_WEBHOOK_SIGNING_SECRET
        mock_clerk_auth = values.MOCK_CLERK_AUTH

        # Check for production indicators (similar to MOCK_CLERK_AUTH check)
        is_production_like = False
        k_service = os.getenv("K_SERVICE")
        if k_service and ("prod" in k_service.lower() or "staging" in k_service.lower()):
            is_production_like = True

        clerk_key_value = values.CLERK_SECRET_KEY
        if clerk_key_value and clerk_key_value.startswith("projects/") and "/secrets/" in clerk_key_value:
            is_production_like = True

        if is_production_like and not mock_clerk_auth and not clerk_webhook_secret:
            raise ValueError(
                "CLERK_WEBHOOK_SIGNING_SECRET must be set in production-like "
                "environments (K_SERVICE or GCP Secret Key detected) unless MOCK_CLERK_AUTH is true."
            )
        return values

    @model_validator(mode="after")
    @classmethod
    def validate_production_settings(cls, values):
        """Ensure no mock/test features are enabled in production."""
        # Check if we're in a production-like environment
        is_production = False
        environment = os.getenv("ENVIRONMENT", "").lower()
        k_service = os.getenv("K_SERVICE", "")

        if environment == "production":
            is_production = True
        elif k_service and ("prod" in k_service.lower() or "staging" in k_service.lower()):
            is_production = True
        elif (
            values.CLERK_SECRET_KEY
            and values.CLERK_SECRET_KEY.startswith("projects/")
            and "/secrets/" in values.CLERK_SECRET_KEY
        ):
            is_production = True

        if is_production:
            # Check for any test/mock features that shouldn't be enabled in production
            if values.MOCK_CLERK_AUTH:
                raise ValueError("Mock authentication cannot be enabled in production environment")

            # Validate that critical production settings are present
            if not values.CLERK_WEBHOOK_SIGNING_SECRET:
                raise ValueError("CLERK_WEBHOOK_SIGNING_SECRET is required in production environment")

            print("Production environment validation passed")

        return values

    @model_validator(mode="after")
    @classmethod
    def check_placeholder_values(cls, values):
        """Warn if placeholder values are detected in configuration."""
        # Skip validation in test mode
        if values.TESTING:
            return values

        warnings = []

        # Check for placeholder Clerk keys
        if "placeholder" in values.CLERK_SECRET_KEY.lower() or "replace_me" in values.CLERK_SECRET_KEY.lower():
            warnings.append(
                "CLERK_SECRET_KEY appears to be a placeholder value. "
                "Authentication will NOT work until you set real keys from https://dashboard.clerk.com/"
            )

        # Check for default development database password in non-local environments
        k_service = os.getenv("K_SERVICE")
        environment = os.getenv("ENVIRONMENT", "").lower()

        if k_service or environment in ["staging", "production"]:
            # Running in a cloud/deployed environment
            if values.POSTGRES_PASSWORD == "devpassword":
                raise ValueError(
                    "ERROR: Default development database password 'devpassword' detected in deployed environment! "
                    "This is a critical security issue. Use proper credentials from secret management."
                )

            if "placeholder" in values.CLERK_SECRET_KEY.lower():
                raise ValueError(
                    "ERROR: Placeholder CLERK_SECRET_KEY detected in deployed environment! "
                    "Set real Clerk keys from https://dashboard.clerk.com/"
                )

        # Print warnings for local development
        if warnings:
            print("\n" + "=" * 80)
            print("⚠️  CONFIGURATION WARNINGS")
            print("=" * 80)
            for warning in warnings:
                print(f"   • {warning}")
            print("\n   ℹ️  Your app will start, but some features may not work correctly.")
            print("   ℹ️  To fix: Edit your .env file with real values from Clerk dashboard.")
            print("=" * 80 + "\n")

        return values

    # Pydantic settings configuration
    # Environment variables will take precedence over values loaded from an .env file.
    # Docker Compose will set environment variables from the project's root .env file.
    model_config = SettingsConfigDict(
        # Pydantic will attempt to load from this file.
        # Environment variables always take precedence over values from an .env file.
        env_file=env_file_to_load if os.path.exists(env_file_to_load) else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )


# --- Logging Setup ---
def setup_logging(settings_instance: Settings):
    """Configures logging based on the application settings."""

    # Determine levels based on TESTING mode
    root_log_level_to_set = logging.WARNING
    app_modules_level_to_set = logging.ERROR
    # general_log_level_to_set = logging.INFO # This variable was not used,
    # can be removed if not planned for future use.

    log_format_string = "%(levelname)s:%(name)s:%(message)s"  # Default format

    if not settings_instance.TESTING:
        root_log_level_to_set = logging.INFO
        app_modules_level_to_set = logging.INFO
        # Indent application log messages in dev/prod for visual consistency with Uvicorn
        log_format_string = "%(levelname)s:%(name)s:    %(message)s"  # Added 4 spaces for indentation

    # Configure root logger first
    # We use force=True to reapply basicConfig if it was already called (e.g. by a library)
    logging.basicConfig(level=root_log_level_to_set, format=log_format_string, force=True)

    # Set level for the main 'app' logger and all its children
    # This is crucial for tests to suppress INFO/DEBUG from app.* modules
    # Iterating through all existing loggers to catch any that might have been
    # created before this setup is called or by libraries.
    for logger_name in logging.Logger.manager.loggerDict:
        if logger_name.startswith("app"):
            logging.getLogger(logger_name).setLevel(app_modules_level_to_set)
    # Ensure the top-level 'app' logger itself is also set
    logging.getLogger("app").setLevel(app_modules_level_to_set)

    # Adjust levels for other verbose loggers if necessary
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    # logging.getLogger("uvicorn.access").setLevel(logging.WARNING) # Example if uvicorn access logs are noisy
    # logging.getLogger("uvicorn.error").setLevel(logging.WARNING) # Example for uvicorn error logs

    # Log initial status using print to ensure visibility, as logging might be suppressed
    # Get the actual level of the 'app' logger after configuration for confirmation.
    confirmed_app_level = logging.getLogger("app").getEffectiveLevel()
    if settings_instance.TESTING:
        print(
            f"CONFIG_LOG: Logging configured for TESTING. Root level target: "
            f"{logging.getLevelName(root_log_level_to_set)}, App modules target: "
            f"{logging.getLevelName(app_modules_level_to_set)}. Confirmed 'app' logger effective "
            f"level: {logging.getLevelName(confirmed_app_level)}."
        )
    else:
        print(
            f"CONFIG_LOG: Logging configured for Production/Development. Root level target: "
            f"{logging.getLevelName(root_log_level_to_set)}, App modules target: "
            f"{logging.getLevelName(app_modules_level_to_set)}. Confirmed 'app' logger effective "
            f"level: {logging.getLevelName(confirmed_app_level)}."
        )


# This function is called when the module is loaded because 'settings' is instantiated.
# Ensure settings are fully loaded before setting up logging.
try:
    # Check if the determined .env file exists for clarity in logging
    # Pydantic itself will handle non-existent files gracefully if env_file is None.
    final_env_file_path = env_file_to_load if os.path.exists(env_file_to_load) else None

    if not final_env_file_path and not (
        os.getenv("DATABASE_URL") or (os.getenv("POSTGRES_USER") and os.getenv("CLERK_SECRET_KEY"))  # Basic check
    ):
        print(
            f"WARNING: Env file ({env_file_to_load}) not found in {PROJECT_ROOT_GUESS} "
            f"and required environment variables may not be set."
        )

    settings = Settings()
    setup_logging(settings)  # Call logging setup after settings are initialized

except Exception as e:
    attempted_path_str = final_env_file_path if final_env_file_path else f"(path {env_file_to_load} did not exist)"
    print(
        f"ERROR: Failed to load application settings or setup logging. "
        f"Attempted from {attempted_path_str} or environment: {e}"
    )
    raise e

# You can directly import 'settings' from this module elsewhere
# e.g., from .config import settings

# For debugging, uncomment to print loaded settings
# print(f"Loaded settings with CORS origins: {settings.cors_origins}")
