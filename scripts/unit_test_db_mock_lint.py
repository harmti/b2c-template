#!/usr/bin/env python3
"""
Unit Test Database Mocking Linter

This linter enforces the architectural principle that unit tests should not mock database functions.
It helps maintain proper test architecture by preventing common anti-patterns:

1. Prevents mocking of db_api functions in unit tests
2. Encourages proper test architecture (unit vs integration tests)
3. Helps avoid false confidence from heavily mocked tests

Key violations detected:
1. @patch('db_api.dbapi.*') decorators in unit test files
2. Mock('db_api.*') usage in unit tests
3. patch('packages.db_api.*') patterns
4. Direct database connection mocking in unit tests

Usage:
    python scripts/unit_test_db_mock_lint.py                    # Check all unit tests
    python scripts/unit_test_db_mock_lint.py tests/unit/        # Check specific directory
    python scripts/unit_test_db_mock_lint.py --strict          # Enable strict mode
    python scripts/unit_test_db_mock_lint.py --allow-exceptions # Allow legitimate exceptions
"""

import argparse
import re
import sys
from pathlib import Path
from typing import List, NamedTuple, Optional


class MockViolation(NamedTuple):
    """Represents a database mocking violation found in a unit test."""

    file_path: Path
    line_number: int
    line_content: str
    violation_type: str
    message: str
    severity: str  # 'error', 'warning', 'info'


