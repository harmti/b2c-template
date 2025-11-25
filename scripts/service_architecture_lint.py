#!/usr/bin/env python3
"""
Service Architecture Linter for Cross-Service Import Validation

This linter checks Python files for cross-service import violations to maintain
proper architectural boundaries between services.

The linter enforces these rules:
1. portal/ cannot import from rest/ (pure frontend)
2. Shared libraries (db_api, packages) can be imported by any service

Usage:
    python scripts/service_architecture_lint.py                    # Check all services
    python scripts/service_architecture_lint.py rest/             # Check specific service
    python scripts/service_architecture_lint.py path/to/file.py   # Check specific file
    python scripts/service_architecture_lint.py --no-warnings     # Hide warnings, show only errors
"""

import argparse
import re
import sys
from pathlib import Path
from typing import List, NamedTuple


class LintIssue(NamedTuple):
    """Represents a linting issue found in a Python file."""

    file_path: Path
    line_number: int
    line_content: str
    issue_type: str
    message: str
    severity: str  # 'error', 'warning', 'info'


class ServiceArchitectureLinter:
    """Service architecture linter for cross-service import validation."""

    def __init__(self):
        self.issues: List[LintIssue] = []

        # Define service boundaries
        self.services = {
            "rest": Path("rest"),
            "portal": Path("portal"),
            "db": Path("db"),
        }

        # Define shared libraries that any service can import
        self.shared_libraries = {
            "db_api",
            "packages",
        }

        # Define forbidden import patterns
        # Format: {importing_service: {forbidden_service: severity}}
        self.forbidden_imports = {
            "rest": {
                "portal": "error",
            },
            "portal": {
                "rest": "error",
                "db_api": "warning",  # Portal should use REST API, not direct DB
            },
        }

    def _get_service_from_path(self, file_path: Path) -> str | None:
        """Determine which service a file belongs to based on its path."""
        path_parts = file_path.parts

        for service_name, service_path in self.services.items():
            if len(path_parts) > 0 and path_parts[0] == service_path.name:
                return service_name

        return None

    def _extract_imports(self, content: str) -> List[tuple[int, str, str]]:
        """Extract import statements from Python code.

        Returns: List of (line_number, import_statement, imported_module)
        """
        imports = []
        lines = content.split("\n")

        # Patterns for different import styles
        import_patterns = [
            # from module import something
            re.compile(r"^\s*from\s+([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)*)\s+import\s+"),
            # import module
            re.compile(r"^\s*import\s+([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)*)"),
        ]

        for line_num, line in enumerate(lines, 1):
            # Skip comments and empty lines
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            for pattern in import_patterns:
                match = pattern.match(line)
                if match:
                    imported_module = match.group(1)
                    imports.append((line_num, line.strip(), imported_module))
                    break

        return imports

    def _is_forbidden_import(self, importing_service: str, imported_module: str) -> tuple[bool, str]:
        """Check if an import violates service boundaries.

        Returns: (is_forbidden, severity)
        """
        # Allow imports from shared libraries
        if any(imported_module.startswith(lib) for lib in self.shared_libraries):
            return False, "info"

        # Check if importing from a forbidden service
        if importing_service in self.forbidden_imports:
            forbidden_services = self.forbidden_imports[importing_service]

            for forbidden_service, severity in forbidden_services.items():
                if imported_module.startswith(forbidden_service):
                    return True, severity

        return False, "info"

    def lint_file(self, file_path: Path) -> List[LintIssue]:
        """Lint a single Python file and return list of issues."""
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

        # Only lint Python files
        if file_path.suffix != ".py":
            return []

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

        return self._check_imports(file_path, content)

    def _check_imports(self, file_path: Path, content: str) -> List[LintIssue]:
        """Check file content for forbidden imports."""
        issues = []

        # Determine which service this file belongs to
        importing_service = self._get_service_from_path(file_path)
        if not importing_service:
            return issues  # Skip files not in any service

        # Extract and check imports
        imports = self._extract_imports(content)

        for line_num, line_content, imported_module in imports:
            is_forbidden, severity = self._is_forbidden_import(importing_service, imported_module)

            if is_forbidden:
                # Determine the forbidden service
                forbidden_service = None
                for service in self.forbidden_imports[importing_service]:
                    if imported_module.startswith(service):
                        forbidden_service = service
                        break

                message = (
                    f"Cross-service import violation: '{importing_service}' service cannot import from "
                    f"'{forbidden_service}' service. Use shared libraries (integrations, db_api) or proper boundaries."
                )

                issues.append(
                    LintIssue(
                        file_path=file_path,
                        line_number=line_num,
                        line_content=line_content,
                        issue_type=f"forbidden_import_{importing_service}_to_{forbidden_service}",
                        message=message,
                        severity=severity,
                    )
                )

        return issues

    def lint_directory(self, directory: Path) -> List[LintIssue]:
        """Lint all Python files in a directory recursively."""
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

        # Find all .py files recursively
        py_files = list(directory.rglob("*.py"))

        for py_file in py_files:
            # Skip __pycache__ and .git directories
            if any(part.startswith(".") or part == "__pycache__" for part in py_file.parts):
                continue

            issues.extend(self.lint_file(py_file))

        return issues

    def lint_all_services(self) -> List[LintIssue]:
        """Lint all service directories."""
        issues = []

        for _service_name, service_path in self.services.items():
            if service_path.exists():
                issues.extend(self.lint_directory(service_path))

        return issues

    def suggest_fix(self, issue: LintIssue) -> str | None:
        """Suggest a fix for the given issue."""
        suggestions = {
            "forbidden_import_portal_to_rest": (
                "Portal should communicate with REST API via HTTP requests, not direct imports. "
                "Use fetch() or axios for API calls."
            ),
            "forbidden_import_portal_to_db_api": (
                "Portal should use REST API instead of direct database access. "
                "Make API calls to rest/ service endpoints."
            ),
        }

        for pattern, suggestion in suggestions.items():
            if issue.issue_type.startswith(pattern):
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

    def run_linter(
        self,
        paths: List[Path] = None,
        show_suggestions: bool = True,
        no_warnings: bool = False,
    ) -> int:
        """Run the linter and return exit code."""
        # Collect issues
        if not paths:
            issues = self.lint_all_services()
        else:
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

        # Filter issues
        if no_warnings:
            issues = [issue for issue in issues if issue.severity == "error"]

        # Sort issues by severity, then by file, then by line number
        severity_order = {"error": 0, "warning": 1, "info": 2}
        issues.sort(key=lambda x: (severity_order.get(x.severity, 3), str(x.file_path), x.line_number))

        # Print results
        if not issues:
            print("✅ No service architecture issues found!")
            return 0

        print(f"Found {len(issues)} service architecture issue(s):")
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
        description="Service architecture linter for cross-service import validation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  scripts/service_architecture_lint.py                    # Check all services
  scripts/service_architecture_lint.py rest/              # Check specific service
  scripts/service_architecture_lint.py path/to/file.py   # Check specific file
  scripts/service_architecture_lint.py --no-warnings     # Show only errors
        """,
    )

    parser.add_argument(
        "paths", nargs="*", type=Path, help="Python files or directories to check (default: all services)"
    )

    parser.add_argument("--no-suggestions", action="store_true", help="Don't show fix suggestions")
    parser.add_argument("--no-warnings", action="store_true", help="Show only errors, hide warnings")

    args = parser.parse_args()

    # Initialize linter
    linter = ServiceArchitectureLinter()

    # Run linter
    exit_code = linter.run_linter(
        paths=args.paths if args.paths else None,
        show_suggestions=not args.no_suggestions,
        no_warnings=args.no_warnings,
    )

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
