"""
Unit tests for configuration validation (rest/app/config.py).

Tests the placeholder value detection and production environment validation
without requiring actual .env files.
"""

import os
import sys
from unittest.mock import patch

import pytest

# Add the rest directory to the path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../rest")))


def test_placeholder_warning_in_development(capsys):
    """Test that placeholder Clerk keys trigger a warning in development mode."""
    # Patch environment and reimport to get fresh config
    with patch.dict(
        os.environ,
        {
            "POSTGRES_USER": "testuser",
            "POSTGRES_PASSWORD": "testpass",
            "POSTGRES_DB": "testdb",
            "POSTGRES_HOST": "localhost",
            "POSTGRES_PORT": "5432",
            "CLERK_SECRET_KEY": "sk_test_placeholder_replace_me",  # Placeholder value
            "TESTING": "false",  # Not in test mode
        },
        clear=True,
    ):
        # Force reimport to trigger validation
        import importlib

        if "app.config" in sys.modules:
            importlib.reload(sys.modules["app.config"])
        else:
            import app.config  # noqa: F401

        # Capture output
        captured = capsys.readouterr()

        # Verify warning was printed
        assert "CONFIGURATION WARNINGS" in captured.out
        assert "CLERK_SECRET_KEY appears to be a placeholder" in captured.out
        assert "https://dashboard.clerk.com/" in captured.out


def test_no_warning_in_test_mode(capsys):
    """Test that placeholder validation is bypassed in test mode."""
    with patch.dict(
        os.environ,
        {
            "POSTGRES_USER": "testuser",
            "POSTGRES_PASSWORD": "testpass",
            "POSTGRES_DB": "testdb",
            "POSTGRES_HOST": "localhost",
            "POSTGRES_PORT": "5432",
            "CLERK_SECRET_KEY": "sk_test_placeholder_replace_me",  # Placeholder
            "TESTING": "true",  # Test mode - should bypass validation
            "MOCK_CLERK_AUTH": "true",
            "CLERK_WEBHOOK_SIGNING_SECRET": "test_secret",
        },
        clear=True,
    ):
        import importlib

        if "app.config" in sys.modules:
            importlib.reload(sys.modules["app.config"])
        else:
            import app.config  # noqa: F401

        captured = capsys.readouterr()

        # Should NOT show configuration warnings (test mode bypasses)
        assert "CONFIGURATION WARNINGS" not in captured.out


def test_production_rejects_dev_password():
    """Test that production environment rejects default dev password."""
    with patch.dict(
        os.environ,
        {
            "POSTGRES_USER": "produser",
            "POSTGRES_PASSWORD": "devpassword",  # Default dev password - should fail
            "POSTGRES_DB": "proddb",
            "POSTGRES_HOST": "localhost",
            "POSTGRES_PORT": "5432",
            "CLERK_SECRET_KEY": "sk_live_real_production_key",
            "CLERK_WEBHOOK_SIGNING_SECRET": "whsec_production_secret",
            "K_SERVICE": "rest-api-production",  # Indicates Cloud Run production
            "TESTING": "false",
        },
        clear=True,
    ):
        # Force reimport which should fail
        import importlib

        with pytest.raises(Exception) as exc_info:
            if "app.config" in sys.modules:
                importlib.reload(sys.modules["app.config"])
            else:
                import app.config  # noqa: F401

        # Verify the error message mentions the security issue
        error_msg = str(exc_info.value)
        assert "devpassword" in error_msg or "validation error" in error_msg.lower()


def test_production_rejects_placeholder_clerk_key():
    """Test that production environment rejects placeholder Clerk keys."""
    with patch.dict(
        os.environ,
        {
            "POSTGRES_USER": "produser",
            "POSTGRES_PASSWORD": "secure_production_password",
            "POSTGRES_DB": "proddb",
            "POSTGRES_HOST": "localhost",
            "POSTGRES_PORT": "5432",
            "CLERK_SECRET_KEY": "sk_test_placeholder_replace_me",  # Placeholder
            "CLERK_WEBHOOK_SIGNING_SECRET": "whsec_production_secret",
            "K_SERVICE": "rest-api-production",  # Cloud Run production
            "TESTING": "false",
        },
        clear=True,
    ):
        import importlib

        with pytest.raises(Exception) as exc_info:
            if "app.config" in sys.modules:
                importlib.reload(sys.modules["app.config"])
            else:
                import app.config  # noqa: F401

        error_msg = str(exc_info.value)
        assert "placeholder" in error_msg.lower() or "validation error" in error_msg.lower()


def test_valid_production_config_succeeds(capsys):
    """Test that properly configured production environment loads successfully."""
    with patch.dict(
        os.environ,
        {
            "POSTGRES_USER": "produser",
            "POSTGRES_PASSWORD": "secure_production_password_123",
            "POSTGRES_DB": "proddb",
            "POSTGRES_HOST": "localhost",
            "POSTGRES_PORT": "5432",
            "CLERK_SECRET_KEY": "sk_live_actual_production_key_from_clerk",
            "CLERK_WEBHOOK_SIGNING_SECRET": "whsec_real_production_webhook_secret",
            "K_SERVICE": "rest-api-production",
            "TESTING": "false",
        },
        clear=True,
    ):
        import importlib

        # Should succeed without errors
        if "app.config" in sys.modules:
            settings = importlib.reload(sys.modules["app.config"]).settings
        else:
            from app.config import settings

        captured = capsys.readouterr()

        # Verify production validation passed
        assert "Production environment validation passed" in captured.out
        assert settings.DATABASE_URL is not None
        assert "produser" in settings.DATABASE_URL


def test_local_dev_with_real_clerk_keys_no_warning(capsys):
    """Test that real Clerk keys don't trigger warnings in local dev."""
    with patch.dict(
        os.environ,
        {
            "POSTGRES_USER": "devuser",
            "POSTGRES_PASSWORD": "devpassword",  # OK for local dev
            "POSTGRES_DB": "devdb",
            "POSTGRES_HOST": "localhost",
            "POSTGRES_PORT": "5432",
            "CLERK_SECRET_KEY": "sk_test_real_key_from_clerk_dashboard",  # Real key
            "TESTING": "false",
        },
        clear=True,
    ):
        import importlib

        if "app.config" in sys.modules:
            importlib.reload(sys.modules["app.config"])
        else:
            import app.config  # noqa: F401

        captured = capsys.readouterr()

        # Should NOT show warnings (real key, not placeholder)
        assert "CONFIGURATION WARNINGS" not in captured.out
