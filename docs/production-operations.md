# Production Operations Guide

This guide covers ongoing operations for the production environment after initial setup. For first-time setup, see [Production Setup](./production-setup.md).

## Quick Reference

### Production Database Access

```bash
# Start Cloud SQL Proxy (required for all database operations)
make sql-proxy-production-start

# Connect to production database (interactive psql)
make psql-production

# Run a single query
make psql-production-query QUERY="SELECT version();"

# Stop proxy when done
make sql-proxy-production-stop

# Check proxy status
make sql-proxy-production-status
```

### Deployment

```bash
# Deploy production release (see below for version strategy)
make deploy-production-patch  # Bug fixes (1.0.0 → 1.0.1)
make deploy-production-minor  # Features (1.0.0 → 1.1.0)
make deploy-production-major  # Breaking (1.0.0 → 2.0.0)

# Check current version
make production-version

# See changes since last release
make production-changelog

# Compare staging vs production
make production-compare
```

## Database Operations

### Connecting to Production Database

**Never store production credentials in `.env`**. All production targets automatically fetch credentials from Secret Manager.

**Prerequisites:**
1. GCP authentication: `gcloud auth application-default login`
2. Production proxy running: `make sql-proxy-production-start`

**Interactive Access:**

```bash
# Connect to production psql
make psql-production
```

You'll see:
```
🔐 Fetching production credentials from Secret Manager...

⚠️  PRODUCTION DATABASE
Connected to: production-cloudsql via localhost:5434

arqedb=>
```

**Single Query:**

```bash
# Read-only query (recommended)
make psql-production-query QUERY="SELECT COUNT(*) FROM users;"

# Check table sizes
make psql-production-query QUERY="
  SELECT
    table_name,
    pg_size_pretty(pg_total_relation_size(quote_ident(table_name))) as size
  FROM information_schema.tables
  WHERE table_schema = 'public'
  ORDER BY pg_total_relation_size(quote_ident(table_name)) DESC
  LIMIT 10;
"
```

### Read-Only Queries (Recommended)

For safety, use read-only queries when possible:

```bash
# User statistics
make psql-production-query QUERY="
  SELECT
    COUNT(*) as total_users,
    COUNT(CASE WHEN email_verified THEN 1 END) as verified_users
  FROM users;
"

# User activity statistics
make psql-production-query QUERY="
  SELECT
    COUNT(*) as total_users,
    COUNT(CASE WHEN created_at > NOW() - INTERVAL '30 days' THEN 1 END) as new_this_month
  FROM users;
"

# Consumption data volume
make psql-production-query QUERY="
  SELECT
    DATE_TRUNC('month', timestamp) as month,
    COUNT(*) as data_points
  FROM consumption_data
  GROUP BY month
  ORDER BY month DESC
  LIMIT 12;
"
```

### Database Migrations

For schema updates after initial setup, use the migration system:

```bash
# 1. Generate migration locally (after schema changes)
make migration-generate MSG="add new feature"

# 2. Test on staging
make migrate-staging

# 3. Deploy to production (part of release process)
# Migrations run automatically during `make deploy-production-*`
```

**Note:** Database migrations are applied automatically during production deployments. The Cloud Run services will run migrations on startup.

### Backup and Recovery

**Automated Backups:**
- Cloud SQL automatically creates daily backups
- Retention: 7 days by default
- Point-in-time recovery available

**List Backups:**

```bash
gcloud sql backups list --instance=production-cloudsql
```

**Restore from Backup:**

```bash
# List backups to find backup ID
gcloud sql backups list --instance=production-cloudsql

# Restore (DANGEROUS - creates new instance recommended)
gcloud sql backups restore BACKUP_ID \
  --backup-instance=production-cloudsql \
  --backup-project=ethereal-anvil-459212-h3
```

**Point-in-Time Recovery:**

```bash
# Restore to specific timestamp
gcloud sql instances clone production-cloudsql production-cloudsql-clone \
  --point-in-time='2025-10-07T12:00:00Z'
```

