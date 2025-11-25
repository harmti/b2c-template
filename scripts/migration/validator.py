#!/usr/bin/env python3
"""
Migration validator for checking schema consistency.
Validates that all migrations applied sequentially match the current schema.
"""

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional

import psycopg
from psycopg import sql

# Handle both direct execution and module import
try:
    from .generator import MigrationGenerator
except ImportError:
    # Direct execution - add parent directory to path
    sys.path.insert(0, str(Path(__file__).parent))
    from generator import MigrationGenerator


class MigrationValidator:
    def __init__(self, db_dir: Path, db_url: str):
        self.db_dir = db_dir
        self.db_url = db_url
        self.migrations_dir = db_dir / "migrations"
        self.schema_dir = db_dir / "schema"
        self.generated_dir = db_dir / "generated"

    def create_temp_database(self, temp_db_name: str) -> str:
        """Create a temporary database for validation testing."""
        try:
            # Extract postgres connection URL (without database name)
            postgres_url = self._get_postgres_url()

            # Create temp database
            with psycopg.connect(postgres_url) as conn:
                conn.autocommit = True
                with conn.cursor() as cur:
                    # Check if database exists and drop it
                    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (temp_db_name,))
                    if cur.fetchone():
                        cur.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(temp_db_name)))

                    # Create new database
                    cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(temp_db_name)))

            # Construct connection string for temp database
            return self._get_temp_db_url(temp_db_name)

        except psycopg.Error as e:
            raise Exception(f"Failed to create temp database: {e}")

    def _get_postgres_url(self) -> str:
        """Get postgres connection URL (without specific database)."""
        if "postgresql://" in self.db_url:
            if "?" in self.db_url:
                base_url, params = self.db_url.rsplit("?", 1)
                return base_url.rsplit("/", 1)[0] + f"/postgres?{params}"
            else:
                return self.db_url.rsplit("/", 1)[0] + "/postgres"
        else:
            # DSN format - simple approach
            return self.db_url.replace("dbname=", "dbname=postgres")

    def _get_temp_db_url(self, temp_db_name: str) -> str:
        """Get connection URL for temporary database."""
        if "postgresql://" in self.db_url:
            if "?" in self.db_url:
                base_url, params = self.db_url.rsplit("?", 1)
                return base_url.rsplit("/", 1)[0] + f"/{temp_db_name}?{params}"
            else:
                return self.db_url.rsplit("/", 1)[0] + f"/{temp_db_name}"
        else:
            # DSN format
            return self.db_url.replace("dbname=", f"dbname={temp_db_name}")

    def cleanup_temp_database(self, temp_db_name: str) -> None:
        """Clean up temporary database."""
        try:
            postgres_url = self._get_postgres_url()
            with psycopg.connect(postgres_url) as conn:
                conn.autocommit = True
                with conn.cursor() as cur:
                    cur.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(temp_db_name)))
        except psycopg.Error as e:
            print(f"Warning: Failed to cleanup temp database {temp_db_name}: {e}")

    def get_migration_files(self) -> List[Path]:
        """Get all migration files in order."""
        return sorted(self.migrations_dir.glob("*.sql"))

    def apply_migrations_to_temp_db(self, temp_db_url: str, with_schema: bool = False) -> bool:
        """Apply all migrations to temporary database.

        Args:
            temp_db_url: Database URL for temp database
            with_schema: If True, apply full schema first (for minimal baseline validation)
        """
        migration_files = self.get_migration_files()

        if not migration_files:
            print("  No migration files found - applying baseline schema from migration start point")
            # Get baseline schema from migration start commit
            try:
                generator = MigrationGenerator(self.db_dir, self.db_url)
                baseline_schema = generator.get_baseline_schema()

                with psycopg.connect(temp_db_url) as conn:
                    with conn.cursor() as cur:
                        cur.execute(baseline_schema)

                print("  ✅ Baseline schema applied from migration start point")
                return True
            except Exception as e:
                print(f"  ❌ Failed to apply baseline schema: {e}")
                return False

        # For minimal baseline, we need to apply the schema first
        if with_schema:
            print("  Applying current schema before migrations (minimal baseline mode)...")
            current_schema = self.generate_current_schema()
            if current_schema is None:
                return False

            if not self.apply_current_schema_to_temp_db(temp_db_url, current_schema):
                return False

        print(f"  Applying {len(migration_files)} migration(s) to temp database...")

        for migration_file in migration_files:
            print(f"    - {migration_file.name}")
            try:
                with open(migration_file, "r") as f:
                    migration_sql = f.read()

                with psycopg.connect(temp_db_url) as conn:
                    with conn.cursor() as cur:
                        cur.execute(migration_sql)

            except (psycopg.Error, Exception) as e:
                print(f"    ❌ Failed to apply migration {migration_file.name}: {e}")
                return False

        print("  ✅ All migrations applied successfully")
        return True

    def generate_current_schema(self) -> Optional[str]:
        """Generate current schema from schema files."""
        print("  Generating current schema...")

        try:
            # Use make to generate schema
            subprocess.run(
                ["make", "generate-schema"], cwd=self.db_dir.parent, capture_output=True, text=True, check=True
            )

            schema_file = self.generated_dir / "schema.sql"
            if not schema_file.exists():
                print("  ❌ Generated schema file not found")
                return None

            with open(schema_file, "r") as f:
                return f.read()

        except subprocess.CalledProcessError as e:
            print(f"  ❌ Failed to generate schema: {e.stderr}")
            return None

    def apply_current_schema_to_temp_db(self, temp_db_url: str, schema_sql: str) -> bool:
        """Apply current schema to a temporary database."""
        try:
            with psycopg.connect(temp_db_url) as conn:
                with conn.cursor() as cur:
                    cur.execute(schema_sql)
            return True
        except psycopg.Error as e:
            print(f"  ❌ Failed to apply current schema: {e}")
            return False

    def compare_databases(self, db1_url: str, db2_url: str) -> bool:
        """Compare two databases using pg_dump for schema comparison."""
        try:
            # Generate schema dumps for both databases
            dump1 = self._dump_database_schema(db1_url, "migrations")
            dump2 = self._dump_database_schema(db2_url, "schema")

            if dump1 is None or dump2 is None:
                return False

            # Simple string comparison for now
            # In production, you might want to use migra or more sophisticated comparison
            if dump1.strip() == dump2.strip():
                print("  ✅ Database schemas match perfectly")
                return True
            else:
                print("  ❌ Database schemas differ")
                self._show_schema_differences(dump1, dump2)
                return False

        except Exception as e:
            print(f"  ❌ Failed to compare databases: {e}")
            return False

    def _dump_database_schema(self, db_url: str, label: str) -> Optional[str]:
        """Dump database schema using psycopg queries instead of pg_dump."""
        try:
            with psycopg.connect(db_url) as conn:
                with conn.cursor() as cur:
                    # Get all table definitions
                    cur.execute("""
                        SELECT
                            table_schema,
                            table_name,
                            'CREATE TABLE ' || table_schema || '.' || table_name || ' (' ||
                            array_to_string(
                                ARRAY(
                                    SELECT column_name || ' ' || data_type ||
                                           CASE
                                               WHEN character_maximum_length IS NOT NULL
                                               THEN '(' || character_maximum_length || ')'
                                               ELSE ''
                                           END ||
                                           CASE
                                               WHEN is_nullable = 'NO' THEN ' NOT NULL'
                                               ELSE ''
                                           END ||
                                           CASE
                                               WHEN column_default IS NOT NULL
                                               THEN ' DEFAULT ' || column_default
                                               ELSE ''
                                           END
                                    FROM information_schema.columns
                                    WHERE table_schema = t.table_schema
                                      AND table_name = t.table_name
                                    ORDER BY ordinal_position
                                ), ', '
                            ) || ');' as table_def
                        FROM information_schema.tables t
                        WHERE table_schema = 'public'
                        ORDER BY table_name
                    """)

                    tables = cur.fetchall()

                    # Get all indexes
                    cur.execute("""
                        SELECT
                            schemaname,
                            tablename,
                            indexname,
                            indexdef
                        FROM pg_indexes
                        WHERE schemaname = 'public'
                        ORDER BY indexname
                    """)

                    indexes = cur.fetchall()

                    # Combine into a simple schema representation
                    schema_parts = []

                    for table in tables:
                        schema_parts.append(table[2])  # table_def

                    for index in indexes:
                        if not index[2].endswith("_pkey"):  # Skip primary key indexes (auto-created)
                            schema_parts.append(index[3] + ";")  # indexdef

                    return "\n".join(sorted(schema_parts))

        except psycopg.Error as e:
            print(f"  ❌ Failed to dump {label} database schema: {e}")
            return None

    def _show_schema_differences(self, dump1: str, dump2: str) -> None:
        """Show differences between schema dumps."""
        # Write to temp files for diff
        with tempfile.NamedTemporaryFile(mode="w", suffix=".sql", delete=False) as f1:
            f1.write(dump1)
            temp1 = f1.name

        with tempfile.NamedTemporaryFile(mode="w", suffix=".sql", delete=False) as f2:
            f2.write(dump2)
            temp2 = f2.name

        try:
            # Show diff
            result = subprocess.run(["diff", "-u", temp1, temp2], check=False, capture_output=True, text=True)

            if result.stdout:
                print("\n📋 Schema differences:")
                print(result.stdout)
            else:
                print("  ⚠️  Schemas differ but diff output is empty")

        except FileNotFoundError:
            print("  ⚠️  diff command not available - schemas differ but can't show details")
        finally:
            # Cleanup temp files
            try:
                Path(temp1).unlink()
                Path(temp2).unlink()
            except Exception:
                pass

    def validate_baseline_marker(self) -> bool:
        """Validate that the baseline marker in schema files matches the last migration.

        Returns:
            True if baseline is valid or not applicable, False if there's a mismatch
        """
        # Get the last migration file
        migration_files = self.get_migration_files()
        if not migration_files:
            # No migrations yet, baseline validation not applicable
            return True

        last_migration = migration_files[-1].stem

        # Read the baseline from schema file
        schema_migrations_file = self.schema_dir / "100_schema_migrations.sql"
        if not schema_migrations_file.exists():
            print("  ⚠️  Warning: Schema migrations file not found, skipping baseline validation")
            return True

        with open(schema_migrations_file, "r") as f:
            content = f.read()

        # Extract baseline from the INSERT statement
        pattern = r"VALUES\s*\(\s*'000_SCHEMA_BASELINE'\s*,\s*'([^']*)'.*\)"
        match = re.search(pattern, content)

        if not match:
            print("  ⚠️  Warning: No baseline marker found in schema file")
            return True

        baseline_in_schema = match.group(1)

        if baseline_in_schema != last_migration:
            print("\n❌ Baseline marker validation FAILED")
            print(f"   Baseline in schema: {baseline_in_schema}")
            print(f"   Last migration file: {last_migration}")
            print("\nThe baseline marker should match the last migration file.")
            print("This usually means:")
            print("  - A new migration was created but baseline wasn't updated")
            print("  - The baseline was manually edited incorrectly")
            print("\nTo fix: Run migration generator again or manually update db/schema/100_schema_migrations.sql")
            return False

        print(f"  ✅ Baseline marker is correct: {baseline_in_schema}")
        return True

    def validate_migrations(self, verbose: bool = False) -> bool:
        """Main validation method."""
        print("🔍 Validating migration consistency...")

        # First, validate the baseline marker
        print("\n0️⃣ Validating baseline marker...")
        if not self.validate_baseline_marker():
            return False

        # Detect if we have a minimal baseline
        migration_files = self.get_migration_files()
        is_minimal_baseline = False

        if migration_files:
            # Check if first migration is a minimal baseline
            with open(migration_files[0], "r") as f:
                first_migration = f.read()
                # Minimal baseline won't have CREATE TABLE statements
                if "CREATE TABLE" not in first_migration or "schema_migrations" not in first_migration:
                    is_minimal_baseline = True
                    print("  📝 Detected minimal baseline migration")

        # Create temporary databases for comparison
        temp_db_migrations = f"temp_migrations_{hash(self.db_url) % 10000}"
        temp_db_schema = f"temp_schema_{hash(self.db_url) % 10000}"

        success = True

        try:
            # Create temp databases
            print("\n1️⃣ Setting up temporary databases...")
            temp_migrations_url = self.create_temp_database(temp_db_migrations)
            temp_schema_url = self.create_temp_database(temp_db_schema)

            # Apply migrations to first temp database
            print("\n2️⃣ Applying migrations...")
            # For minimal baseline, apply schema first then migrations
            if not self.apply_migrations_to_temp_db(temp_migrations_url, with_schema=is_minimal_baseline):
                success = False
                return False

            # Generate and apply current schema to second temp database
            print("\n3️⃣ Applying current schema...")
            current_schema = self.generate_current_schema()
            if current_schema is None:
                success = False
                return False

            if not self.apply_current_schema_to_temp_db(temp_schema_url, current_schema):
                success = False
                return False

            # Compare the two databases
            print("\n4️⃣ Comparing schemas...")
            if not self.compare_databases(temp_migrations_url, temp_schema_url):
                success = False
                print("\n❌ Migration validation FAILED")
                print("The result of applying all migrations does not match the current schema.")
                print("This usually means:")
                print("  - Schema files were modified without generating a migration")
                print("  - A migration file was manually edited")
                print("  - There's an inconsistency in the migration sequence")
                print("\nTo fix this, run: make migrate-generate MSG='fix schema inconsistency'")
                return False

            if success:
                print("\n✅ Migration validation PASSED")
                print("All migrations are consistent with the current schema.")

        finally:
            # Cleanup
            print("\n🧹 Cleaning up temporary databases...")
            self.cleanup_temp_database(temp_db_migrations)
            self.cleanup_temp_database(temp_db_schema)

        return success


def main():
    parser = argparse.ArgumentParser(description="Validate database migrations")
    parser.add_argument("--db-url", required=True, help="Database connection URL")
    parser.add_argument("--db-dir", default="db", help="Database directory (default: db)")
    parser.add_argument("--verbose", action="store_true", help="Show detailed output")

    args = parser.parse_args()

    db_dir = Path(args.db_dir)
    if not db_dir.exists():
        print(f"Error: Database directory {db_dir} does not exist")
        sys.exit(1)

    validator = MigrationValidator(db_dir, args.db_url)
    success = validator.validate_migrations(verbose=args.verbose)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
