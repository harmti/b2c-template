# Database Migrations

## Quick Start

**Initialize:** `make migration-init` (creates migration infrastructure, requires clean git state)
**Generate:** `make migration-generate MSG="description"` (after schema changes)

Initialization creates:
- Migration config tracking baseline commit
- `db/schema/100_schema_migrations.sql` (tracking tables)
- `db/func/100_migration_status.sql` (helper functions)

Trying to generate migrations before initialization shows helpful guidance.

## Directory Structure

```
db/migrations/
├── 000_migration_start.conf   # Configuration file (not a migration)
├── 001_baseline.sql           # Initial baseline migration
├── 002_*.sql                  # Incremental migrations
└── README.md                  # This file
```

## Files

### Configuration

**`000_migration_start.conf`**
- Tracks the git commit where the migration system was introduced
- Used by migration tools to determine baseline schema state
- DO NOT EDIT unless updating migration system itself

### Migration Files

Each migration file follows this naming pattern:
```
NNN_description_CHECKSUM.sql
```

- **NNN**: Three-digit sequential number (001, 002, 003...)
- **description**: Lowercase description with underscores
- **CHECKSUM**: Last 6 characters of SHA256 hash (integrity verification)

Example: `002_add_user_email_a3f4b2.sql`

## Migration Types

**Minimal Baseline:** Records current schema state in `schema_migrations` (development)
**Full Baseline:** Contains complete CREATE statements (production)
**Schema Changes:** ALTER statements with checksum integrity

## Baseline Tracking

The baseline marker tracks which migration is "baked into" schema files:
```sql
INSERT INTO schema_migrations (version, description, applied_at)
VALUES ('000_SCHEMA_BASELINE', '002_last_migration', NOW())
ON CONFLICT (version) DO UPDATE SET description = EXCLUDED.description;
```

**Created:** First `migration-generate` injects marker into `db/schema/100_schema_migrations.sql`
**Updated:** Subsequent migrations update marker to latest version
**Purpose:** After `db-reset-dev`, only migrations after baseline show as pending
**Validated:** `migration-check` ensures baseline = last migration file
**SQL helpers:** `get_baseline_version()`, `is_migration_pending()` encapsulate logic

## Rules

**Never edit migration files after creation** (checksums prevent tampering)
**Create new migrations for fixes** (forward-only system)
**Use transactions** (BEGIN/COMMIT required)

## Notes

**Long migrations:** Add time warnings in comments
**Breaking changes:** Document in migration header
**Large indexes:** Use `CREATE INDEX CONCURRENTLY` (outside transactions)
**Validation:** `make migration-check` ensures schema consistency (runs automatically in pre-commit & CI)

## Troubleshooting

**Checksum mismatch:** Create new migration (don't edit existing)
**Manual application:** `psql $DATABASE_URL < migration_file.sql`
**Baseline mismatch:** `migration-check` fails if baseline marker doesn't match last migration - re-run generator or manually update `db/schema/100_schema_migrations.sql`
