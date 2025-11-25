"""
Component-specific pytest configuration.
Prevents direct pytest usage, enforces Makefile targets.
"""

import os
import sys
from pathlib import Path


def find_project_root():
    """Find the project root by looking for Makefile."""
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "Makefile").exists():
            return str(parent)
    return None


def pytest_configure(config):  # noqa: ARG001
    """Prevent direct pytest usage from REST directory."""

    # Allow if run from Makefile
    if os.getenv("MAKEFILE_RUNNING") == "true":
        return

    # Allow CI environments
    if os.getenv("CI") or os.getenv("GITHUB_ACTIONS"):
        return

    project_root = find_project_root()
    if not project_root:
        project_root = "/path/to/arqe"  # fallback

    print("\n" + "=" * 70)
    print("❌ ERROR: Don't run pytest directly in rest/ directory!")
    print("")
    print("✅ CORRECT: Go to project root and use:")
    print(f"   cd {project_root} && make test-unit-rest")
    print(f"   cd {project_root} && make test-integration-rest")
    print("")
    print("💡 PASS PYTEST ARGUMENTS:")
    print(f'   cd {project_root} && make test-unit-rest PYTEST_ARGS="-k test_specific -v"')
    print("")
    print("💡 WHY USE MAKEFILE TARGETS?")
    print("  • Set up correct environment variables")
    print("  • Run architecture linting first")
    print("  • Handle database setup for integration tests")
    print("  • Use the correct virtual environment")
    print("")
    print(f"📚 See all available targets: cd {project_root} && make help")
    print("=" * 70)
    sys.exit(1)
