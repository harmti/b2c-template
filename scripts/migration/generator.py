#!/usr/bin/env python3
"""
Migration generator for database schema changes.
Compares current schema with applied migrations to generate new migration files.
Uses psycopg for database operations (consistent with tests).
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import psycopg
from psycopg import sql


class MigrationGenerator:
    def __init__(self, db_dir: Path, db_url: str):
        self.db_dir = db_dir
        self.db_url = db_url
        self.schema_dir = db_dir / "schema"
        self.migrations_dir = db_dir / "migrations"
        self.generated_dir = db_dir / "generated"

        # Ensure directories exist
        self.migrations_dir.mkdir(exist_ok=True)
        self.generated_dir.mkdir(exist_ok=True)

    def get_migration_start_commit(self) -> str:
        """Get the commit hash representing pre-migration schema state."""
        config_file = self.migrations_dir / "000_migration_start.conf"
        if not config_file.exists():
            self._raise_migration_not_initialized_error(config_file)

        with open(config_file) as f:
            for line in f:
                if "commit:" in line and not line.strip().startswith("#"):
                    commit = line.split(":", 1)[1].strip()
                    # Remove inline comments
                    if "#" in commit:
                        commit = commit.split("#")[0].strip()
                    if not commit.startswith("<"):  # Not a placeholder
                        return commit

        raise Exception("Valid commit not found in migration config")

    def _raise_migration_not_initialized_error(self, config_file: Path) -> None:
        """Raise helpful error when migration system is not initialized."""
        error_msg = f"""
❌ Migration system is not initialized yet.

The migration system is in "not-in-use" mode. To start using migrations:

🚀 Initialize the migration system:
   make migration-init

This will:
  • Capture your current schema state as the baseline
  • Create the migration start configuration ({config_file.name})
  • Enable the migration workflow from this point forward

After initialization, you can:
  • Make schema changes
  • Generate migrations: make migration-generate MSG="description"
  • Apply migrations: make migrate

For more info, see: db/README.md#database-migrations
"""
        raise Exception(error_msg.strip())

    def get_baseline_schema(self) -> str:
        """Generate baseline schema from committed source files."""
        try:
            start_commit = self.get_migration_start_commit()
        except Exception as e:
            raise Exception(f"Cannot determine migration starting point: {e}")

        with tempfile.TemporaryDirectory() as tmpdir:
            # Copy committed schema files to temp dir
            temp_schema_dir = Path(tmpdir) / "schema"
            temp_schema_dir.mkdir()

            # Get list of schema files from git
            try:
                result = subprocess.run(
                    ["git", "ls-tree", start_commit, "db/schema/"], capture_output=True, text=True, check=True
                )
            except subprocess.CalledProcessError as e:
                raise Exception(f"Cannot access git history for commit {start_commit}: {e}")

            # Extract each file from git
            GIT_LS_TREE_MIN_PARTS = 4
            GIT_LS_TREE_FILENAME_INDEX = 3
            for line in result.stdout.strip().split("\n"):
                if line:
                    parts = line.split()
                    if len(parts) >= GIT_LS_TREE_MIN_PARTS:
                        filename = parts[GIT_LS_TREE_FILENAME_INDEX].split("/")[-1]
                        if filename.endswith(".sql"):
                            # Get file content from git
                            try:
                                content = subprocess.run(
                                    ["git", "show", f"{start_commit}:db/schema/{filename}"],
                                    capture_output=True,
                                    text=True,
                                    check=True,
                                ).stdout
                                (temp_schema_dir / filename).write_text(content)
                            except subprocess.CalledProcessError:
                                # File might not exist in that commit, skip it
                                continue

            # Generate schema.sql from these files
            combined_schema = []
            for schema_file in sorted(temp_schema_dir.glob("*.sql")):
                with open(schema_file, "r") as f:
                    combined_schema.append(f"-- From {schema_file.name}\n")
                    combined_schema.append(f.read())
                    combined_schema.append("\n")

            return "\n".join(combined_schema)

    def generate_migration_filename(self, description: str) -> str:
        """Generate migration filename."""
        # Build filename
        next_number = self.get_next_migration_number()
        safe_description = description.lower().replace(" ", "_").replace("-", "_")
        safe_description = "".join(c for c in safe_description if c.isalnum() or c == "_")

        return f"{next_number}_{safe_description}.sql"

    def _handle_minimal_baseline_comparison(self, temp_db1_url: str, existing_migrations: list) -> None:
        """Handle schema comparison for minimal baseline migrations."""
        if len(existing_migrations) != 1:
            return

        with open(existing_migrations[0], "r") as f:
            first_migration = f.read()
            if "INSERT INTO schema_migrations" in first_migration and "CREATE TABLE" not in first_migration:
                # This is a minimal baseline - generate baseline schema on-demand
                print("Minimal baseline detected - comparing schema states...")

                try:
                    baseline_schema = self.get_baseline_schema()
                except Exception as e:
                    self._print_baseline_error(e)
                    sys.exit(1)

                # Apply baseline schema to temp_db1
                print("Applying baseline schema to temporary database...")
                with psycopg.connect(temp_db1_url, autocommit=False) as conn:
                    try:
                        with conn.cursor() as cur:
                            cur.execute(baseline_schema)
                        conn.commit()
                    except psycopg.Error as e:
                        conn.rollback()
                        print(f"Error applying baseline schema: {e}")
                        raise
                return

        # Full baseline or regular migrations
        print("Applying existing migrations to temporary database...")
        self.apply_migrations_to_db(temp_db1_url)

    def _print_baseline_error(self, error: Exception) -> None:
        """Print detailed error message for baseline schema issues."""
        print("❌ Cannot determine baseline schema state")
        print(f"Error: {error}")
        print("This usually means:")
        print("  - Migration start configuration is missing or invalid")
        print("  - Git history is not available")
        print("  - The specified commit doesn't exist")
        print("\nTo fix:")
        print("  1. Ensure db/migrations/000_migration_start.conf exists and has valid commit")
        print("  2. Make sure you're in a git repository")
        print("  3. Verify the commit hash in the config file exists")

    def _create_migration_content_and_file(self, description: str, migration_sql: str) -> tuple[str, Path]:
        """Create migration file content and determine filename."""
        next_number = self.get_next_migration_number()
        safe_description = description.lower().replace(" ", "_").replace("-", "_")
        safe_description = "".join(c for c in safe_description if c.isalnum() or c == "_")
        migration_name = f"{next_number}_{safe_description}"

        # Generate filename
        migration_filename = self.generate_migration_filename(description)
        migration_file = self.migrations_dir / migration_filename

        # Create migration content
        migration_content = f"""-- Migration: {migration_name}
-- Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
-- Description: {description}

BEGIN;

{migration_sql}

-- Record migration
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('{migration_name}', '{description}', NOW())
ON CONFLICT (version) DO NOTHING;

COMMIT;
"""

        return migration_content, migration_file

    def inject_baseline_marker(self, migration_name: str) -> None:
        """Inject the baseline marker INSERT statement into the schema file.

        This is called when generating the first migration to add the baseline marker.

        Args:
            migration_name: The migration version (e.g., '001_baseline')
        """
        schema_migrations_file = self.schema_dir / "100_schema_migrations.sql"

        if not schema_migrations_file.exists():
            print(f"⚠️  Warning: {schema_migrations_file} not found, skipping baseline injection")
            return

        # Read the file
        with open(schema_migrations_file, "r") as f:
            content = f.read()

        # Check if baseline marker already exists
        if "000_SCHEMA_BASELINE" in content:
            print("⚠️  Baseline marker already exists, updating instead")
            self.update_baseline_marker(migration_name)
            return

        # Inject the baseline marker at the end of the file
        baseline_marker = f"""
-- Baseline marker
-- This special row tracks which migration version is "baked into" the schema files.
-- When db-reset-dev runs, it creates tables from schema files (not migrations),
-- so we need to know which migrations are already included in those schema files.
--
-- Version: 000_SCHEMA_BASELINE (magic marker value, not a real migration)
-- Description: Contains the actual migration version (e.g., "001_baseline")
--
-- This marker is automatically updated by the migration generator when new migrations
-- are created. The baseline represents the last migration whose changes are included
-- in the schema files.
--
-- After db-reset-dev, only migrations AFTER this baseline are considered "pending".
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('000_SCHEMA_BASELINE', '{migration_name}', NOW())
ON CONFLICT (version) DO UPDATE SET description = EXCLUDED.description, applied_at = NOW();
"""

        # Append to file
        new_content = content.rstrip() + "\n" + baseline_marker

        # Write back
        with open(schema_migrations_file, "w") as f:
            f.write(new_content)

        print(f"✅ Injected baseline marker in schema: {migration_name}")

    def update_baseline_marker(self, migration_name: str) -> None:
        """Update the baseline marker in the schema file to reflect the new migration.

        Args:
            migration_name: The migration version (e.g., '002_add_external_invoices...')
        """
        schema_migrations_file = self.schema_dir / "100_schema_migrations.sql"

        if not schema_migrations_file.exists():
            print(f"⚠️  Warning: {schema_migrations_file} not found, skipping baseline update")
            return

        # Read the file
        with open(schema_migrations_file, "r") as f:
            content = f.read()

        # Find and replace the baseline marker INSERT statement
        # Pattern: VALUES ('000_SCHEMA_BASELINE', 'XXX_old_migration', NOW())
        pattern = r"(VALUES\s*\(\s*'000_SCHEMA_BASELINE'\s*,\s*)'[^']*'(\s*,\s*NOW\(\)\s*\))"
        replacement = rf"\g<1>'{migration_name}'\g<2>"

        new_content, count = re.subn(pattern, replacement, content)

        if count == 0:
            print("⚠️  Warning: Could not find baseline marker to update")
            print("     Please manually update the baseline in db/schema/100_schema_migrations.sql")
            return

        if count > 1:
            print("⚠️  Warning: Found multiple baseline markers, updated all")

        # Write back
        with open(schema_migrations_file, "w") as f:
            f.write(new_content)

        print(f"✅ Updated baseline marker in schema to: {migration_name}")

    def get_next_migration_number(self) -> str:
        """Get the next sequential migration number."""
        existing_migrations = sorted(self.migrations_dir.glob("*.sql"))
        if not existing_migrations:
            return "001"

        last_migration = existing_migrations[-1].stem
        last_number = last_migration.split("_")[0]
        try:
            next_number = int(last_number) + 1
            return f"{next_number:03d}"
        except ValueError:
            # If parsing fails, start from 001
            return "001"

    def create_temp_database(self, conn, temp_db_name: str) -> str:
        """Create a temporary database for migration testing using psycopg."""
        temp_db = temp_db_name
        try:
            # Need to set autocommit for CREATE DATABASE
            conn.autocommit = True
            with conn.cursor() as cur:
                # Check if database exists and drop it
                cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (temp_db,))
                if cur.fetchone():
                    cur.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(temp_db)))

                # Create new database
                cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(temp_db)))

            # Construct connection string for temp database
            # Parse the original URL to replace database name
            if "postgresql://" in self.db_url:
                # URL format
                if "?" in self.db_url:
                    base_url, params = self.db_url.rsplit("?", 1)
                    temp_url = base_url.rsplit("/", 1)[0] + f"/{temp_db}?{params}"
                else:
                    temp_url = self.db_url.rsplit("/", 1)[0] + f"/{temp_db}"
            else:
                # DSN format - parse and reconstruct
                dsn_parts = {}
                for part in self.db_url.split():
                    if "=" in part:
                        key, value = part.split("=", 1)
                        dsn_parts[key] = value
                dsn_parts["dbname"] = temp_db
                temp_url = " ".join([f"{k}={v}" for k, v in dsn_parts.items()])

            return temp_url

        except psycopg.Error as e:
            print(f"Error creating temporary database: {e}")
            sys.exit(1)
        finally:
            conn.autocommit = False

    def drop_temp_database(self, conn, temp_db_name: str):
        """Drop the temporary database using psycopg."""
        try:
            conn.autocommit = True
            with conn.cursor() as cur:
                # Terminate any connections to the temp database
                cur.execute(
                    """
                    SELECT pg_terminate_backend(pid)
                    FROM pg_stat_activity
                    WHERE datname = %s AND pid <> pg_backend_pid()
                """,
                    (temp_db_name,),
                )

                cur.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(temp_db_name)))
        except psycopg.Error:
            # Ignore errors when dropping temp database
            pass
        finally:
            conn.autocommit = False

    def apply_migrations_to_db(self, conn_url: str, baseline_mode: str = "minimal") -> List[str]:
        """Apply all existing migrations to a database.

        Args:
            conn_url: Database connection URL
            baseline_mode: How to handle baseline - 'minimal' or 'full'
                - minimal: Apply schema first (for development baseline)
                - full: Migrations contain full schema
        """
        applied = []

        # Get all migration files in order
        migrations = sorted(self.migrations_dir.glob("*.sql"))

        # Detect baseline mode from first migration if not specified
        is_minimal_baseline = False
        if migrations:
            with open(migrations[0], "r") as f:
                first_migration = f.read()
                # Minimal baseline won't have CREATE TABLE statements
                if "CREATE TABLE" not in first_migration or "schema_migrations" not in first_migration:
                    is_minimal_baseline = True

        # For minimal baseline, apply schema first to get the baseline state
        if is_minimal_baseline:
            print("  Applying baseline schema first (minimal baseline mode)...")
            self.apply_current_schema_to_db(conn_url)

        with psycopg.connect(conn_url, autocommit=False) as conn:
            for migration_file in migrations:
                print(f"  Applying migration: {migration_file.name}")
                try:
                    with open(migration_file, "r") as f:
                        sql_content = f.read()

                    with conn.cursor() as cur:
                        cur.execute(sql_content)
                    conn.commit()
                    applied.append(migration_file.name)

                except psycopg.Error as e:
                    conn.rollback()
                    print(f"Error applying migration {migration_file.name}: {e}")
                    raise

        return applied

    def apply_current_schema_to_db(self, conn_url: str):
        """Apply current schema files to a database."""
        # Combine all schema files
        combined_schema = []
        schema_files = sorted(self.schema_dir.glob("*.sql"))

        for schema_file in schema_files:
            with open(schema_file, "r") as f:
                combined_schema.append(f"-- From {schema_file.name}\n")
                combined_schema.append(f.read())
                combined_schema.append("\n")

        # Apply to database
        with psycopg.connect(conn_url, autocommit=False) as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("\n".join(combined_schema))
                conn.commit()
            except psycopg.Error as e:
                conn.rollback()
                print(f"Error applying current schema: {e}")
                raise

    def compare_schemas(self, db1_url: str, db2_url: str) -> Optional[str]:
        """Compare two database schemas using migra or pg_dump."""
        try:
            # Try to use migra if available
            result = subprocess.run(
                ["migra", "--unsafe", db1_url, db2_url], capture_output=True, text=True, check=False
            )

            if result.returncode == 0 and result.stdout.strip():
                return result.stdout
            elif result.returncode == 0:
                return None  # No differences
            else:
                # Migra failed, try alternative
                return self.compare_schemas_with_pg_dump(db1_url, db2_url)

        except FileNotFoundError:
            # Migra not installed, use pg_dump comparison
            return self.compare_schemas_with_pg_dump(db1_url, db2_url)

    def get_schema_dump(self, conn_url: str) -> str:
        """Get schema dump using psycopg to query information_schema."""
        schema_elements = []

        with psycopg.connect(conn_url) as conn:
            with conn.cursor() as cur:
                # Get all tables
                cur.execute("""
                    SELECT table_name,
                           string_agg(
                               column_name || ' ' ||
                               data_type ||
                               CASE WHEN is_nullable = 'NO' THEN ' NOT NULL' ELSE '' END,
                               ', ' ORDER BY ordinal_position
                           ) as columns
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                    GROUP BY table_name
                    ORDER BY table_name
                """)

                tables = cur.fetchall()
                for table_name, columns in tables:
                    schema_elements.append(f"TABLE {table_name}: {columns}")

                # Get indexes
                cur.execute("""
                    SELECT indexname, indexdef
                    FROM pg_indexes
                    WHERE schemaname = 'public'
                    ORDER BY indexname
                """)

                for index_name, index_def in cur.fetchall():
                    schema_elements.append(f"INDEX {index_name}: {index_def}")

                # Get constraints
                cur.execute("""
                    SELECT conname, pg_get_constraintdef(oid)
                    FROM pg_constraint
                    WHERE connamespace = 'public'::regnamespace
                    ORDER BY conname
                """)

                for constraint_name, constraint_def in cur.fetchall():
                    schema_elements.append(f"CONSTRAINT {constraint_name}: {constraint_def}")

        return "\n".join(schema_elements)

    def compare_schemas_with_pg_dump(self, db1_url: str, db2_url: str) -> Optional[str]:
        """Compare schemas using schema dumps."""
        try:
            dump1 = self.get_schema_dump(db1_url)
            dump2 = self.get_schema_dump(db2_url)

            if dump1 == dump2:
                return None

            # Try pg_dump if available for better diff
            try:
                result1 = subprocess.run(
                    ["pg_dump", "--schema-only", "--no-owner", "--no-privileges", db1_url],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                result2 = subprocess.run(
                    ["pg_dump", "--schema-only", "--no-owner", "--no-privileges", db2_url],
                    capture_output=True,
                    text=True,
                    check=True,
                )

                if result1.stdout != result2.stdout:
                    # Generate a basic diff message
                    return self.generate_manual_migration_instructions()
                return None

            except (subprocess.CalledProcessError, FileNotFoundError):
                # pg_dump not available, return manual instructions
                return self.generate_manual_migration_instructions()

        except Exception as e:
            print(f"Error comparing schemas: {e}")
            return self.generate_manual_migration_instructions()

    def generate_manual_migration_instructions(self) -> str:
        """Generate instructions for manual migration creation."""
        return """
