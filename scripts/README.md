# Scripts Directory

This directory contains utility scripts for the Arqe project.

## Seed Data System (`seed_data/`)

The seed data system generates realistic test data for development, testing, and demo purposes.

### Quick Start

```bash
# Basic development environment
python -m scripts.seed_data development

# Minimal data for unit tests
python -m scripts.seed_data minimal

# Performance testing with large dataset
python -m scripts.seed_data performance --months-history 24

# Clear existing data and reseed
python -m scripts.seed_data development --clear-first
```

### Available Scenarios

- **minimal**: Basic structure for unit tests (test users, 3 months data)
- **development**: Rich development environment (multiple users, 13 months data)
- **performance**: Large datasets for performance testing (many users, 24 months data)
- **demo**: Clean, story-driven data for demonstrations (demo users, 12 months data)

### Features

- 👥 **User-Centric**: Multiple test users with realistic data
- 🔧 **Configurable**: Flexible data volume settings
- 🎯 **Template-Ready**: Generic seed data for B2C SaaS applications

### Makefile Integration

The seed data system is integrated with the project's Makefile:

```bash
make seed-dev-data      # Development scenario
make seed-minimal       # Minimal scenario
make seed-demo          # Demo scenario
make clear-dev-data     # Clear existing data
```

See the [seed_data README](seed_data/README.md) for detailed documentation.