class UnitTestDbMockLinter:
    """Database mocking linter for unit tests."""

    # Constants for magic numbers
    EXCESSIVE_MOCK_WARNING_THRESHOLD = 10
    EXCESSIVE_MOCK_ERROR_THRESHOLD = 20

    def __init__(self, strict_mode: bool = False, allow_exceptions: bool = False):
        self.strict_mode = strict_mode
        self.allow_exceptions = allow_exceptions
        self.violations: List[MockViolation] = []

        # Patterns for detecting database mocking in unit tests
        self.db_mock_patterns = {
            "patch_db_api_decorator": {
                "pattern": re.compile(r'@patch\s*\(\s*["\'](?:db_api\.dbapi\.|packages\.db_api\.)', re.IGNORECASE),
                "severity": "error",
                "message": (
                    "Mocking db_api functions in unit tests provides false confidence. "
                    "Use integration tests with real database instead."
                ),
            },
            "patch_db_api_context": {
                "pattern": re.compile(r'patch\s*\(\s*["\'](?:db_api\.dbapi\.|packages\.db_api\.)', re.IGNORECASE),
                "severity": "error",
                "message": "Mocking db_api functions in unit tests. Move to integration tests for database workflows.",
            },
            "mock_db_api_direct": {
                "pattern": re.compile(r'Mock\s*\(\s*["\'](?:db_api\.dbapi\.|packages\.db_api\.)', re.IGNORECASE),
                "severity": "error",
                "message": "Direct mocking of db_api functions. Use integration tests with real database.",
            },
            "patch_db_connection": {
                "pattern": re.compile(
                    r'@patch\s*\(\s*["\'].*(?:\.connection\b|\.conn\b|\.cursor\b|\.execute\b|\.fetchone\b|\.fetchall\b|psycopg|asyncpg|sqlite)',
                    re.IGNORECASE,
                ),
                "severity": "warning",
                "message": (
                    "Mocking database connections/cursors in unit tests. "
                    "Consider integration tests for database workflows."
                ),
            },
            "asyncpg_mock": {
                "pattern": re.compile(r"patch.*asyncpg|Mock.*asyncpg", re.IGNORECASE),
                "severity": "error",
                "message": "Mocking asyncpg database connections. Use integration tests with real PostgreSQL.",
            },
            "excessive_db_mocks": {
                # This will be checked separately based on line count
                "pattern": None,
                "severity": "error",
                "message": (
                    f"File contains excessive database mocking (>{self.EXCESSIVE_MOCK_WARNING_THRESHOLD} "
                    "@patch decorators). Restructure as integration tests."
                ),
            },
        }

        # Legitimate exception patterns where db mocking might be acceptable
        self.exception_patterns = [
            # Health check endpoints that need to test failure scenarios
            re.compile(r"test.*health.*check|test.*db.*health", re.IGNORECASE),
            # Connection pool or database infrastructure tests
            re.compile(r"test.*connection.*pool|test.*database.*connection", re.IGNORECASE),
            # Error handling tests where we specifically test database failures
            re.compile(r"test.*database.*error|test.*connection.*error|test.*db.*failure", re.IGNORECASE),
            # Configuration tests that verify database settings
            re.compile(r"test.*config.*database|test.*settings.*db", re.IGNORECASE),
        ]

        # Files that are legitimate exceptions (infrastructure/connection tests)
        self.exception_files = [
            "test_database.py",
            "test_connection.py",
            "test_health.py",
            "test_config.py",
            "conftest.py",  # Test configuration files
        ]

    def _is_unit_test_file(self, file_path: Path) -> bool:
        """Check if this is a unit test file."""
        path_str = str(file_path)

        # Must be in tests/unit/ directory
        if "tests/unit/" not in path_str:
            return False

        # Must be a test file
        if not (file_path.name.startswith("test_") or file_path.name.endswith("_test.py")):
            return False

        return True

    def _is_legitimate_exception(self, file_path: Path, line_content: str, test_function_name: str = None) -> bool:
        """Check if the mocking is a legitimate exception."""

        if not self.allow_exceptions:
            return False

        # Check if it's an exception file
        if file_path.name in self.exception_files:
            return True

        # Check test function name patterns
        if test_function_name:
            for pattern in self.exception_patterns:
                if pattern.search(test_function_name):
                    return True

        # Check line content patterns
        for pattern in self.exception_patterns:
            if pattern.search(line_content):
                return True

        return False

    def _get_current_test_function(self, content: str, line_number: int) -> Optional[str]:
        """Get the name of the test function that contains the given line."""
        lines = content.split("\n")

        # Look backwards from the current line to find the test function
        for i in range(line_number - 1, -1, -1):
            if i < len(lines):
                line = lines[i].strip()
                if line.startswith("def test_") or line.startswith("async def test_"):
                    # Extract function name
                    match = re.match(r"(?:async\s+)?def\s+(test_[a-zA-Z0-9_]+)", line)
                    if match:
                        return match.group(1)
                    break
        return None

    def _count_patch_decorators(self, content: str) -> int:
        """Count the number of @patch decorators in the file."""
        return len(re.findall(r"@patch\s*\(", content, re.IGNORECASE))

    def lint_file(self, file_path: Path) -> List[MockViolation]:
        """Lint a single Python file and return list of violations."""

        # Only lint unit test files
        if not self._is_unit_test_file(file_path):
            return []

        if not file_path.exists():
            return [
                MockViolation(
                    file_path=file_path,
                    line_number=0,
                    line_content="",
                    violation_type="file_not_found",
                    message=f"File not found: {file_path}",
                    severity="error",
                )
            ]

        try:
            content = file_path.read_text(encoding="utf-8")
        except Exception as e:
            return [
                MockViolation(
                    file_path=file_path,
                    line_number=0,
                    line_content="",
                    violation_type="read_error",
                    message=f"Error reading file: {e}",
                    severity="error",
                )
            ]

        return self._check_content(file_path, content)

    def _check_content(self, file_path: Path, content: str) -> List[MockViolation]:
        """Check file content for database mocking violations."""
        violations = []

        # Check for excessive mocking first
        patch_count = self._count_patch_decorators(content)
        if patch_count > self.EXCESSIVE_MOCK_WARNING_THRESHOLD:
            violations.append(
                MockViolation(
                    file_path=file_path,
                    line_number=1,
                    line_content=f"# File contains {patch_count} @patch decorators",
                    violation_type="excessive_db_mocks",
                    message=(
                        f"File contains {patch_count} @patch decorators. Consider restructuring as integration tests."
                    ),
                    severity="warning" if patch_count < self.EXCESSIVE_MOCK_ERROR_THRESHOLD else "error",
                )
            )

        # Check individual patterns
        lines = content.split("\n")
        for line_num, line in enumerate(lines, 1):
            line_stripped = line.strip()

            # Skip empty lines and comments
            if not line_stripped or line_stripped.startswith("#"):
                continue

            for violation_type, config in self.db_mock_patterns.items():
                if config["pattern"] is None:  # Skip excessive_db_mocks, handled above
                    continue

                pattern = config["pattern"]
                if pattern.search(line):
                    test_function = self._get_current_test_function(content, line_num)

                    # Check if this is a legitimate exception
                    if self._is_legitimate_exception(file_path, line, test_function):
                        continue

                    violations.append(
                        MockViolation(
                            file_path=file_path,
                            line_number=line_num,
                            line_content=line.strip(),
                            violation_type=violation_type,
                            message=config["message"],
                            severity=config["severity"],
                        )
                    )

        return violations

    def lint_directory(self, directory: Path) -> List[MockViolation]:
        """Lint all Python files in a directory recursively."""
        violations = []

        if not directory.exists():
            return [
                MockViolation(
                    file_path=directory,
                    line_number=0,
                    line_content="",
                    violation_type="directory_not_found",
                    message=f"Directory not found: {directory}",
                    severity="error",
                )
            ]

        # Find all .py files recursively
        py_files = []
        for py_file in directory.rglob("*.py"):
            # Skip __pycache__, .venv, etc.
            path_parts = py_file.parts
            skip_patterns = {".venv", "venv", "__pycache__", ".git", "node_modules", ".pytest_cache", "site-packages"}
            if any(pattern in path_parts for pattern in skip_patterns):
                continue
            py_files.append(py_file)

        py_files.sort()

        for py_file in py_files:
            violations.extend(self.lint_file(py_file))

        return violations

    def suggest_fix(self, violation: MockViolation) -> Optional[str]:
        """Suggest a fix for the given violation."""
        suggestions = {
            "patch_db_api_decorator": (
                "Move this test to tests/integration/ and use a real database connection. "
                "Remove @patch decorators and use fixtures like real_db."
            ),
            "patch_db_api_context": (
                "Replace with integration test. Use real database and mock only external HTTP APIs."
            ),
            "mock_db_api_direct": (
                "Create integration test with real PostgreSQL database. "
                "Use TestContainers or similar for test database."
            ),
            "patch_db_connection": "Consider if this test needs database at all. If yes, move to integration tests.",
            "asyncpg_mock": (
                "Use real PostgreSQL connection in integration tests. Mock only external APIs, not database."
            ),
            "excessive_db_mocks": (
                "Restructure file: keep pure logic tests in unit/, move database workflows to tests/integration/."
            ),
        }

        return suggestions.get(violation.violation_type)

    def format_violation(self, violation: MockViolation, show_suggestions: bool = True) -> str:
        """Format a single violation for display."""
        severity_symbols = {"error": "❌", "warning": "⚠️", "info": "ℹ️"}
        symbol = severity_symbols.get(violation.severity, "•")

        output = (
            f"{symbol} {violation.file_path}:{violation.line_number}: {violation.severity.upper()}: {violation.message}"
        )

        if violation.line_content:
            output += f"\n   │ {violation.line_content}"

        if show_suggestions:
            suggestion = self.suggest_fix(violation)
            if suggestion:
                output += f"\n   💡 Fix: {suggestion}"

        return output

    def run_linter(self, paths: List[Path], show_suggestions: bool = True) -> int:
        """Run the linter and return exit code."""
        violations = []

        for path in paths:
            if path.is_file():
                violations.extend(self.lint_file(path))
            elif path.is_dir():
                violations.extend(self.lint_directory(path))
            else:
                violations.append(
                    MockViolation(
                        file_path=path,
                        line_number=0,
                        line_content="",
                        violation_type="path_not_found",
                        message=f"Path not found: {path}",
                        severity="error",
                    )
                )

        # Sort violations by severity, then by file, then by line number
        severity_order = {"error": 0, "warning": 1, "info": 2}
        violations.sort(key=lambda x: (severity_order.get(x.severity, 3), str(x.file_path), x.line_number))

        # Print results
        if not violations:
            print("✅ No database mocking violations found in unit tests!")
            return 0

        print(f"Found {len(violations)} database mocking violation(s) in unit tests:")
        print()
        print("🧪 Test Architecture Principle: Unit tests should not mock database functions")
        print("   Use integration tests for database workflows, unit tests for pure logic")
        print("   Use integration tests for database workflows, unit tests for pure logic")
        print()

        for violation in violations:
            print(self.format_violation(violation, show_suggestions))
            print()

        # Count by severity
        error_count = sum(1 for v in violations if v.severity == "error")
        warning_count = sum(1 for v in violations if v.severity == "warning")
        info_count = sum(1 for v in violations if v.severity == "info")

        print("Summary:")
        if error_count:
            print(f"  ❌ {error_count} error(s) - Must be fixed")
        if warning_count:
            print(f"  ⚠️  {warning_count} warning(s) - Should be addressed")
        if info_count:
            print(f"  ℹ️  {info_count} info message(s)")

        # Exit code: 1 if errors, 0 if only warnings/info
        return 1 if error_count > 0 else 0


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Unit test database mocking linter",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  scripts/unit_test_db_mock_lint.py                              # Check all unit tests
  scripts/unit_test_db_mock_lint.py tests/unit/                  # Check unit tests directory
  scripts/unit_test_db_mock_lint.py tests/unit/rest/             # Check specific component
  scripts/unit_test_db_mock_lint.py --strict                     # Enable strict checking
  scripts/unit_test_db_mock_lint.py --allow-exceptions           # Allow legitimate exceptions

This linter enforces the architectural principle that unit tests should focus on pure logic
that led to production bugs not being caught by tests with 730+ mock references.
        """,
    )

    parser.add_argument(
        "paths", nargs="*", type=Path, help="Python files or directories to check (default: tests/unit/)"
    )

    parser.add_argument("--strict", action="store_true", help="Enable strict mode (more aggressive checking)")

    parser.add_argument(
        "--allow-exceptions", action="store_true", help="Allow legitimate exceptions (health checks, config tests)"
    )

    parser.add_argument("--no-suggestions", action="store_true", help="Don't show fix suggestions")

    args = parser.parse_args()

    # Default to checking all unit tests if no paths specified
    if not args.paths:
        args.paths = [Path("tests/unit/")]

    # Initialize linter
    linter = UnitTestDbMockLinter(strict_mode=args.strict, allow_exceptions=args.allow_exceptions)

    # Run linter
    exit_code = linter.run_linter(paths=args.paths, show_suggestions=not args.no_suggestions)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
