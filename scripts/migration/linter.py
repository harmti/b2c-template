#!/usr/bin/env python3
"""
Migration linter for detecting dangerous patterns and ensuring best practices.
Checks migration files for common issues before deployment.
"""

import argparse
import re
import sys
from pathlib import Path
from typing import List, NamedTuple


class LintResult(NamedTuple):
    """Result of linting a single migration file."""

    file: Path
    warnings: List[str]
    errors: List[str]


class MigrationLinter:
    def __init__(self, db_dir: Path):
        self.db_dir = db_dir
        self.migrations_dir = db_dir / "migrations"

        # Dangerous patterns to detect
        self.dangerous_patterns = {
            r"DROP\s+.*CASCADE": "DROP CASCADE can have unintended consequences",
            r"TRUNCATE\s+TABLE": "TRUNCATE cannot be rolled back in a transaction",
            r"DELETE\s+FROM\s+\w+\s*;": "DELETE without WHERE clause affects entire table",
            r"UPDATE\s+\w+\s+SET\s+.*\s*;": "UPDATE without WHERE clause affects entire table (check carefully)",
        }

        # Performance warning patterns
        self.performance_patterns = {
            r"ALTER\s+TABLE\s+\w+\s+ADD\s+COLUMN.*NOT\s+NULL(?!\s+DEFAULT)": (
                "Adding NOT NULL column without DEFAULT requires table rewrite"
            ),
            r"CREATE\s+INDEX(?!\s+CONCURRENTLY)": (
                "CREATE INDEX without CONCURRENTLY blocks writes (consider CONCURRENTLY)"
            ),
            r"ALTER\s+TABLE\s+\w+\s+ALTER\s+COLUMN\s+\w+\s+TYPE": "Changing column type may require table rewrite",
        }

        # Required patterns
        self.required_patterns = {
            "transaction_begin": r"BEGIN\s*;",
            "transaction_commit": r"COMMIT\s*;",
            "migration_insert": r"INSERT\s+INTO\s+schema_migrations",
        }

    def get_migration_files(self) -> List[Path]:
        """Get all migration files in order."""
        return sorted(self.migrations_dir.glob("*.sql"))

    def check_sequential_numbering(self, files: List[Path]) -> List[str]:
        """Check that migration files follow sequential numbering."""
        issues = []
        expected_number = 1

        for file in files:
            # Extract number from filename (e.g., "001" from "001_baseline.sql")
            match = re.match(r"^(\d{3})_.*\.sql$", file.name)
            if not match:
                issues.append(f"Migration file {file.name} doesn't follow naming convention (XXX_description.sql)")
                continue

            file_number = int(match.group(1))
            if file_number != expected_number:
                issues.append(
                    f"Migration numbering gap: expected {expected_number:03d}, found {file_number:03d} in {file.name}"
                )

            expected_number = file_number + 1

        return issues

    def lint_migration_file(self, file_path: Path) -> LintResult:
        """Lint a single migration file."""
        warnings = []
        errors = []

        try:
            with open(file_path, "r") as f:
                content = f.read()

            # Check for required patterns
            if not re.search(self.required_patterns["transaction_begin"], content, re.IGNORECASE):
                errors.append("Missing BEGIN statement - migrations should run in transactions")

            if not re.search(self.required_patterns["transaction_commit"], content, re.IGNORECASE):
                errors.append("Missing COMMIT statement - migrations should run in transactions")

            if not re.search(self.required_patterns["migration_insert"], content, re.IGNORECASE):
                errors.append("Missing schema_migrations INSERT - migration won't be tracked")

            # Check for dangerous patterns
            for pattern, message in self.dangerous_patterns.items():
                if re.search(pattern, content, re.IGNORECASE):
                    warnings.append(f"Dangerous pattern: {message}")

            # Check for performance warnings
            for pattern, message in self.performance_patterns.items():
                if re.search(pattern, content, re.IGNORECASE):
                    warnings.append(f"Performance warning: {message}")

            # Check for very long lines that might indicate complex operations
            MAX_LINE_LENGTH = 200
            lines = content.split("\n")
            for line_num, line in enumerate(lines, 1):
                if len(line) > MAX_LINE_LENGTH:
                    warnings.append(f"Line {line_num} is very long ({len(line)} chars) - consider breaking it up")

            # Check for missing comments on complex operations
            if re.search(r"ALTER\s+TABLE", content, re.IGNORECASE) and not re.search(r"--.*", content):
                warnings.append("Complex operations should include explanatory comments")

            # Check for potentially problematic data migrations
            if re.search(r"UPDATE.*WHERE.*IN\s*\(SELECT", content, re.IGNORECASE | re.DOTALL):
                warnings.append("Complex UPDATE with subquery - test on staging data first")

        except Exception as e:
            errors.append(f"Failed to read file: {e}")

        return LintResult(file_path, warnings, errors)

    def check_migration_consistency(self, files: List[Path]) -> List[str]:
        """Check for consistency issues across migration files."""
        issues = []

        # Check for duplicate version numbers (should be caught by sequential check, but double-check)
        versions = []
        for file in files:
            match = re.match(r"^(\d{3})_.*\.sql$", file.name)
            if match:
                version = match.group(1)
                if version in versions:
                    issues.append(f"Duplicate version number {version} found")
                versions.append(version)

        # Check for missing baseline migration
        if files and not files[0].name.startswith("001_"):
            issues.append("First migration should be 001_baseline.sql or similar")

        return issues

    def _print_issues(self, issues: List[str], issue_type: str) -> None:
        """Print issues with proper formatting."""
        if issues:
            for issue in issues:
                print(f"  ❌ {issue}")
        else:
            print(f"  ✅ {issue_type} is correct")

    def _lint_individual_files(self, migration_files: List[Path], verbose: bool) -> tuple[int, int]:
        """Lint individual migration files and return error/warning counts."""
        print("\n3️⃣ Linting individual migration files...")
        total_errors = 0
        total_warnings = 0

        for migration_file in migration_files:
            result = self.lint_migration_file(migration_file)

            if result.errors or result.warnings or verbose:
                print(f"\n📝 {migration_file.name}:")

                for error in result.errors:
                    print(f"  ❌ ERROR: {error}")
                    total_errors += 1

                for warning in result.warnings:
                    print(f"  ⚠️  WARNING: {warning}")
                    total_warnings += 1

                if not result.errors and not result.warnings:
                    print("  ✅ No issues found")

        return total_errors, total_warnings

    def _print_summary(
        self,
        migration_files: List[Path],
        total_errors: int,
        numbering_issues: List[str],
        consistency_issues: List[str],
        total_warnings: int,
    ) -> bool:
        """Print summary and return success status."""
        print("\n📊 Linting Summary:")
        print(f"  Files checked: {len(migration_files)}")
        print(f"  Errors: {total_errors + len(numbering_issues) + len(consistency_issues)}")
        print(f"  Warnings: {total_warnings}")

        has_errors = total_errors > 0 or numbering_issues or consistency_issues

        if has_errors:
            print("\n❌ Migration linting FAILED")
            print("Please fix the errors above before proceeding with deployment.")
            return False
        elif total_warnings > 0:
            print("\n⚠️  Migration linting PASSED with warnings")
            print("Consider addressing the warnings above for better safety.")
            return True
        else:
            print("\n✅ Migration linting PASSED")
            print("All migration files look good!")
            return True

    def lint_all_migrations(self, verbose: bool = False) -> bool:
        """Lint all migration files."""
        print("🔍 Linting migration files...")

        migration_files = self.get_migration_files()

        if not migration_files:
            print("✅ No migration files found - nothing to lint")
            return True

        print(f"Found {len(migration_files)} migration file(s)")

        # Check sequential numbering
        print("\n1️⃣ Checking sequential numbering...")
        numbering_issues = self.check_sequential_numbering(migration_files)
        self._print_issues(numbering_issues, "Sequential numbering")

        # Check migration consistency
        print("\n2️⃣ Checking migration consistency...")
        consistency_issues = self.check_migration_consistency(migration_files)
        self._print_issues(consistency_issues, "Migration consistency")

        # Lint individual files
        total_errors, total_warnings = self._lint_individual_files(migration_files, verbose)

        # Summary and return result
        return self._print_summary(migration_files, total_errors, numbering_issues, consistency_issues, total_warnings)

    def suggest_improvements(self) -> None:
        """Suggest general improvements for migration practices."""
        print("\n💡 Migration Best Practices:")
        print("  • Always wrap migrations in BEGIN/COMMIT transactions")
        print("  • Use CREATE INDEX CONCURRENTLY for large tables")
        print("  • Add descriptive comments for complex operations")
        print("  • Test data migrations on staging data first")
        print("  • Avoid DROP CASCADE unless absolutely necessary")
        print("  • Consider performance impact of schema changes")
        print("  • Include rollback plan in migration comments")


def main():
    parser = argparse.ArgumentParser(description="Lint database migration files")
    parser.add_argument("--db-dir", default="db", help="Database directory (default: db)")
    parser.add_argument("--verbose", action="store_true", help="Show details for all files")
    parser.add_argument("--suggest", action="store_true", help="Show best practices suggestions")

    args = parser.parse_args()

    db_dir = Path(args.db_dir)
    if not db_dir.exists():
        print(f"Error: Database directory {db_dir} does not exist")
        sys.exit(1)

    linter = MigrationLinter(db_dir)
    success = linter.lint_all_migrations(verbose=args.verbose)

    if args.suggest:
        linter.suggest_improvements()

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
