#!/usr/bin/env python3
"""
Migration generator for database schema changes.
Compares current schema with applied migrations to generate new migration files.
"""

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional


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

    def create_temp_database(self) -> str:
        """Create a temporary database for migration testing."""
        temp_db = f"temp_migration_{os.getpid()}"
        try:
            # Create temporary database
            subprocess.run(
                ["psql", self.db_url, "-c", f"CREATE DATABASE {temp_db};"], check=True, capture_output=True, text=True
            )
            # Parse connection URL and replace database name
            if "?" in self.db_url:
                base_url, params = self.db_url.rsplit("?", 1)
                temp_url = base_url.rsplit("/", 1)[0] + f"/{temp_db}?{params}"
            else:
                temp_url = self.db_url.rsplit("/", 1)[0] + f"/{temp_db}"
            return temp_url
        except subprocess.CalledProcessError as e:
            print(f"Error creating temporary database: {e}")
            sys.exit(1)

    def drop_temp_database(self, temp_db_url: str):
        """Drop the temporary database."""
        temp_db = temp_db_url.rsplit("/", 1)[1].split("?")[0]
        try:
            subprocess.run(
                ["psql", self.db_url, "-c", f"DROP DATABASE IF EXISTS {temp_db};"],
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError:
            # Ignore errors when dropping temp database
            pass

    def apply_migrations_to_temp_db(self, temp_db_url: str) -> List[str]:
        """Apply all existing migrations to temporary database."""
        applied = []

        # Get all migration files in order
        migrations = sorted(self.migrations_dir.glob("*.sql"))

        for migration_file in migrations:
            print(f"  Applying migration: {migration_file.name}")
            try:
                with open(migration_file, "r") as f:
                    sql = f.read()

                subprocess.run(
                    ["psql", temp_db_url, "-v", "ON_ERROR_STOP=1"],
                    input=sql,
                    check=True,
                    capture_output=True,
                    text=True,
                )
                applied.append(migration_file.name)
            except subprocess.CalledProcessError as e:
                print(f"Error applying migration {migration_file.name}: {e.stderr}")
                raise

        return applied

    def apply_current_schema_to_temp_db(self, temp_db_url: str):
        """Apply current schema files to a temporary database."""
        # Combine all schema files
        combined_schema = []
        schema_files = sorted(self.schema_dir.glob("*.sql"))

        for schema_file in schema_files:
            with open(schema_file, "r") as f:
                combined_schema.append(f"-- From {schema_file.name}\n")
                combined_schema.append(f.read())
                combined_schema.append("\n")

        # Apply to temp database
        try:
            subprocess.run(
                ["psql", temp_db_url, "-v", "ON_ERROR_STOP=1"],
                input="\n".join(combined_schema),
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as e:
            print(f"Error applying current schema: {e.stderr}")
            raise

    def compare_schemas(self, db1_url: str, db2_url: str) -> Optional[str]:
        """Compare two database schemas using migra."""
        try:
            # Try to use migra if available
            result = subprocess.run(
                ["migra", "--unsafe", db1_url, db2_url], capture_output=True, text=True, check=False
            )

            if result.stdout.strip():
                return result.stdout
            return None

        except FileNotFoundError:
            # Migra not installed, use pg_dump comparison
            return self.compare_schemas_with_pg_dump(db1_url, db2_url)

    def compare_schemas_with_pg_dump(self, db1_url: str, db2_url: str) -> Optional[str]:
        """Compare schemas using pg_dump when migra is not available."""
        try:
            # Dump schema from both databases
            dump1 = subprocess.run(
                ["pg_dump", "--schema-only", "--no-owner", "--no-privileges", db1_url],
                capture_output=True,
                text=True,
                check=True,
            ).stdout

            dump2 = subprocess.run(
                ["pg_dump", "--schema-only", "--no-owner", "--no-privileges", db2_url],
                capture_output=True,
                text=True,
                check=True,
            ).stdout

            if dump1 == dump2:
                return None

            # Create a basic diff message
            # This is a simple implementation - in production, you'd want better diffing
            return self.generate_manual_migration_instructions()

        except subprocess.CalledProcessError as e:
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

    def generate_migration(self, description: str) -> Optional[Path]:
        """Generate a new migration file based on schema differences."""
        print("Generating migration...")

        # Create two temporary databases
        temp_db1_url = self.create_temp_database()
        temp_db2_url = self.create_temp_database()

        try:
            # Apply existing migrations to temp_db1
            print("Applying existing migrations to temporary database...")
            self.apply_migrations_to_temp_db(temp_db1_url)

            # Apply current schema to temp_db2
            print("Applying current schema to temporary database...")
            self.apply_current_schema_to_temp_db(temp_db2_url)

            # Compare the two databases
            print("Comparing schemas...")
            migration_sql = self.compare_schemas(temp_db1_url, temp_db2_url)

            if not migration_sql:
                print("No schema changes detected.")
                return None

            # Generate migration file
            next_number = self.get_next_migration_number()
            safe_description = description.lower().replace(" ", "_").replace("-", "_")
            safe_description = "".join(c for c in safe_description if c.isalnum() or c == "_")
            migration_name = f"{next_number}_{safe_description}"
            migration_file = self.migrations_dir / f"{migration_name}.sql"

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

            # Write migration file
            with open(migration_file, "w") as f:
                f.write(migration_content)

            print(f"✅ Migration generated: {migration_file}")

            # If migra wasn't available, provide additional instructions
            if "Manual migration required" in migration_sql:
                print("\n⚠️  Auto-generation failed. Manual migration required.")
                print("Please edit the generated file and add your SQL changes.")
                print(f"File: {migration_file}")

            return migration_file

        finally:
            # Clean up temporary databases
            self.drop_temp_database(temp_db1_url)
            self.drop_temp_database(temp_db2_url)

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


def main():
    parser = argparse.ArgumentParser(description="Generate database migrations")
    parser.add_argument("--db-url", required=True, help="Database connection URL")
    parser.add_argument("--db-dir", default="db", help="Database directory (default: db)")
    parser.add_argument("--message", "-m", required=True, help="Migration description")
    parser.add_argument("--validate-only", action="store_true", help="Only validate, don't generate")

    args = parser.parse_args()

    db_dir = Path(args.db_dir)
    if not db_dir.exists():
        print(f"Error: Database directory {db_dir} does not exist")
        sys.exit(1)

    generator = MigrationGenerator(db_dir, args.db_url)

    if args.validate_only:
        # Validate all migration files
        migrations = sorted(generator.migrations_dir.glob("*.sql"))
        all_valid = True
        for migration in migrations:
            if not generator.validate_migration_file(migration):
                all_valid = False

        if all_valid:
            print("✅ All migrations are valid")
            sys.exit(0)
        else:
            sys.exit(1)
    else:
        # Generate new migration
        migration_file = generator.generate_migration(args.message)
        if migration_file:
            # Validate the generated migration
            if generator.validate_migration_file(migration_file):
                print("✅ Migration is valid and ready to use")
                print("\nNext steps:")
                print(f"1. Review the migration: {migration_file}")
                print("2. Test locally: make migrate")
                print("3. Commit both schema and migration files")
            else:
                print("\n⚠️  Please fix the validation errors before committing")
                sys.exit(1)
        else:
            print("No migration needed - schema is up to date")


if __name__ == "__main__":
    main()
