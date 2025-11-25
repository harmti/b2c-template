"""Unit tests for migration generator."""

# Add the scripts directory to path for imports
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "scripts"))

from migration.generator import MigrationGenerator


class TestMigrationGenerator:
    """Test migration generator functionality."""

    @pytest.fixture
    def temp_db_dir(self):
        """Create a temporary database directory structure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_dir = Path(tmpdir) / "db"
            db_dir.mkdir()
            (db_dir / "schema").mkdir()
            (db_dir / "migrations").mkdir()
            (db_dir / "generated").mkdir()
            yield db_dir

    @pytest.fixture
    def generator(self, temp_db_dir):
        """Create a migration generator instance."""
        return MigrationGenerator(db_dir=temp_db_dir, db_url="postgresql://user:pass@localhost:5432/testdb")

    def test_get_next_migration_number_empty(self, generator):
        """Test getting next number when no migrations exist."""
        assert generator.get_next_migration_number() == "001"

    def test_get_next_migration_number_with_existing(self, generator, temp_db_dir):
        """Test getting next number with existing migrations."""
        # Create some existing migration files
        migrations_dir = temp_db_dir / "migrations"
        (migrations_dir / "001_initial.sql").touch()
        (migrations_dir / "002_add_users.sql").touch()
        (migrations_dir / "003_add_projects.sql").touch()

        assert generator.get_next_migration_number() == "004"

    def test_get_next_migration_number_with_gap(self, generator, temp_db_dir):
        """Test getting next number when there's a gap in numbering."""
        migrations_dir = temp_db_dir / "migrations"
        (migrations_dir / "001_initial.sql").touch()
        (migrations_dir / "003_add_projects.sql").touch()  # Gap at 002

        assert generator.get_next_migration_number() == "004"

    def test_validate_migration_file_valid(self, generator, temp_db_dir):
        """Test validation of a valid migration file."""
        migration_file = temp_db_dir / "migrations" / "001_test.sql"
        migration_file.write_text("""
BEGIN;

ALTER TABLE users ADD COLUMN email TEXT;

INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('001_test', 'test migration', NOW());

COMMIT;
        """)

        assert generator.validate_migration_file(migration_file) is True

    def test_validate_migration_file_missing_begin(self, generator, temp_db_dir):
        """Test validation fails when BEGIN is missing."""
        migration_file = temp_db_dir / "migrations" / "001_test.sql"
        migration_file.write_text("""
ALTER TABLE users ADD COLUMN email TEXT;

INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('001_test', 'test migration', NOW());

COMMIT;
        """)

        assert generator.validate_migration_file(migration_file) is False

    def test_validate_migration_file_missing_commit(self, generator, temp_db_dir):
        """Test validation fails when COMMIT is missing."""
        migration_file = temp_db_dir / "migrations" / "001_test.sql"
        migration_file.write_text("""
BEGIN;

ALTER TABLE users ADD COLUMN email TEXT;

INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('001_test', 'test migration', NOW());
        """)

        assert generator.validate_migration_file(migration_file) is False

    def test_validate_migration_file_missing_insert(self, generator, temp_db_dir):
        """Test validation fails when schema_migrations INSERT is missing."""
        migration_file = temp_db_dir / "migrations" / "001_test.sql"
        migration_file.write_text("""
BEGIN;

ALTER TABLE users ADD COLUMN email TEXT;

COMMIT;
        """)

        assert generator.validate_migration_file(migration_file) is False

    @patch("migration.generator.psycopg.connect")
    def test_create_temp_database(self, mock_connect, generator):
        """Test temporary database creation."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
        mock_cursor.fetchone.return_value = None  # Database doesn't exist

        temp_url = generator.create_temp_database(mock_conn, "temp_test_db")

        # Verify database creation was attempted
        assert mock_cursor.execute.called
        assert "temp_test_db" in temp_url

    @patch("migration.generator.psycopg.connect")
    def test_drop_temp_database(self, mock_connect, generator):
        """Test temporary database cleanup."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

        generator.drop_temp_database(mock_conn, "temp_test_db")

        # Verify cleanup was attempted
        assert mock_cursor.execute.called
        # Should terminate connections and drop database
        assert mock_cursor.execute.call_count >= 2

    def test_generate_baseline_migration_minimal(self, generator, temp_db_dir):
        """Test generating minimal baseline migration."""
        migration_file = generator.generate_baseline_migration(description="Initial baseline", full_schema=False)

        assert migration_file.exists()
        assert migration_file.name == "001_baseline.sql"

        content = migration_file.read_text()
        assert "BEGIN;" in content
        assert "COMMIT;" in content
        assert "INSERT INTO schema_migrations" in content
        assert "Initial baseline" in content
        assert "This baseline migration establishes" in content

    def test_generate_baseline_migration_full(self, generator, temp_db_dir):
        """Test generating full schema baseline migration."""
        # Create some schema files
        schema_dir = temp_db_dir / "schema"
        (schema_dir / "001_users.sql").write_text("""
CREATE TABLE users (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL
);
        """)
        (schema_dir / "002_projects.sql").write_text("""
CREATE TABLE projects (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL
);
        """)

        migration_file = generator.generate_baseline_migration(description="Full baseline", full_schema=True)

        assert migration_file.exists()
        content = migration_file.read_text()

        # Check that schema files were included
        assert "CREATE TABLE users" in content
        assert "CREATE TABLE projects" in content
        assert "-- From 001_users.sql" in content
        assert "-- From 002_projects.sql" in content
        assert "Type: Full schema baseline" in content

    @patch("migration.generator.subprocess.run")
    def test_compare_schemas_with_migra(self, mock_run, generator):
        """Test schema comparison when migra is available."""
        mock_run.return_value = MagicMock(returncode=0, stdout="ALTER TABLE users ADD COLUMN email TEXT;")

        result = generator.compare_schemas("db1_url", "db2_url")

        assert result == "ALTER TABLE users ADD COLUMN email TEXT;"
        mock_run.assert_called_once_with(
            ["migra", "--unsafe", "db1_url", "db2_url"], capture_output=True, text=True, check=False
        )

    @patch("migration.generator.subprocess.run")
    def test_compare_schemas_without_migra(self, mock_run, generator):
        """Test schema comparison fallback when migra is not available."""
        mock_run.side_effect = FileNotFoundError("migra not found")

        with patch.object(generator, "get_schema_dump") as mock_dump:
            mock_dump.side_effect = ["schema1", "schema2"]  # Different schemas

            result = generator.compare_schemas("db1_url", "db2_url")

            assert "Manual migration required" in result

    @patch("migration.generator.psycopg.connect")
    def test_apply_migrations_to_db(self, mock_connect, generator, temp_db_dir):
        """Test applying migrations to a database."""
        # Create a test migration
        migrations_dir = temp_db_dir / "migrations"
        migration_file = migrations_dir / "001_test.sql"
        migration_file.write_text("""
BEGIN;
CREATE TABLE test_table (id INT);
COMMIT;
        """)

        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_connect.return_value.__enter__.return_value = mock_conn
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

        applied = generator.apply_migrations_to_db("test_db_url")

        assert applied == ["001_test.sql"]
        assert mock_cursor.execute.called
        assert mock_conn.commit.called

    @patch("migration.generator.psycopg.connect")
    def test_apply_current_schema_to_db(self, mock_connect, generator, temp_db_dir):
        """Test applying current schema files to a database."""
        # Create schema files
        schema_dir = temp_db_dir / "schema"
        (schema_dir / "001_users.sql").write_text("CREATE TABLE users (id UUID);")

        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_connect.return_value.__enter__.return_value = mock_conn
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

        generator.apply_current_schema_to_db("test_db_url")

        assert mock_cursor.execute.called
        assert mock_conn.commit.called

        # Check that schema file content was included
        call_args = mock_cursor.execute.call_args[0][0]
        assert "CREATE TABLE users" in call_args
        assert "-- From 001_users.sql" in call_args


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
