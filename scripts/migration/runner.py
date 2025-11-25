#!/usr/bin/env python3
"""
Migration runner for applying database migrations.
Applies pending migrations incrementally.
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Set

import psycopg


class MigrationRunner:
    def __init__(self, db_dir: Path, db_url: str):
        self.db_dir = db_dir
        self.db_url = db_url
        self.migrations_dir = db_dir / "migrations"
        self.schema_dir = db_dir / "schema"
        self.func_dir = db_dir / "func"
        self.generated_dir = db_dir / "generated"

    def get_applied_migrations(self) -> Set[str]:
        """Get list of already applied migrations from database."""
        try:
            with psycopg.connect(self.db_url) as conn:
                with conn.cursor() as cur:
                    try:
                        cur.execute("SELECT version FROM schema_migrations ORDER BY applied_at")
                        return {row[0] for row in cur.fetchall()}
                    except psycopg.errors.UndefinedTable:
                        # Table doesn't exist yet
                        return set()
        except psycopg.Error as e:
            print(f"Error getting applied migrations: {e}")
            return set()

    def get_pending_migrations(self) -> List[Path]:
        """Get list of migrations that haven't been applied yet.

        Uses the is_migration_pending() SQL function to determine if a migration
        is pending. This respects the baseline marker, so migrations that are
        "baked into" schema files are not considered pending.
        """
        all_migrations = sorted(self.migrations_dir.glob("*.sql"))

        pending = []
        try:
            with psycopg.connect(self.db_url) as conn:
                with conn.cursor() as cur:
                    for migration_file in all_migrations:
                        version = migration_file.stem
                        # Use SQL function to check if pending
                        cur.execute("SELECT is_migration_pending(%s)", (version,))
                        is_pending = cur.fetchone()[0]
                        if is_pending:
                            pending.append(migration_file)
        except psycopg.Error as e:
            # If the function doesn't exist (old database), fall back to simple check
            print(f"⚠️  Warning: Could not use is_migration_pending() function: {e}")
            print("    Falling back to simple applied check")
            applied = self.get_applied_migrations()
            pending = [m for m in all_migrations if m.stem not in applied]

        return pending

    def apply_migration(self, migration_file: Path) -> bool:
        """Apply a single migration file."""
        print(f"\n📝 Applying migration: {migration_file.name}")

        try:
            with open(migration_file, "r") as f:
                sql_content = f.read()

            start_time = time.time()

            with psycopg.connect(self.db_url) as conn:
                with conn.cursor() as cur:
                    cur.execute(sql_content)

            execution_time_ms = int((time.time() - start_time) * 1000)

            # Update execution time if migration tracking was successful
            version = migration_file.stem
            try:
                with psycopg.connect(self.db_url) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "UPDATE schema_migrations SET execution_time_ms = %s WHERE version = %s",
                            (execution_time_ms, version),
                        )
            except psycopg.Error:
                # Non-critical error if updating execution time fails
                pass

            print(f"  ✅ Applied successfully ({execution_time_ms}ms)")
            return True

        except psycopg.Error as e:
            print(f"  ❌ Failed to apply migration: {e}")
            return False
        except Exception as e:
            print(f"  ❌ Failed to read migration file: {e}")
            return False

    def deploy_functions(self) -> bool:
        """Deploy all SQL functions (DROP and CREATE)."""
        print("\n🔧 Deploying functions...")

        # Generate combined functions file
        print("  Generating functions file...")
        subprocess.run(["make", "generate-funcs"], cwd=self.db_dir.parent, check=True, capture_output=True)

        funcs_file = self.generated_dir / "funcs.sql"
        if not funcs_file.exists():
            print("  ⚠️  No functions file found")
            return True

        with open(funcs_file, "r") as f:
            funcs_sql = f.read()

        # Apply functions
        print("  Applying functions...")
        try:
            with psycopg.connect(self.db_url) as conn:
                with conn.cursor() as cur:
                    cur.execute(funcs_sql)
            print("  ✅ Functions deployed successfully")
            return True
        except psycopg.Error as e:
            print(f"  ❌ Failed to deploy functions: {e}")
            return False

    def regenerate_python_api(self) -> bool:
        """Regenerate Python database API."""
        print("\n🐍 Regenerating Python API...")

        try:
            subprocess.run(
                ["make", "generate-dbapi"], cwd=self.db_dir.parent, capture_output=True, text=True, check=True
            )
            print("  ✅ Python API regenerated successfully")
            return True
        except subprocess.CalledProcessError as e:
            print(f"  ❌ Failed to regenerate Python API: {e.stderr}")
            return False

    def _handle_dry_run(self, pending: List[Path]) -> bool:
        """Handle dry run mode execution."""
        print("\n🔍 DRY RUN MODE - No changes will be made")

        if pending:
            print(f"\n📋 Found {len(pending)} pending migration(s):")
            for migration in pending:
                print(f"  - {migration.name}")

        print("\n✅ Dry run complete. Run without --dry-run to apply migrations.")
        return True

    def _execute_migrations(self, pending: List[Path]) -> bool:
        """Execute the actual migration process."""
        # Apply pending migrations
        for migration in pending:
            if not self.apply_migration(migration):
                print(f"\n❌ Migration failed. Stopping at {migration.name}")
                return False

        # Deploy functions
        if not self.deploy_functions():
            print("\n⚠️  Function deployment failed, but continuing...")

        # Regenerate Python API
        if not self.regenerate_python_api():
            print("\n⚠️  Python API regeneration failed, but continuing...")

        print("\n✅ All migrations completed successfully!")
        return True

    def run_migrations(self, dry_run: bool = False) -> bool:
        """Run all pending migrations."""
        # Check for pending migrations
        pending = self.get_pending_migrations()

        if not pending:
            print("✅ No pending migrations")
            return True

        if dry_run:
            return self._handle_dry_run(pending)

        return self._execute_migrations(pending)

    def _show_baseline_info(self) -> None:
        """Display baseline marker information."""
        try:
            with psycopg.connect(self.db_url) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM get_migration_status()")
                    result = cur.fetchone()
                    if result:
                        baseline_version, applied_count, has_baseline = result
                        if has_baseline and baseline_version:
                            print(f"\n📍 Baseline: {baseline_version}")
                            print("   (migrations up to and including this are baked into schema files)")
        except psycopg.Error:
            # If function doesn't exist, skip baseline display
            pass

    def _show_last_migration_details(self) -> None:
        """Display details of the last applied migration."""
        try:
            with psycopg.connect(self.db_url) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT version, description, applied_at, execution_time_ms "
                        "FROM schema_migrations "
                        "WHERE version != '000_SCHEMA_BASELINE' "
                        "ORDER BY applied_at DESC LIMIT 1"
                    )
                    row = cur.fetchone()
                    if row:
                        version, description, applied_at, execution_time_ms = row
                        print("\n📅 Last migration:")
                        print(f"  Version: {version}")
                        print(f"  Description: {description}")
                        print(f"  Applied: {applied_at}")
                        if execution_time_ms:
                            print(f"  Duration: {execution_time_ms}ms")
        except Exception:  # noqa: S110
            pass

    def show_status(self) -> None:
        """Show migration status."""
        applied = self.get_applied_migrations()
        pending = self.get_pending_migrations()

        print("\n📊 Migration Status")
        print("=" * 50)

        self._show_baseline_info()

        # Show applied migrations
        real_applied = [v for v in applied if v != "000_SCHEMA_BASELINE"]
        if real_applied:
            print(f"\n✅ Applied migrations ({len(real_applied)}):")
            for version in sorted(real_applied):
                print(f"  - {version}")
        else:
            print("\n📭 No migrations have been applied yet")

        # Show pending migrations
        if pending:
            print(f"\n⏳ Pending migrations ({len(pending)}):")
            for migration in pending:
                print(f"  - {migration.name}")
        else:
            print("\n✅ All migrations are up to date")

        if applied:
            self._show_last_migration_details()


def main():
    parser = argparse.ArgumentParser(description="Run database migrations incrementally")
    parser.add_argument("--db-url", required=True, help="Database connection URL")
    parser.add_argument("--db-dir", default="db", help="Database directory (default: db)")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be done without making changes")
    parser.add_argument("--status", action="store_true", help="Show migration status")

    args = parser.parse_args()

    db_dir = Path(args.db_dir)
    if not db_dir.exists():
        print(f"Error: Database directory {db_dir} does not exist")
        sys.exit(1)

    runner = MigrationRunner(db_dir, args.db_url)

    if args.status:
        runner.show_status()
    else:
        success = runner.run_migrations(dry_run=args.dry_run)
        sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
