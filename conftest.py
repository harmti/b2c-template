"""
Project-wide pytest configuration and guard.
Prevents direct pytest usage, enforces Makefile targets.
"""

import os
import sys


def _get_make_target_for_path(cwd: str) -> str:
    """Determine appropriate make target based on current directory."""
    # Check for specific paths first
    path_targets = [
        ("/tests/system/rest", "make test-system-rest"),
        ("/tests/unit/db", "make test-unit-db"),
        ("/tests/integration/rest", "make test-integration-rest"),
        ("/rest", "make test-unit-rest or make test-integration-rest"),
        ("/portal", "make test-unit-portal"),
    ]

    # Check Windows paths too
    for path, target in path_targets:
        if path in cwd or path.replace("/", "\\") in cwd:
            return target

    # Generic fallbacks
    if "/tests" in cwd or "\\tests" in cwd:
        if "/system/" in cwd or "\\system\\" in cwd:
            return "make test-system-rest"
        if "/integration/" in cwd or "\\integration\\" in cwd:
            return "make test-integration-rest"
        return "make test-unit-*"

    return "make test-unit"


def pytest_configure(config):  # noqa: ARG001
    """Prevent direct pytest usage, enforce Makefile targets."""

    # Allow if run from Makefile
    if os.getenv("MAKEFILE_RUNNING") == "true":
        return

    # Allow CI environments
    if os.getenv("CI") or os.getenv("GITHUB_ACTIONS"):
        return

    cwd = os.getcwd()
    project_root = os.path.dirname(os.path.abspath(__file__))
    advice = _get_make_target_for_path(cwd)

    # Calculate relative path to project root
    try:
        rel_path = os.path.relpath(project_root, cwd)
        cd_command = f"cd {rel_path} && " if rel_path != "." else ""
    except ValueError:
        cd_command = f"cd {project_root} && "

    print(f"\n{'=' * 70}")
    print("❌ ERROR: Don't run pytest directly!")
    print(f"\n✅ CORRECT: {cd_command}{advice}")
    print(f'\n💡 PASS ARGS: {cd_command}make test-unit-rest PYTEST_ARGS="-k test_specific -v"')
    print("\n💡 WHY USE MAKEFILE TARGETS?")
    print("  • Handle environment setup correctly")
    print("  • Set required environment variables")
    print("  • Run architecture linting first")
    print("  • Ensure database is running when needed")
    print(f"\n📚 See all targets: {cd_command}make help")
    print("=" * 70)
    sys.exit(1)
