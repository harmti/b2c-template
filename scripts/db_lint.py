#!/usr/bin/env python3
"""
Database Linter for sql2pyapi Compatibility and Security

This linter checks database schema and function files for:
1. sql2pyapi compatibility issues
2. Security vulnerabilities and best practices
3. RBAC (Role-Based Access Control) compliance

The linter checks db/schema and db/func directories for:
- ALTER TABLE statements (not supported by sql2pyapi)
- Security anti-patterns like p_acting_user_id UUID DEFAULT NULL
- Missing RBAC checks in database functions
- CREATE TABLE IF NOT EXISTS patterns that cause parsing issues

Usage:
    python scripts/db_lint.py                    # Check db/schema and db/func directories
    python scripts/db_lint.py path/to/file.sql  # Check specific file
    python scripts/db_lint.py --schema-only      # Check only db/schema files
    python scripts/db_lint.py --no-warnings     # Hide warnings, show only errors
    python scripts/db_lint.py --security-only   # Show only security-related issues
"""

import argparse
import re
import sys
from pathlib import Path
from typing import List, NamedTuple, Optional, Tuple


class LintIssue(NamedTuple):
    """Represents a linting issue found in a SQL file."""

    file_path: Path
    line_number: int
    line_content: str
    issue_type: str
    message: str
    severity: str  # 'error', 'warning', 'info'


