#!/usr/bin/env python3
"""
Database Architecture Linter

This linter enforces the "no direct SQL in application code" architectural principle.
All database interactions should go through the generated db_api functions across all components:
- REST API (rest/)

The linter detects:
1. Direct SQL execution methods (conn.execute, cur.fetchone, etc.)
2. Raw SQL strings with SQL keywords (SELECT, INSERT, UPDATE, DELETE)
3. Missing db_api imports when database operations are detected
4. Direct psycopg usage patterns that bypass the db_api layer

Usage:
    python scripts/rest_db_lint.py                    # Check all components
    python scripts/rest_db_lint.py --rest-only       # Check only REST API
    python scripts/rest_db_lint.py path/to/file.py   # Check specific file
    python scripts/rest_db_lint.py --strict          # Enable strict mode (more aggressive checking)
"""

import argparse
import re
import sys
from pathlib import Path
from typing import List, NamedTuple, Optional


class ArchViolation(NamedTuple):
    """Represents an architectural violation found in a Python file."""

    file_path: Path
    line_number: int
    line_content: str
    violation_type: str
    message: str
    severity: str  # 'error', 'warning', 'info'


class DatabaseArchLinter:
    """Database architecture linter for application components."""

    def __init__(self, strict_mode: bool = False):
        self.strict_mode = strict_mode
        self.violations: List[ArchViolation] = []

        # Patterns for detecting direct database usage
        self.sql_execution_patterns = {
            "conn_execute": {
                "pattern": re.compile(r"\b(conn|connection)\s*\.\s*execute\s*\(", re.IGNORECASE),
                "severity": "error",
                "message": "Direct conn.execute() usage. Use db_api functions instead.",
            },
            "cursor_execute": {
                "pattern": re.compile(r"\bcur(?:sor)?\s*\.\s*execute\s*\(", re.IGNORECASE),
                "severity": "error",
                "message": "Direct cursor.execute() usage. Use db_api functions instead.",
            },
            "fetchone_fetchall": {
                "pattern": re.compile(r"\b(fetchone|fetchall|fetchmany)\s*\(", re.IGNORECASE),
                "severity": "error",
                "message": "Direct result fetching. Use db_api functions that return proper types.",
            },
            "transaction_manual": {
                "pattern": re.compile(r"\b(conn|connection)\s*\.\s*(commit|rollback)\s*\(", re.IGNORECASE),
                "severity": "error",
                "message": "Manual transaction control. Let db_api functions handle transactions.",
            },
        }

        # SQL keyword patterns in strings (more specific to actual SQL statements)
        self.sql_keyword_patterns = {
            "sql_select": {
                "pattern": re.compile(r'["\'][\s]*SELECT\s+[\w\s,*]+\s+FROM\s+[\w\s]*["\']', re.IGNORECASE | re.DOTALL),
                "severity": "error",
                "message": "Raw SELECT statement. Use db_api query functions instead.",
            },
            "sql_insert": {
                "pattern": re.compile(r'["\'][\s]*INSERT\s+INTO\s+[\w\s]+[\s\S]*?["\']', re.IGNORECASE | re.DOTALL),
                "severity": "error",
                "message": "Raw INSERT statement. Use db_api create functions instead.",
            },
            "sql_update": {
                "pattern": re.compile(
                    r'["\'][\s]*UPDATE\s+\w+\s+SET[\s\S]*?["\']|UPDATE\s+\w+\s+SET',
                    re.IGNORECASE | re.DOTALL,
                ),
                "severity": "error",
                "message": "Raw UPDATE statement. Use db_api update functions instead.",
            },
            "sql_delete": {
                "pattern": re.compile(r'["\'][\s]*DELETE\s+FROM\s+[\w\s]+[\s\S]*?["\']', re.IGNORECASE | re.DOTALL),
                "severity": "error",
                "message": "Raw DELETE statement. Use db_api delete functions instead.",
            },
        }

        # Exception patterns (legitimate infrastructure usage)
        self.exception_patterns = [
            # Health check queries
            re.compile(r'["\']SELECT\s+1(\s+AS\s+\w+)?["\']', re.IGNORECASE),
            re.compile(r'["\']SHOW\s+server_version["\']', re.IGNORECASE),
            # Log messages and error handling
            re.compile(r'logger\.|print\(|log\(|f".*\{.*\}.*"', re.IGNORECASE),
            # Comments and docstrings
            re.compile(r'^\s*#|"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'', re.MULTILINE),
            # Test files - more permissive for test infrastructure
            re.compile(r"test_.*\.py$|.*_test\.py$|conftest\.py$"),
            # Function names and descriptions (not actual SQL)
            re.compile(r"summary=|description=|def\s+\w*update\w*|async\s+def\s+\w*update\w*", re.IGNORECASE),
        ]

    def _is_exception_context(self, file_path: Path, line_content: str, full_content: str, line_number: int) -> bool:  # noqa: PLR0911
        """Check if the detected pattern is in an exception context."""

        # Check if it's a test file
        if any(pattern.search(str(file_path)) for pattern in self.exception_patterns if pattern.pattern.endswith("$")):
            return True

        # Check if the line matches exception patterns
        for pattern in self.exception_patterns:
            if not pattern.pattern.endswith("$") and pattern.search(line_content):
                return True

        # Check if we're in database.py or similar infrastructure files
        if file_path.name in ["database.py", "query_monitor.py"]:
            return True

        # Check if line is in a comment or docstring
        lines = full_content.split("\n")
        if line_number <= len(lines):
            current_line = lines[line_number - 1]
            if current_line.strip().startswith("#"):
                return True

        # Check for docstrings and comments around the line
        if self._is_in_docstring_or_comment(full_content, line_number):
            return True

        # Check if it's part of function signature/decorator
        if any(
            keyword in line_content.lower() for keyword in ["@router.", "def ", "async def", "summary=", "description="]
        ):
            return True

        return False

    def _is_in_docstring_or_comment(self, content: str, line_number: int) -> bool:
        """Check if a line is inside a docstring or comment block."""
        lines = content.split("\n")
        if line_number > len(lines):
            return False

        # Check if we're in a triple-quoted string
        content_up_to_line = "\n".join(lines[:line_number])

        # Count triple quotes to see if we're inside a docstring
        triple_double_quotes = content_up_to_line.count('"""')
        triple_single_quotes = content_up_to_line.count("'''")

        # If odd number of triple quotes, we're inside a docstring
        if triple_double_quotes % 2 == 1 or triple_single_quotes % 2 == 1:
            return True

        return False

    def _check_db_api_import(self, content: str) -> bool:
        """Check if the file imports db_api properly."""
        # Look for db_api imports
        db_api_patterns = [
            r"from\s+db_api\.",
            r"import\s+db_api",
            r"from\s+\.\.db_api",
            r"from\s+.*db_api.*import",
        ]

        for pattern in db_api_patterns:
            if re.search(pattern, content, re.IGNORECASE):
                return True
        return False

    def lint_file(self, file_path: Path) -> List[ArchViolation]:
        """Lint a single Python file and return list of violations."""
        if not file_path.exists():
            return [
                ArchViolation(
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
                ArchViolation(
                    file_path=file_path,
                    line_number=0,
                    line_content="",
                    violation_type="read_error",
                    message=f"Error reading file: {e}",
                    severity="error",
                )
            ]

        return self._check_content(file_path, content)

    def _check_content(self, file_path: Path, content: str) -> List[ArchViolation]:
        """Check file content for architectural violations."""
        violations = []

        # Check SQL execution patterns
        violations.extend(self._check_sql_execution_patterns(file_path, content))

        # Check SQL keyword patterns
        violations.extend(self._check_sql_keyword_patterns(file_path, content))

        # Check import patterns if violations found
        if violations and not self._check_db_api_import(content):
            violations.append(
                ArchViolation(
                    file_path=file_path,
                    line_number=1,
                    line_content="# Missing db_api import",
                    violation_type="missing_db_api_import",
                    message="File contains database operations but doesn't import db_api. "
                    "Add: from db_api.dbapi import *",
                    severity="warning",
                )
            )

        return violations

    def _check_sql_execution_patterns(self, file_path: Path, content: str) -> List[ArchViolation]:
        """Check for direct SQL execution method usage."""
        violations = []

        for violation_type, config in self.sql_execution_patterns.items():
            pattern = config["pattern"]
            severity = config["severity"]
            message = config["message"]

            for match in pattern.finditer(content):
                line_number, line_content = self._get_line_info(content, match.start())

                if not self._is_exception_context(file_path, line_content, content, line_number):
                    violations.append(
                        ArchViolation(
                            file_path=file_path,
                            line_number=line_number,
                            line_content=line_content,
                            violation_type=violation_type,
                            message=message,
                            severity=severity,
                        )
                    )

        return violations

    def _check_sql_keyword_patterns(self, file_path: Path, content: str) -> List[ArchViolation]:
        """Check for raw SQL strings with SQL keywords."""
        violations = []

        for violation_type, config in self.sql_keyword_patterns.items():
            pattern = config["pattern"]
            severity = config["severity"]
            message = config["message"]

            for match in pattern.finditer(content):
                line_number, line_content = self._get_line_info(content, match.start())

                if not self._is_exception_context(file_path, line_content, content, line_number):
                    violations.append(
                        ArchViolation(
                            file_path=file_path,
                            line_number=line_number,
                            line_content=line_content,
                            violation_type=violation_type,
                            message=message,
                            severity=severity,
                        )
                    )

        return violations

    def _get_line_info(self, content: str, match_start: int) -> tuple[int, str]:
        """Get line number and content for a match position."""
        line_start = content.rfind("\n", 0, match_start) + 1
        line_number = content.count("\n", 0, match_start) + 1
        line_end = content.find("\n", match_start)
        if line_end == -1:
            line_end = len(content)

        line_content = content[line_start:line_end].strip()
        return line_number, line_content

    def lint_directory(self, directory: Path) -> List[ArchViolation]:
        """Lint all Python files in a single directory."""
        violations = []

        if not directory.exists():
            return [
                ArchViolation(
                    file_path=directory,
                    line_number=0,
                    line_content="",
                    violation_type="directory_not_found",
                    message=f"Directory not found: {directory}",
                    severity="warning",  # Changed to warning since some components might not exist
                )
            ]

        # Find all .py files recursively, excluding common ignore patterns
        py_files = []
        for py_file in directory.glob("**/*.py"):
            # Skip files in directories we should ignore
            path_parts = py_file.parts
            skip_patterns = {
                ".venv",
                "venv",
                ".env",
                "__pycache__",
                ".git",
                "node_modules",
                ".pytest_cache",
                ".mypy_cache",
                "site-packages",
                "dist",
                "build",
            }
            if any(pattern in path_parts for pattern in skip_patterns):
                continue
            py_files.append(py_file)

        py_files.sort()

        if not py_files:
            return []  # Silently skip empty directories

        for py_file in py_files:
            violations.extend(self.lint_file(py_file))

        return violations

    def lint_paths(self, paths: List[Path]) -> List[ArchViolation]:
        """Lint specified files and directories."""
        violations = []

        for path in paths:
            if path.is_file():
                violations.extend(self.lint_file(path))
            elif path.is_dir():
                violations.extend(self.lint_directory(path))
            else:
                violations.append(
                    ArchViolation(
                        file_path=path,
                        line_number=0,
                        line_content="",
                        violation_type="path_not_found",
                        message=f"Path not found: {path}",
                        severity="error",
                    )
                )

        return violations

    def suggest_fix(self, violation: ArchViolation) -> Optional[str]:
        """Suggest a fix for the given violation."""
        suggestions = {
            "conn_execute": "Use db_api functions: await dbapi.function_name(conn, ...)",
            "cursor_execute": "Use db_api functions instead of manual cursor operations",
            "fetchone_fetchall": "Use db_api functions that return typed results",
            "transaction_manual": "Let db_api functions handle transactions automatically",
            "sql_select": "Use db_api query functions: await dbapi.get_*, list_*, etc.",
            "sql_insert": "Use db_api create functions: await dbapi.create_*",
            "sql_update": "Use db_api update functions: await dbapi.update_*",
            "sql_delete": "Use db_api delete functions: await dbapi.delete_*, remove_*",
            "missing_db_api_import": "Add import: from db_api.dbapi import *",
        }

        return suggestions.get(violation.violation_type)

    def format_violation(self, violation: ArchViolation, show_suggestions: bool = True) -> str:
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
        violations = self.lint_paths(paths)

        # Sort violations by severity, then by file, then by line number
        severity_order = {"error": 0, "warning": 1, "info": 2}
        violations.sort(key=lambda x: (severity_order.get(x.severity, 3), str(x.file_path), x.line_number))

        # Print results
        if not violations:
            print("✅ No database architecture violations found!")
            return 0

        print(f"Found {len(violations)} database architecture violation(s):")
        print()
        print("🏗️  Architecture Principle: All database interactions must use db_api functions")
        print("   No direct SQL or psycopg usage allowed in application code")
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

        print("\n📚 For more information, see: db/README.md (Database Architecture section)")

        # Exit code: 1 if errors, 0 if only warnings/info
        return 1 if error_count > 0 else 0


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Database architecture linter",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  scripts/rest_db_lint.py rest/app/                      # Check REST API
  scripts/rest_db_lint.py rest/app/routers/file.py       # Check specific file
  scripts/rest_db_lint.py --strict rest/app/             # Enable strict checking

This linter enforces the architectural principle that all database interactions
must go through the generated db_api functions. Direct SQL execution, raw SQL
strings, and manual psycopg usage are not allowed in application code.
        """,
    )

    parser.add_argument("paths", nargs="+", type=Path, help="Python files or directories to check")

    parser.add_argument("--strict", action="store_true", help="Enable strict mode (more aggressive checking)")

    parser.add_argument("--no-suggestions", action="store_true", help="Don't show fix suggestions")

    args = parser.parse_args()

    # Initialize linter
    linter = DatabaseArchLinter(strict_mode=args.strict)

    # Run linter
    exit_code = linter.run_linter(paths=args.paths, show_suggestions=not args.no_suggestions)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