## Monitoring and Debugging

### Check Production Services

```bash
# List all production Cloud Run services
gcloud run services list --region=europe-west1 | grep prod

# Get service details
gcloud run services describe arqe-rest-prod --region=europe-west1

# Check service health
curl https://arqe-rest-prod-7u6yy5bt6q-ew.a.run.app/health
```

### View Logs

**REST API Logs:**

```bash
# Recent logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=arqe-rest-prod" --limit=50

# Error logs only
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=arqe-rest-prod AND severity>=ERROR" --limit=20

# Search for specific text
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=arqe-rest-prod AND textPayload=~\"clerk\"" --limit=20
```

**Database Logs:**

```bash
gcloud sql operations list --instance=production-cloudsql --limit=10
```

### Monitor Database Performance

```bash
# Active connections
make psql-production-query QUERY="
  SELECT COUNT(*) as active_connections
  FROM pg_stat_activity
  WHERE state = 'active';
"

# Long-running queries
make psql-production-query QUERY="
  SELECT
    pid,
    now() - query_start as duration,
    state,
    query
  FROM pg_stat_activity
  WHERE state != 'idle'
  ORDER BY duration DESC
  LIMIT 10;
"

# Database size
make psql-production-query QUERY="
  SELECT pg_size_pretty(pg_database_size('arqedb')) as database_size;
"
```

## Deployment Process

### Pre-Deployment Checklist

Before deploying to production:

**Code Quality:**
- ✅ All tests passing in CI/CD
- ✅ Code reviewed and approved
- ✅ Linting and formatting checks pass

**Staging Validation:**
- ✅ Changes deployed and tested in staging
- ✅ No errors in staging logs
- ✅ Performance acceptable

**Database:**
- ✅ Migrations reviewed and tested on staging
- ✅ Backup verified (automatic via Cloud SQL)
- ✅ Migrations are backward compatible OR downtime planned

**Infrastructure:**
- ✅ All required secrets exist in Secret Manager
- ✅ Production services running normally
- ✅ No ongoing incidents

**Review:**
- ✅ Review changes: `make production-compare`
- ✅ Team notified of deployment

### Semantic Versioning

- `vMAJOR.MINOR.PATCH` (e.g., `v1.2.3`)
- **PATCH**: Bug fixes, backward compatible
- **MINOR**: New features, backward compatible
- **MAJOR**: Breaking changes

### Standard Deployment Workflow

1. **Verify staging:**
   ```bash
   # Ensure staging is working
   curl https://api.arqe.dev/health
   ```

2. **Review changes:**
   ```bash
   make production-compare
   ```

3. **Deploy:**
   ```bash
   # Most common: patch release for bug fixes
   make deploy-production-patch
   ```

4. **Monitor:**
   - Watch Cloud Build: https://console.cloud.google.com/cloud-build/builds
   - Watch GitHub Actions: https://github.com/arqe-io/arqe/actions
   - Check logs after deployment

5. **Verify:**
   ```bash
   # Check services are updated
   gcloud run services describe arqe-rest-prod --region=europe-west1 --format="value(metadata.labels.version)"

   # Test health endpoint
   curl https://api.arqe.io/health

   # Check for errors in logs
   gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=arqe-rest-prod AND severity>=ERROR" --limit=10
   ```

### Deploying a Specific Commit

To deploy an older or specific commit without checking it out:

```bash
# Find the commit hash
git log --oneline -20

# Deploy that specific commit
make deploy-production VERSION=1.0.2 REVISION=abc1234
```

**Use cases:**
- Deploy a tested commit from staging
- Skip problematic commits on main
- Create a release from a specific point in history

**Example:**
```bash
# Deploy commit f55ce94 as v1.0.2
make deploy-production VERSION=1.0.2 REVISION=f55ce94
```

The command shows you exactly what commit will be tagged before proceeding.

