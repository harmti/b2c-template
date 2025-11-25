#!/bin/bash

# Script to set up pre-commit hooks for the REST API project

echo "Setting up pre-commit hooks for REST API project..."

# Make sure we're in the rest directory
cd "$(dirname "$0")/.." || exit

# Check if pre-commit is installed in the virtual environment
if ! command -v pre-commit &> /dev/null; then
    echo "Installing pre-commit..."
    uv pip install pre-commit
fi

# Install the pre-commit hooks
echo "Installing git hooks..."
pre-commit install

echo "Pre-commit hooks have been set up successfully!"
echo "These hooks will run automatically on commit, but you can also run them manually:"
echo "  - Run on all files: pre-commit run --all-files"
echo "  - Run a specific hook: pre-commit run ruff --all-files"