class DatabaseLinter:
    """Database schema and function linter for sql2pyapi compatibility and security."""

    def __init__(self, schema_dir: Path = None, func_dir: Path = None):
        self.schema_dir = schema_dir or Path("db/schema")
        self.func_dir = func_dir or Path("db/func")
        self.issues: List[LintIssue] = []

        self.rbac_marker_pattern = re.compile(r"--\s*RBAC:\s*(?P<marker>[A-Za-z0-9_-]+)", re.IGNORECASE)
        self.recognized_rbac_markers = {
            "requires_actor",
            "self_scope",
            "system_company",
            "system_global",
            "exempt_read",
            "needs_review",
        }

        # Patterns that cause sql2pyapi issues and security problems
        self.patterns = {
            # sql2pyapi compatibility issues
            "alter_table_add_column": {
                "pattern": re.compile(r"^\s*ALTER\s+TABLE\s+\w+\s+ADD\s+COLUMN?\s+", re.IGNORECASE | re.MULTILINE),
                "severity": "error",
                "message": "ALTER TABLE ADD COLUMN not supported by sql2pyapi. Add columns directly to CREATE TABLE.",
                "category": "compatibility",
            },
            "alter_table_modify": {
                "pattern": re.compile(
                    r"^\s*ALTER\s+TABLE\s+\w+\s+(ALTER|MODIFY)\s+COLUMN?\s+", re.IGNORECASE | re.MULTILINE
                ),
                "severity": "error",
                "message": "ALTER TABLE ALTER/MODIFY COLUMN not supported by sql2pyapi. Modify in CREATE TABLE.",
                "category": "compatibility",
            },
            "alter_table_drop_column": {
                "pattern": re.compile(r"^\s*ALTER\s+TABLE\s+\w+\s+DROP\s+COLUMN?\s+", re.IGNORECASE | re.MULTILINE),
                "severity": "error",
                "message": "ALTER TABLE DROP COLUMN not supported by sql2pyapi. Remove from CREATE TABLE.",
                "category": "compatibility",
            },
            "alter_table_rename_column": {
                "pattern": re.compile(r"^\s*ALTER\s+TABLE\s+\w+\s+RENAME\s+COLUMN?\s+", re.IGNORECASE | re.MULTILINE),
                "severity": "error",
                "message": "ALTER TABLE RENAME COLUMN not supported by sql2pyapi. Rename in CREATE TABLE.",
                "category": "compatibility",
            },
            "alter_table_constraint": {
                "pattern": re.compile(r"^\s*ALTER\s+TABLE\s+\w+\s+ADD\s+CONSTRAINT\s+", re.IGNORECASE | re.MULTILINE),
                "severity": "info",
                "message": "ALTER TABLE ADD CONSTRAINT may cause issues. Consider inline constraints.",
                "category": "compatibility",
            },
            "create_table_if_not_exists": {
                "pattern": re.compile(r"^\s*CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+", re.IGNORECASE | re.MULTILINE),
                "severity": "info",
                "message": "CREATE TABLE IF NOT EXISTS may cause parsing issues. Use plain CREATE TABLE.",
                "category": "compatibility",
            },
            # Security issues
            "acting_user_id_default_null": {
                "pattern": re.compile(r"p_acting_user_id\s+UUID\s+DEFAULT\s+NULL", re.IGNORECASE | re.MULTILINE),
                "severity": "error",
                "message": (
                    "p_acting_user_id UUID DEFAULT NULL is a security risk. "
                    "Remove DEFAULT NULL to require valid user ID."
                ),
                "category": "security",
            },
            "missing_rbac_check": {
                "pattern": re.compile(
                    r"CREATE\s+(?:OR\s+REPLACE\s+)?FUNCTION.*?p_acting_user_id\s+UUID(?!\s+DEFAULT\s+NULL).*?AS\s+\$\$.*?BEGIN(?:(?!company_members|FROM\s+\w*users\s+WHERE.*user_id|RAISE\s+EXCEPTION.*XE40[13]|system.*user).)*?END\s*;",
                    re.IGNORECASE | re.MULTILINE | re.DOTALL,
                ),
                "severity": "info",
                "message": "Function with p_acting_user_id may be missing RBAC checks. Verify authorization logic.",
                "category": "security",
            },
            "potential_sql_injection": {
                "pattern": re.compile(r"EXECUTE\s+['\"].*?\$\$", re.IGNORECASE | re.MULTILINE),
                "severity": "warning",
                "message": (
                    "Dynamic SQL execution detected. Verify parameters are properly sanitized to prevent SQL injection."
                ),
                "category": "security",
            },
            "hardcoded_credentials": {
                "pattern": re.compile(
                    r"(password|secret|key|token)\s*[:=]\s*['\"][^'\"]{8,}['\"]", re.IGNORECASE | re.MULTILINE
                ),
                "severity": "error",
                "message": (
                    "Potential hardcoded credentials detected. Use environment variables or secure configuration."
                ),
                "category": "security",
            },
            # Architecture compliance
            "create_type_in_func": {
                "pattern": re.compile(r"^\s*CREATE\s+TYPE\s+\w+\s+AS\s*\(", re.IGNORECASE | re.MULTILINE),
                "severity": "error",
                "message": (
                    "CREATE TYPE should be in db/schema/, not db/func/. "
                    "Types are schema objects and should be defined with tables."
                ),
                "category": "architecture",
            },
        }

    def lint_file(self, file_path: Path) -> List[LintIssue]:
        """Lint a single SQL file and return list of issues."""
        if not file_path.exists():
            return [
                LintIssue(
                    file_path=file_path,
                    line_number=0,
                    line_content="",
                    issue_type="file_not_found",
                    message=f"File not found: {file_path}",
                    severity="error",
                )
            ]

        try:
            content = file_path.read_text(encoding="utf-8")
        except Exception as e:
            return [
                LintIssue(
                    file_path=file_path,
                    line_number=0,
                    line_content="",
                    issue_type="read_error",
                    message=f"Error reading file: {e}",
                    severity="error",
                )
            ]

        return self._check_content(file_path, content)

    def _check_content(self, file_path: Path, content: str) -> List[LintIssue]:
        """Check file content for issues."""
        issues = []

        for issue_type, config in self.patterns.items():
            pattern = config["pattern"]
            severity = config["severity"]
            message = config["message"]

            for match in pattern.finditer(content):
                # Find the line number
                line_start = content.rfind("\n", 0, match.start()) + 1
                line_number = content.count("\n", 0, match.start()) + 1
                line_end = content.find("\n", match.start())
                if line_end == -1:
                    line_end = len(content)

                line_content = content[line_start:line_end].strip()

                issues.append(
                    LintIssue(
                        file_path=file_path,
                        line_number=line_number,
                        line_content=line_content,
                        issue_type=issue_type,
                        message=message,
                        severity=severity,
                    )
                )

        issues.extend(self._analyze_functions(file_path, content))

        return issues

    def _analyze_functions(self, file_path: Path, content: str) -> List[LintIssue]:
        """Parse SQL functions for RBAC marker validation."""
        issues: List[LintIssue] = []
        for func in self._find_functions(content):
            marker_entry = self._extract_rbac_marker(content, func["start"])
            marker = marker_entry.marker if marker_entry else None
            marker_line = marker_entry.line_number if marker_entry else func["line_number"]

            if marker and marker not in self.recognized_rbac_markers:
                issues.append(
                    LintIssue(
                        file_path=file_path,
                        line_number=marker_line,
                        line_content="",
                        issue_type="rbac_unknown_marker",
                        message=f"Unknown RBAC marker '{marker}' for function {func['name']}.",
                        severity="error",
                    )
                )
                continue

            if not marker:
                severity = "warning" if "SECURITY DEFINER" in func["header"].upper() else "info"
                issues.append(
                    LintIssue(
                        file_path=file_path,
                        line_number=func["line_number"],
                        line_content="",
                        issue_type="rbac_missing_marker",
                        message=(
                            f"Function {func['name']} is missing an RBAC marker comment."
                            " Add e.g. '-- RBAC: requires_actor'."
                        ),
                        severity=severity,
                    )
                )
                continue

            args_lower = func["args"].lower()
            body_lower = func["body"].lower()

            if marker == "requires_actor":
                if "p_acting_user_id" not in args_lower and "p_actor_user_id" not in args_lower:
                    issues.append(
                        LintIssue(
                            file_path=file_path,
                            line_number=marker_line,
                            line_content="",
                            issue_type="rbac_missing_acting_user",
                            message=(
                                f"Function {func['name']} marked as requires_actor but no acting user parameter found."
                            ),
                            severity="error",
                        )
                    )
                if re.search(r"p_(?:acting|actor)_user_id\s+uuid\s+default\s+null", func["args"], re.IGNORECASE):
                    issues.append(
                        LintIssue(
                            file_path=file_path,
                            line_number=func["line_number"],
                            line_content="",
                            issue_type="rbac_acting_user_default_null",
                            message=f"Function {func['name']} allows NULL acting user ID. Avoid DEFAULT NULL for RBAC.",
                            severity="error",
                        )
                    )
                if not re.search(r"company_members", body_lower) and not re.search(r"xe40[13]", body_lower):
                    issues.append(
                        LintIssue(
                            file_path=file_path,
                            line_number=func["line_number"],
                            line_content="",
                            issue_type="rbac_missing_checks",
                            message=(
                                f"Function {func['name']} marked as requires_actor but no obvious RBAC checks detected."
                            ),
                            severity="warning",
                        )
                    )

            elif marker == "self_scope":
                if not re.search(r"p_(?:acting|requesting|user)_id", args_lower):
                    issues.append(
                        LintIssue(
                            file_path=file_path,
                            line_number=marker_line,
                            line_content="",
                            issue_type="rbac_self_scope_missing_user",
                            message=(
                                f"Function {func['name']} marked as self_scope but no user identifier parameter found."
                            ),
                            severity="warning",
                        )
                    )

            elif marker == "system_company":
                if "p_company_id" not in args_lower and "company_id" not in args_lower:
                    issues.append(
                        LintIssue(
                            file_path=file_path,
                            line_number=marker_line,
                            line_content="",
                            issue_type="rbac_system_missing_context",
                            message=(
                                f"Function {func['name']} marked as system function."
                                " Provide appropriate context parameter."
                            ),
                            severity="warning",
                        )
                    )

            elif marker == "needs_review":
                issues.append(
                    LintIssue(
                        file_path=file_path,
                        line_number=marker_line,
                        line_content="",
                        issue_type="rbac_needs_review",
                        message=(
                            f"Function {func['name']} explicitly marked as needs_review."
                            " Update the function or reclassify it."
                        ),
                        severity="warning",
                    )
                )

        return issues

    def _find_functions(self, content: str) -> List[dict]:
        """Locate SQL functions in content."""
        functions: List[dict] = []
        pattern = re.compile(r"CREATE\s+OR\s+REPLACE\s+FUNCTION\s+([A-Za-z0-9_.]+)", re.IGNORECASE)
        for match in pattern.finditer(content):
            start = match.start()
            header_end = content.find("$$", match.end())
            if header_end == -1:
                continue
            body_start = header_end + 2
            body_end = content.find("$$", body_start)
            if body_end == -1:
                continue
            trailer_end = content.find(";", body_end)
            if trailer_end == -1:
                trailer_end = body_end

            header = content[start:body_start]
            args = self._extract_args(header)

            functions.append(
                {
                    "name": match.group(1),
                    "start": start,
                    "line_number": content.count("\n", 0, start) + 1,
                    "header": header,
                    "args": args,
                    "body": content[body_start:body_end],
                }
            )
        return functions

    def _extract_args(self, header: str) -> str:
        """Extract the argument list from a function header."""
        parts = header.split("RETURNS", 1)
        if not parts:
            return ""
        before_returns = parts[0]
        paren_start = before_returns.find("(")
        paren_end = before_returns.rfind(")")
        if paren_start == -1 or paren_end == -1 or paren_end <= paren_start:
            return ""
        return before_returns[paren_start + 1 : paren_end]

    class MarkerEntry(NamedTuple):
        marker: str
        line_number: int

    def _extract_rbac_marker(self, content: str, func_start: int) -> Optional["DatabaseLinter.MarkerEntry"]:
        """Find the RBAC marker comment immediately preceding a function definition."""
        prefix = content[:func_start]
        lines = prefix.splitlines()
        if not lines:
            return None

        comment_entries: List[Tuple[int, str]] = []
        line_index = len(lines) - 1

        # Walk backwards collecting contiguous comment lines directly above the function.
        while line_index >= 0:
            line = lines[line_index]
            stripped = line.strip()
            if stripped == "":
                if comment_entries:
                    break
                line_index -= 1
                continue
            if stripped.startswith("--"):
                comment_entries.insert(0, (line_index, line))
                line_index -= 1
                continue
            break

        if not comment_entries:
            return None

        for idx, line in reversed(comment_entries):
            match = self.rbac_marker_pattern.search(line)
            if match:
                return DatabaseLinter.MarkerEntry(marker=match.group("marker").lower(), line_number=idx + 1)

        return None

    def lint_directory(self, directory: Path = None, check_func_types: bool = True) -> List[LintIssue]:
        """Lint all SQL files in a directory.

        Args:
            directory: Directory to lint (defaults to schema_dir)
            check_func_types: If True and directory is func_dir, check for CREATE TYPE statements
        """
        directory = directory or self.schema_dir
        issues = []

        if not directory.exists():
            return [
                LintIssue(
                    file_path=directory,
                    line_number=0,
                    line_content="",
                    issue_type="directory_not_found",
                    message=f"Directory not found: {directory}",
                    severity="error",
                )
            ]

        # Find all .sql files
        sql_files = sorted(directory.glob("*.sql"))

        if not sql_files:
            return [
                LintIssue(
                    file_path=directory,
                    line_number=0,
                    line_content="",
                    issue_type="no_sql_files",
                    message=f"No SQL files found in: {directory}",
                    severity="warning",
                )
            ]

        for sql_file in sql_files:
            file_issues = self.lint_file(sql_file)

            # Filter out CREATE TYPE check for schema files (only enforce in func/)
            if directory == self.schema_dir:
                file_issues = [issue for issue in file_issues if issue.issue_type != "create_type_in_func"]

            issues.extend(file_issues)

        return issues

    def lint_all_directories(self, schema_only: bool = False) -> List[LintIssue]:
        """Lint all SQL files in schema and func directories."""
        issues = []

        # Always lint schema directory
        issues.extend(self.lint_directory(self.schema_dir))

        # Lint func directory unless schema_only is True
        if not schema_only:
            issues.extend(self.lint_directory(self.func_dir))

        return issues

    def suggest_fix(self, issue: LintIssue) -> Optional[str]:
        """Suggest a fix for the given issue."""
        suggestions = {
            "alter_table_add_column": "Move column definition to CREATE TABLE statement. Remove ALTER TABLE.",
            "alter_table_modify": "Modify column definition in CREATE TABLE statement. Remove ALTER TABLE.",
            "alter_table_drop_column": "Remove column from CREATE TABLE statement. Remove ALTER TABLE.",
            "alter_table_rename_column": "Rename column in CREATE TABLE statement. Remove ALTER TABLE.",
            "alter_table_constraint": "Consider adding constraints inline: CONSTRAINT name definition",
            "create_table_if_not_exists": "Use 'CREATE TABLE' instead of 'CREATE TABLE IF NOT EXISTS'.",
            "acting_user_id_default_null": "Remove 'DEFAULT NULL' to require valid user ID: 'p_acting_user_id UUID'",
            "missing_rbac_check": (
                "Add RBAC check: SELECT role FROM company_members WHERE user_id = p_acting_user_id AND company_id = ?"
            ),
            "potential_sql_injection": "Use parameterized queries or EXECUTE with USING clause for dynamic SQL",
            "hardcoded_credentials": "Replace hardcoded credentials with environment variables or secure configuration",
            "create_type_in_func": (
                "Move CREATE TYPE statement to db/schema/ (same numbered file). Types are schema objects."
            ),
        }

        for prefix, suggestion in suggestions.items():
            if issue.issue_type.startswith(prefix):
                return suggestion

        return None

    def format_issue(self, issue: LintIssue, show_suggestions: bool = True) -> str:
        """Format a single issue for display."""
        severity_symbols = {"error": "❌", "warning": "⚠️", "info": "ℹ️"}

        symbol = severity_symbols.get(issue.severity, "•")

        output = f"{symbol} {issue.file_path}:{issue.line_number}: {issue.severity.upper()}: {issue.message}"

        if issue.line_content:
            output += f"\n   │ {issue.line_content}"

        if show_suggestions:
            suggestion = self.suggest_fix(issue)
            if suggestion:
                output += f"\n   💡 Suggestion: {suggestion}"

        return output

    def _collect_issues(self, paths: List[Path], schema_only: bool) -> List[LintIssue]:
        """Collect issues from specified paths or all directories."""
        if not paths:
            return self.lint_all_directories(schema_only=schema_only)

        issues = []
        for path in paths:
            if path.is_file():
                issues.extend(self.lint_file(path))
            elif path.is_dir():
                issues.extend(self.lint_directory(path))
            else:
                issues.append(
                    LintIssue(
                        file_path=path,
                        line_number=0,
                        line_content="",
                        issue_type="path_not_found",
                        message=f"Path not found: {path}",
                        severity="error",
                    )
                )
        return issues

    def _filter_issues(
        self, issues: List[LintIssue], no_warnings: bool, no_info: bool, security_only: bool
    ) -> List[LintIssue]:
        """Filter issues based on severity and category options."""
        # Filter by severity
        if no_warnings:
            issues = [issue for issue in issues if issue.severity == "error"]
        elif no_info:
            issues = [issue for issue in issues if issue.severity in ["error", "warning"]]

        # Filter by security category
        if security_only:
            security_patterns = [
                "acting_user_id_default_null",
                "missing_rbac_check",
                "potential_sql_injection",
                "hardcoded_credentials",
            ]
            issues = [
                issue for issue in issues if any(issue.issue_type.startswith(pattern) for pattern in security_patterns)
            ]

        return issues

    def run_linter(
        self,
        paths: List[Path] = None,
        show_suggestions: bool = True,
        schema_only: bool = False,
        no_warnings: bool = False,
        no_info: bool = False,
        security_only: bool = False,
    ) -> int:
        """Run the linter and return exit code."""
        # Collect issues
        issues = self._collect_issues(paths, schema_only)

        # Filter issues
        issues = self._filter_issues(issues, no_warnings, no_info, security_only)

        # Sort issues by severity, then by file, then by line number
        severity_order = {"error": 0, "warning": 1, "info": 2}
        issues.sort(key=lambda x: (severity_order.get(x.severity, 3), str(x.file_path), x.line_number))

        # Print results
        if not issues:
            print("✅ No database schema issues found!")
            return 0

        print(f"Found {len(issues)} database schema issue(s):")
        print()

        for issue in issues:
            print(self.format_issue(issue, show_suggestions))
            print()

        # Count by severity
        error_count = sum(1 for issue in issues if issue.severity == "error")
        warning_count = sum(1 for issue in issues if issue.severity == "warning")
        info_count = sum(1 for issue in issues if issue.severity == "info")

        print("Summary:")
        if error_count:
            print(f"  ❌ {error_count} error(s)")
        if warning_count:
            print(f"  ⚠️  {warning_count} warning(s)")
        if info_count:
            print(f"  ℹ️  {info_count} info message(s)")

        # Exit code: 1 if errors, 0 if only warnings/info
        return 1 if error_count > 0 else 0


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Database schema and function linter for sql2pyapi compatibility and security",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  scripts/db_lint.py                          # Check db/schema/ and db/func/ directories
  scripts/db_lint.py db/schema/200_users.sql  # Check specific file
  scripts/db_lint.py --schema-only            # Check only db/schema/ directory
  scripts/db_lint.py --no-warnings            # Show only errors, hide warnings
  scripts/db_lint.py --security-only          # Show only security-related issues
  scripts/db_lint.py --no-suggestions         # Don't show fix suggestions
        """,
    )

    parser.add_argument(
        "paths", nargs="*", type=Path, help="SQL files or directories to check (default: db/schema/ and db/func/)"
    )

    parser.add_argument("--no-suggestions", action="store_true", help="Don't show fix suggestions")

    parser.add_argument("--schema-only", action="store_true", help="Check only db/schema/ directory")

    parser.add_argument("--no-warnings", action="store_true", help="Show only errors, hide warnings")

    parser.add_argument("--no-info", action="store_true", help="Show only errors and warnings, hide info messages")

    parser.add_argument("--security-only", action="store_true", help="Show only security-related issues")

    parser.add_argument(
        "--schema-dir", type=Path, default=Path("db/schema"), help="Schema directory (default: db/schema)"
    )

    parser.add_argument("--func-dir", type=Path, default=Path("db/func"), help="Function directory (default: db/func)")

    args = parser.parse_args()

    # Initialize linter
    linter = DatabaseLinter(schema_dir=args.schema_dir, func_dir=args.func_dir)

    # Run linter
    exit_code = linter.run_linter(
        paths=args.paths if args.paths else None,
        show_suggestions=not args.no_suggestions,
        schema_only=args.schema_only,
        no_warnings=args.no_warnings,
        no_info=args.no_info,
        security_only=args.security_only,
    )

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