-- Manual migration required
-- The system could not automatically generate the migration.
-- Please create the migration manually by comparing the schema changes.

-- Common changes that require manual migration:
-- 1. Table renames (ALTER TABLE old_name RENAME TO new_name)
-- 2. Column renames (ALTER TABLE table_name RENAME COLUMN old_col TO new_col)
-- 3. Complex type changes requiring data transformation
-- 4. Circular foreign key dependencies

-- Template:
BEGIN;

-- Your SQL changes here
-- Example: ALTER TABLE users ADD COLUMN email TEXT;

COMMIT;
"""

    def generate_migration(self, description: str, baseline_mode: str = "minimal") -> Optional[Path]:
        """
        Generate a new migration file based on schema differences.

        Args:
            description: Description of the migration
            baseline_mode: "minimal" (default) or "full" - controls baseline migration content
        """
        print("Generating migration...")

        # Check if migration system is initialized
        config_file = self.migrations_dir / "000_migration_start.conf"
        if not config_file.exists():
            # System is not initialized - this is not-in-use mode
            self._raise_migration_not_initialized_error(config_file)

        # Connect to main database
        with psycopg.connect(self.db_url) as main_conn:
            # Create two temporary databases
            temp_db1 = f"temp_migration_1_{os.getpid()}"
            temp_db2 = f"temp_migration_2_{os.getpid()}"

            temp_db1_url = self.create_temp_database(main_conn, temp_db1)
            temp_db2_url = self.create_temp_database(main_conn, temp_db2)

            try:
                # Check if this is the first migration (baseline)
                existing_migrations = sorted(self.migrations_dir.glob("*.sql"))
                is_baseline = len(existing_migrations) == 0

                if is_baseline and baseline_mode == "full":
                    # Generate full schema baseline
                    print("Generating full schema baseline migration...")
                    return self.generate_baseline_migration(description, full_schema=True)

                # Handle migrations setup
                self._handle_minimal_baseline_comparison(temp_db1_url, existing_migrations)

                if len(existing_migrations) > 1:
                    # Multiple migrations exist
                    print("Applying existing migrations to temporary database...")
                    self.apply_migrations_to_db(temp_db1_url)

                # Apply current schema to temp_db2
                print("Applying current schema to temporary database...")
                self.apply_current_schema_to_db(temp_db2_url)

                # Compare the two databases
                print("Comparing schemas...")
                migration_sql = self.compare_schemas(temp_db1_url, temp_db2_url)

                if not migration_sql:
                    print("No schema changes detected.")
                    return None

                # Create migration content and file
                migration_content, migration_file = self._create_migration_content_and_file(description, migration_sql)

                # Write migration file
                with open(migration_file, "w") as f:
                    f.write(migration_content)

                print(f"✅ Migration generated: {migration_file}")

                # Update baseline marker in schema file
                migration_name = migration_file.stem  # e.g., '003_description'

                # Check if this is the first migration (baseline) with minimal mode
                if is_baseline:
                    # First migration - inject the baseline marker
                    self.inject_baseline_marker(migration_name)
                else:
                    # Subsequent migration - update existing marker
                    self.update_baseline_marker(migration_name)

                # If migra wasn't available, provide additional instructions
                if "Manual migration required" in migration_sql:
                    print("\n⚠️  Auto-generation failed. Manual migration required.")
                    print("Please edit the generated file and add your SQL changes.")
                    print(f"File: {migration_file}")

                return migration_file

            finally:
                # Clean up temporary databases
                self.drop_temp_database(main_conn, temp_db1)
                self.drop_temp_database(main_conn, temp_db2)

    def generate_baseline_migration(self, description: str, full_schema: bool = False) -> Path:
        """Generate a baseline migration."""
        migration_name = "001_baseline"
        migration_file = self.migrations_dir / f"{migration_name}.sql"

        if full_schema:
            # Generate full schema dump for baseline
            print("Creating full schema baseline...")

            # Combine all schema files
            combined_schema = []
            schema_files = sorted(self.schema_dir.glob("*.sql"))

            for schema_file in schema_files:
                with open(schema_file, "r") as f:
                    combined_schema.append(f"-- From {schema_file.name}\n")
                    combined_schema.append(f.read())
                    combined_schema.append("\n")

            migration_content = f"""-- Migration: {migration_name}
-- Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
-- Description: {description}
-- Type: Full schema baseline

BEGIN;

-- Full schema baseline
{chr(10).join(combined_schema)}

-- Record migration
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('{migration_name}', '{description}', NOW())
ON CONFLICT (version) DO NOTHING;

COMMIT;
"""
        else:
            # Minimal baseline (current approach)
            migration_content = f"""-- Migration: {migration_name}
-- Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
-- Description: {description}

BEGIN;

-- This baseline migration establishes the migration system as applied to the current schema.
-- When the migration system is first introduced to an existing database,
-- this migration simply records that the current schema state is the baseline.

-- For development environments using reset mode, all schema elements are already
-- created by the schema files, so no additional DDL is needed here.

-- The main purpose of this migration is to establish the baseline in the
-- migration tracking system.

-- Record migration
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('{migration_name}', '{description}', NOW())
ON CONFLICT (version) DO NOTHING;

COMMIT;
"""

        # Write migration file
        with open(migration_file, "w") as f:
            f.write(migration_content)

        print(f"✅ Baseline migration generated: {migration_file}")

        # Inject baseline marker into schema file (for first migration)
        self.inject_baseline_marker(migration_name)

        return migration_file

    def validate_migration_file(self, migration_file: Path) -> bool:
        """Validate a migration file has required structure."""
        with open(migration_file, "r") as f:
            content = f.read()

        errors = []

        # Check for BEGIN/COMMIT
        if "BEGIN;" not in content:
            errors.append("Missing BEGIN; statement")
        if "COMMIT;" not in content:
            errors.append("Missing COMMIT; statement")

        # Check for migration tracking
        if "INSERT INTO schema_migrations" not in content:
            errors.append("Missing INSERT INTO schema_migrations statement")

        if errors:
            print(f"❌ Migration validation failed for {migration_file.name}:")
            for error in errors:
                print(f"  - {error}")
            return False

        return True


def _handle_validate_only(generator: MigrationGenerator) -> int:
    """Handle --validate-only command."""
    migrations = sorted(generator.migrations_dir.glob("*.sql"))
    all_valid = True
    for migration in migrations:
        if not generator.validate_migration_file(migration):
            all_valid = False

    if all_valid:
        print("✅ All migrations are valid")
        return 0
    else:
        return 1


def _handle_generate_migration(generator: MigrationGenerator, message: str, baseline_mode: str) -> int:
    """Handle migration generation."""
    migration_file = generator.generate_migration(message, baseline_mode=baseline_mode)
    if migration_file:
        # Validate the generated migration
        if generator.validate_migration_file(migration_file):
            print("✅ Migration is valid and ready to use")
            print("\nNext steps:")
            print(f"1. Review the migration: {migration_file}")
            print("2. Test locally: make migrate")
            print("3. Commit both schema and migration files")
            return 0
        else:
            print("\n⚠️  Please fix the validation errors before committing")
            return 1
    else:
        print("No migration needed - schema is up to date")
        return 0


def main():
    parser = argparse.ArgumentParser(description="Generate database migrations")
    parser.add_argument("--db-url", required=True, help="Database connection URL")
    parser.add_argument("--db-dir", default="db", help="Database directory (default: db)")
    parser.add_argument("--message", "-m", help="Migration description")
    parser.add_argument("--validate-only", action="store_true", help="Only validate, don't generate")
    parser.add_argument(
        "--baseline-mode",
        choices=["minimal", "full"],
        default="minimal",
        help="Baseline migration mode: minimal (default) or full schema dump",
    )

    args = parser.parse_args()

    db_dir = Path(args.db_dir)
    if not db_dir.exists():
        print(f"Error: Database directory {db_dir} does not exist")
        sys.exit(1)

    generator = MigrationGenerator(db_dir, args.db_url)

    if args.validate_only:
        exit_code = _handle_validate_only(generator)
    else:
        # Generate new migration
        if not args.message:
            print("Error: --message is required for generating migrations")
            sys.exit(1)

        exit_code = _handle_generate_migration(generator, args.message, args.baseline_mode)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
