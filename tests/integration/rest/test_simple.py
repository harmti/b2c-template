import os
import sys

import pytest

# Add the packages/db_api directory to PYTHONPATH
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../"))
packages_dir = os.path.join(project_root, "packages/db_api")

sys.path.insert(0, project_root)
sys.path.insert(0, packages_dir)

import db_api  # noqa: F401


def test_import_db_api():
    """Test that db_api can be imported without errors."""
    try:
        # db_api is already imported at the top
        assert db_api is not None
    except ImportError:
        pytest.fail("db_api package could not be imported")
