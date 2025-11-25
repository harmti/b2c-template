"""
Version information utility for the Arqe REST API.

This module provides access to build-time version information including
git commit SHA, branch, and build timestamp.
"""

import os
from dataclasses import dataclass
from typing import Optional


@dataclass
class VersionInfo:
    """Container for version information."""

    app_version: str
    git_commit_sha: str
    git_branch: str
    build_timestamp: Optional[str]

    @property
    def short_commit_sha(self) -> str:
        """Return the first 8 characters of the commit SHA."""
        if self.git_commit_sha and self.git_commit_sha != "unknown":
            return self.git_commit_sha[:8]
        return self.git_commit_sha

    @property
    def is_production_build(self) -> bool:
        """Check if this is likely a production build."""
        return (
            self.git_commit_sha != "unknown"
            and self.build_timestamp is not None
            and self.git_branch in ("main", "master", "production")
        )

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "app_version": self.app_version,
            "git_commit_sha": self.git_commit_sha,
            "git_commit_sha_short": self.short_commit_sha,
            "git_branch": self.git_branch,
            "build_timestamp": self.build_timestamp,
            "is_production_build": self.is_production_build,
        }


def get_version_info() -> VersionInfo:
    """
    Get version information from environment variables.

    These environment variables are set during Docker build time
    via build arguments in the Dockerfile.
    """
    return VersionInfo(
        app_version="0.1.0",  # Static version from FastAPI app
        git_commit_sha=os.getenv("GIT_COMMIT_SHA", "unknown"),
        git_branch=os.getenv("GIT_BRANCH", "unknown"),
        build_timestamp=os.getenv("BUILD_TIMESTAMP"),
    )


def format_version_string() -> str:
    """
    Format a concise version string for logging.

    Examples:
    - "v0.1.0 (abc12345@main, built 2024-01-15T10:30:00Z)"
    - "v0.1.0 (unknown@unknown)"
    """
    version = get_version_info()

    if version.build_timestamp:
        return (
            f"v{version.app_version} ({version.short_commit_sha}@{version.git_branch}, built {version.build_timestamp})"
        )
    else:
        return f"v{version.app_version} ({version.short_commit_sha}@{version.git_branch})"
