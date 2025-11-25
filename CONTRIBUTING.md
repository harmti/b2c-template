# Contributing to Arqe

Thank you for your interest in contributing to the Arqe project! This guide covers the essential practices and workflows for contributors.

## Development Setup

See the [main README](./README.md#setup) for complete setup instructions.

```bash
# Quick start
make setup-dev-full
```

## Code Standards

### General Principles

- **Simple and Direct**: Avoid over-engineering. Simple solutions are preferred.
- **Delete Legacy Code**: Remove unused code immediately. Use `git rm` to preserve history.
- **Focus on Current State**: No "TODO: Phase 2" comments. Document what is, not what might be.

### Python Standards

- Use `ruff` for formatting and linting
- Follow type hints for all public functions
- No direct SQL in Python - use generated `db_api` functions only

### Database Standards

- **NO direct SQL in application code** - Use SQL functions only
- SQL functions define the API boundary
- See [Database README](./db/README.md) for detailed conventions

## Database Schema Changes

When modifying database schema, follow this workflow carefully:

### 1. Never Use ALTER TABLE in Schema Files

**❌ Wrong:**
```sql
-- db/schema/200_users.sql
CREATE TABLE users (...);

-- Later adding:
ALTER TABLE users ADD COLUMN email TEXT;  -- DON'T DO THIS
```

**✅ Correct:**
```sql
-- db/schema/200_users.sql
CREATE TABLE users (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT,  -- Add directly to CREATE TABLE
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

### 2. Schema Change Workflow

1. **Edit schema file directly**:
   ```bash
   vim db/schema/200_users.sql
   # Add your column to the CREATE TABLE statement
   ```

2. **Generate migration**:
   ```bash
   make migration-generate MSG="add email to users table"
   ```
   This creates: `db/migrations/002_add_email_to_users_a3f4b2.sql`

3. **Validate consistency**:
   ```bash
   make migration-check
   ```

4. **Test locally**:
   ```bash
   make db-reset-dev  # Applies schema directly
   # Or test migration:
   make migrate
   ```

5. **Commit BOTH files**:
   ```bash
   git add db/schema/200_users.sql db/migrations/002_*.sql
   git commit -m "db: Add email field to users table"
   ```

### 3. Important Migration Rules

- **Never edit** migration files after creation (checksums will fail)
- **Always generate** a migration after schema changes
- **Include both** schema and migration files in your PR
- **Test migrations** on a fresh database before committing

### 4. Migration Commands Reference

| Command | When to Use |
|---------|------------|
| `make migration-generate MSG="..."` | After modifying schema files |
| `make migration-check` | Before committing (verify consistency) |
| `make migration-lint` | Check for dangerous patterns |
| `make db-reset-dev` | Reset dev database from schema files |

## Testing Requirements

### Before Submitting PR

Run the appropriate tests for your changes:

```bash
# For database changes
make test-unit-db
make test-integration-rest

# For REST API changes
make lint-rest
make test-unit-rest
make test-integration-rest

# For frontend changes
make lint-portal
make test-unit-portal
```

### Writing Tests

- **Unit tests**: Mock external dependencies, test business logic
- **Integration tests**: Use real database, mock external APIs
- **System tests**: Full deployment testing

See test READMEs in `tests/` directories for detailed guidelines.

## Pull Request Process

### 1. Before Creating PR

- [ ] All tests pass locally
- [ ] Code is formatted (`make format`)
- [ ] Linting passes (`make lint`)
- [ ] Database migrations generated (if schema changed)
- [ ] Documentation updated (if needed)

### 2. PR Description Template

```markdown
## Summary
Brief description of changes

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Database schema change
- [ ] Documentation update

## Testing
- [ ] Unit tests pass
- [ ] Integration tests pass
- [ ] Manually tested

## Database Changes
- [ ] Schema files updated
- [ ] Migration generated
- [ ] Migration validated (`make migration-check`)

## Checklist
- [ ] Code follows project standards
- [ ] Self-review completed
- [ ] Documentation updated
```

### 3. Review Process

- PRs require at least one approval
- CI must pass (tests, linting, migration validation)
- Address review feedback promptly
- Squash commits when merging

## Commit Message Format

Use clear, descriptive commit messages:

```
<component>: <description>

[optional body]

[optional footer]
```

Examples:
```
db: Add email field to users table

rest: Implement user email verification endpoint

docs: Update deployment guide with migration procedures
```

Components:
- `db`: Database schema or functions
- `rest`: REST API service
- `portal`: Frontend application (future)
- `docs`: Documentation
- `tests`: Test files
- `build`: Build system, dependencies

## Common Pitfalls to Avoid

### Database

1. **Editing migration files** - Never modify after creation
2. **Using ALTER TABLE in schema files** - Modify CREATE TABLE instead
3. **Forgetting to generate migrations** - Always generate after schema changes
4. **Direct SQL in Python** - Use db_api functions only

### Code

1. **Not deleting unused code** - Remove immediately
2. **Complex abstractions** - Keep it simple
3. **Missing type hints** - Add for all public functions
4. **Cross-service imports** - Maintain service boundaries

### Testing

1. **Mocking database in unit tests** - Use integration tests for DB
2. **Not running lint before tests** - Many tests require clean lint
3. **Testing without fresh database** - Use `make db-reset-dev`

## Getting Help

- Check existing documentation first
- Search issues for similar problems
- Ask in development chat/channel
- Create an issue for bugs or unclear documentation

## License

By contributing, you agree that your contributions will be licensed under the same license as the project.