### Emergency Rollback

If a deployment has critical issues:

```bash
# 1. Find last known good version
make production-releases

# 2. Redeploy previous version (push old tag)
git push origin v1.0.0  # Replace with last good version

# This triggers redeployment of that version
```

### Hotfix Procedure

For urgent production fixes:

1. **Create hotfix branch from production tag:**
   ```bash
   git checkout -b hotfix/critical-bug v1.2.3
   ```

2. **Make minimal fix and test locally**

3. **Deploy hotfix:**
   ```bash
   # Increment patch version
   make deploy-production VERSION=1.2.4
   ```

4. **Merge back to main:**
   ```bash
   git checkout main
   git merge hotfix/critical-bug
   git push origin main
   ```

## Security Operations

### Rotating Secrets

**Clerk Credentials:**

```bash
# Upload new credentials
read -s -p "Enter new Clerk Secret Key: " NEW_KEY && echo
echo -n "$NEW_KEY" | gcloud secrets versions add arqe-clerk-secret-key-prod --data-file=-
unset NEW_KEY

# Redeploy services to pick up new secret
make deploy-production-patch
```

**Database Password:**

The database password is managed by Terraform. To rotate:

1. Update password in Cloud SQL console or via gcloud
2. Update `db-production-cloudsql` secret
3. Redeploy services

### Audit Trail

All production database access via `psql-production` targets is logged:

```bash
# View Secret Manager access logs
gcloud logging read "resource.type=audited_resource AND protoPayload.serviceName=secretmanager.googleapis.com" --limit=50
```

## Troubleshooting

### "Could not fetch production credentials"

**Problem:** `make psql-production` fails to fetch secrets

**Solutions:**
1. Authenticate: `gcloud auth application-default login`
2. Check secret exists: `gcloud secrets versions list db-production-cloudsql`
3. Verify IAM permissions: You need `roles/secretmanager.secretAccessor`

### "Cloud SQL Proxy not running"

**Problem:** Proxy not started or crashed

**Solutions:**
```bash
# Check status
make sql-proxy-production-status

# Start proxy
make sql-proxy-production-start

# Check logs if it fails
tail -f /tmp/cloud-sql-proxy-production.log
```

### "Database connection refused"

**Problem:** Can't connect to database

**Solutions:**
1. Verify proxy is running: `make sql-proxy-production-status`
2. Check Cloud SQL instance: `gcloud sql instances describe production-cloudsql`
3. Verify credentials: `gcloud secrets versions access latest --secret=db-production-cloudsql`

### Service Not Responding

**Problem:** Cloud Run service not accessible

**Solutions:**
```bash
# Check service status
gcloud run services describe arqe-rest-prod --region=europe-west1

# Check recent deployments
gcloud run revisions list --service=arqe-rest-prod --region=europe-west1

# Check logs for errors
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=arqe-rest-prod AND severity>=ERROR" --limit=20

# Rollback if needed
git push origin v1.0.0  # Last known good version
```

## Best Practices

### DO:
- ✅ Always use Makefile targets for production access
- ✅ Start proxy before database operations
- ✅ Use read-only queries when possible
- ✅ Test changes in staging first
- ✅ Monitor logs after deployments
- ✅ Keep production deployments small and frequent
- ✅ Document any manual interventions

### DON'T:
- ❌ Store production credentials in `.env` or git
- ❌ Run `db-reset-*` or `db-init-*` on production (one-time setup only)
- ❌ Make manual schema changes (use migrations)
- ❌ Deploy directly without going through staging
- ❌ Skip the confirmation flags for production targets
- ❌ Deploy on Fridays (unless critical hotfix)

## Related Documentation

- [Production Setup](./production-setup.md) - First-time setup and disaster recovery
- [Infrastructure README](../infra/README.md) - Infrastructure and troubleshooting
- [Database README](../db/README.md) - Database migrations and management
- [Main README](../README.md) - Project overview
