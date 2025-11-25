"""
Arqe REST API service
"""

# Ensure project root is in the Python path
import sys
from pathlib import Path

# Add the project root to Python path if needed
project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# This enables module imports to find the db_api package
# Example: from db_api.dbapi import User
