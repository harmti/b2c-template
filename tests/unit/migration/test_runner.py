"""Unit tests for migration runner."""

# Add the scripts directory to path for imports
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import psycopg
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "scripts"))

from migration.runner import MigrationRunner


class TestMigrationRunner:
    """Test migration runner functionality."""

    @pytest.fixture
    def temp_db_dir(self):
        """Create a temporary database directory structure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_dir = Path(tmpdir) / "db"
            db_dir.mkdir()
            (db_dir / "schema").mkdir()
            (db_dir / "migrations").mkdir()
            (db_dir / "func").mkdir()
            (db_dir / "generated").mkdir()
            yield db_dir

    @pytest.fixture
    def runner(self, temp_db_dir):
        """Create a migration runner instance."""
        return MigrationRunner(db_dir=temp_db_dir, db_url="postgresql://user:pass@localhost:5432/testdb")

    @patch("psycopg.connect")
    def test_get_applied_migrations_empty(self, mock_connect, runner):
        """Test getting applied migrations when table doesn't exist."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_connect.return_value.__enter__.return_value = mock_conn
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
        mock_cursor.execute.side_effect = psycopg.errors.UndefinedTable("relation schema_migrations does not exist")

        result = runner.get_applied_migrations()
        assert result == set()

    @patch("psycopg.connect")
    def test_get_applied_migrations_with_data(self, mock_connect, runner):
        """Test getting applied migrations with existing data."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_connect.return_value.__enter__.return_value = mock_conn
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
        mock_cursor.fetchall.return_value = [("001_baseline",), ("002_add_users",), ("003_add_projects",)]

        result = runner.get_applied_migrations()
        assert result == {"001_baseline", "002_add_users", "003_add_projects"}

    def test_get_pending_migrations_none_applied(self, runner, temp_db_dir):
        """Test getting pending migrations when none are applied."""
        # Create migration files
        migrations_dir = temp_db_dir / "migrations"
        (migrations_dir / "001_baseline.sql").touch()
        (migrations_dir / "002_add_users.sql").touch()

        with patch.object(runner, "get_applied_migrations", return_value=set()):
            pending = runner.get_pending_migrations()

            assert len(pending) == 2
            assert pending[0].name == "001_baseline.sql"
            assert pending[1].name == "002_add_users.sql"

    def test_get_pending_migrations_some_applied(self, runner, temp_db_dir):
        """Test getting pending migrations when some are applied."""
        # Create migration files
        migrations_dir = temp_db_dir / "migrations"
        (migrations_dir / "001_baseline.sql").touch()
        (migrations_dir / "002_add_users.sql").touch()
        (migrations_dir / "003_add_projects.sql").touch()

        with patch.object(runner, "get_applied_migrations", return_value={"001_baseline", "002_add_users"}):
            pending = runner.get_pending_migrations()

            assert len(pending) == 1
            assert pending[0].name == "003_add_projects.sql"

    def test_get_pending_migrations_all_applied(self, runner, temp_db_dir):
        """Test getting pending migrations when all are applied."""
        # Create migration files
        migrations_dir = temp_db_dir / "migrations"
        (migrations_dir / "001_baseline.sql").touch()
        (migrations_dir / "002_add_users.sql").touch()

        with patch.object(runner, "get_applied_migrations", return_value={"001_baseline", "002_add_users"}):
            pending = runner.get_pending_migrations()

            assert len(pending) == 0

    @patch("psycopg.connect")
    def test_apply_migration_success(self, mock_connect, runner, temp_db_dir):
        """Test applying a single migration successfully."""
        migration_file = temp_db_dir / "migrations" / "001_test.sql"
        migration_file.write_text("""
BEGIN;
CREATE TABLE test (id INT);
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('001_test', 'test', NOW());
COMMIT;
        """)

        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_connect.return_value.__enter__.return_value = mock_conn
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

        result = runner.apply_migration(migration_file)

        assert result is True
        mock_cursor.execute.assert_called()

    @patch("psycopg.connect")
    def test_apply_migration_failure(self, mock_connect, runner, temp_db_dir):
        """Test handling migration application failure."""
        migration_file = temp_db_dir / "migrations" / "001_test.sql"
        migration_file.write_text("INVALID SQL;")

        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_connect.return_value.__enter__.return_value = mock_conn
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
        mock_cursor.execute.side_effect = psycopg.errors.SyntaxError("syntax error")

        result = runner.apply_migration(migration_file)

        assert result is False

    @patch("psycopg.connect")
    @patch("subprocess.run")  # For make commands
    def test_deploy_functions(self, mock_subprocess, mock_connect, runner, temp_db_dir):
        """Test deploying database functions."""
        # Create function files
        func_dir = temp_db_dir / "func"
        (func_dir / "001_users.sql").write_text("""
CREATE OR REPLACE FUNCTION get_user(p_id UUID)
RETURNS users AS $$
BEGIN
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;
        """)

        # Create generated funcs file
        funcs_content = (
            "CREATE OR REPLACE FUNCTION get_user(p_id UUID) RETURNS users AS "
            "$$ BEGIN RETURN NULL; END; $$ LANGUAGE plpgsql;"
        )
        (temp_db_dir / "generated" / "funcs.sql").write_text(funcs_content)

        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_connect.return_value.__enter__.return_value = mock_conn
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

        mock_subprocess.return_value = MagicMock(returncode=0)

        result = runner.deploy_functions()

        # Should have executed functions SQL
        assert result is True
        assert mock_cursor.execute.called

    @patch("subprocess.run")
    def test_regenerate_python_api(self, mock_run, runner):
        """Test regenerating Python API after migrations."""
        mock_run.return_value = MagicMock(returncode=0)

        runner.regenerate_python_api()

        mock_run.assert_called_once()
        call_args = mock_run.call_args[0][0]
        assert "make" in call_args
        assert "generate-dbapi" in call_args

    def test_run_incremental_mode(self, runner, temp_db_dir):
        """Test running migrations in incremental mode."""
        # Create a pending migration
        migrations_dir = temp_db_dir / "migrations"
        (migrations_dir / "001_test.sql").write_text("""
BEGIN;
CREATE TABLE test (id INT);
COMMIT;
        """)

        with patch.object(runner, "get_applied_migrations", return_value=set()):
            with patch.object(runner, "apply_migration", return_value=True):
                with patch.object(runner, "deploy_functions", return_value=True):
                    with patch.object(runner, "regenerate_python_api", return_value=True):
                        result = runner.run_migrations()

                        # Verify the sequence
                        assert result is True
                        runner.apply_migration.assert_called_once()
                        runner.deploy_functions.assert_called_once()
                        runner.regenerate_python_api.assert_called_once()

    def test_status_display(self, runner, temp_db_dir, capsys):
        """Test migration status display."""
        # Create migrations
        migrations_dir = temp_db_dir / "migrations"
        (migrations_dir / "001_baseline.sql").touch()
        (migrations_dir / "002_add_users.sql").touch()
        (migrations_dir / "003_add_projects.sql").touch()

        with patch.object(runner, "get_applied_migrations", return_value={"001_baseline", "002_add_users"}):
            runner.show_status()

            captured = capsys.readouterr()
            assert "Applied migrations (2):" in captured.out
            assert "001_baseline" in captured.out
            assert "002_add_users" in captured.out
            assert "Pending migrations (1):" in captured.out
            assert "003_add_projects" in captured.out


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
