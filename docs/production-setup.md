# Production Environment Setup

One-time setup for bootstrapping production or disaster recovery.

**Target Environment:**
- Database: Cloud SQL PostgreSQL (`production-cloudsql`)
- API: https://api.arqe.io
- Portal: https://portal.arqe.io
- GCP Project: `ethereal-anvil-459212-h3` (shared with staging)

## Prerequisites

- Terraform >= 1.5.0
- Google Cloud SDK (`gcloud auth application-default login`)
- Access to GCP project `ethereal-anvil-459212-h3`
- Clerk production instance
- Domain `arqe.io` with DNS management access
- Netlify account with deployment access

## Step 1: Clerk Production Setup

### Create Clerk Application

1. Log in to [Clerk Dashboard](https://dashboard.clerk.com/)
2. Create production application
3. Configure authentication (match staging settings)

### Collect Credentials

**API Keys page:**
- Secret Key (`sk_live_...`) - backend auth
- Publishable Key (`pk_live_...`) - frontend

**Webhooks page:**
1. Create endpoint (configure URL after DNS setup)
2. Select events: `user.created`, `user.updated`, `user.deleted`
3. Copy Signing Secret (`whsec_...`)

## Step 2: Upload Secrets to Secret Manager

### Verify Existing Secrets

```bash
gcloud secrets list --format="table(name,created)" | grep -E "clerk|prod"
```

Expected:
- `clerk-secret-key-prod`
- `clerk-webhook-secret-prod`
- `db-production-cloudsql` (auto-created by Terraform)

### Upload Clerk Secrets

Securely upload without bash history:

```bash
# Clerk Secret Key
read -s -p "Enter Clerk Secret Key (sk_live_...): " CLERK_KEY && echo
echo -n "$CLERK_KEY" | gcloud secrets versions add clerk-secret-key-prod --data-file=-
unset CLERK_KEY

# Clerk Webhook Secret
read -s -p "Enter Clerk Webhook Secret (whsec_...): " WEBHOOK_SECRET && echo
echo -n "$WEBHOOK_SECRET" | gcloud secrets versions add clerk-webhook-secret-prod --data-file=-
unset WEBHOOK_SECRET
```

### Verify Uploads

```bash
gcloud secrets versions list clerk-secret-key-prod --limit=2
gcloud secrets versions list clerk-webhook-secret-prod --limit=2
```

## Step 3: Deploy Infrastructure (Terraform)

### Initialize and Apply

```bash
cd infra/terraform/environments/production
terraform init
terraform plan  # Review changes
terraform apply
```

**Duration:** ~5-10 minutes

**Creates:**
- Cloud SQL PostgreSQL (`production-cloudsql`)
- Cloud Run: REST API service
- Service accounts with IAM
- Cloud Build triggers (tag-based)

### Verify Infrastructure

```bash
gcloud sql instances list --filter="name:production"
gcloud run services list --region=europe-west1 | grep prod
gcloud secrets versions list db-production-cloudsql --limit=1
```

### Troubleshooting Terraform Issues

See [Infrastructure README - Troubleshooting](../infra/README.md#troubleshooting) for common issues:
- Reports job dependency errors
- Google Group IAM issues
- Transient network errors

## Step 4: Initialize Database

### Start Proxy

```bash
make sql-proxy-production-start
```

Connects to `production-cloudsql` on `localhost:5434`. Credentials fetched from Secret Manager automatically.

### Initialize Schema

```bash
# ONE-TIME operation - only for empty databases
make db-init-production PRODUCTION_INIT_CONFIRM=yes
```

Applies schema + SQL functions with safety checks.

### Seed Database

```bash
# Minimal test data (test users, 2 years)
make seed-production-minimal PRODUCTION_SEED_CONFIRM=yes
```

### Verify Database

```bash
make psql-production-query QUERY="SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='public';"
make psql-production-query QUERY="SELECT COUNT(*) FROM users;"
make psql-production-query QUERY="SELECT version();"
```

## Step 5: Configure DNS

### Map api.arqe.io to Cloud Run

```bash
# Allow public access
gcloud run services add-iam-policy-binding arqe-rest-prod \
  --region=europe-west1 \
  --member="allUsers" \
  --role="roles/run.invoker"

# Create domain mapping
gcloud beta run domain-mappings create \
  --service=arqe-rest-prod \
  --domain=api.arqe.io \
  --region=europe-west1
```

### Get DNS Records

```bash
gcloud beta run domain-mappings describe api.arqe.io \
  --region=europe-west1 \
  --format="value(status.resourceRecords)"
```

### Add DNS Records to Registrar

Add A/AAAA records from previous step to your DNS provider.

**Wait for:**
- DNS propagation: ~5-60 minutes
- SSL provisioning: ~15 minutes after DNS

**Verify:**
```bash
dig api.arqe.io
curl https://api.arqe.io/health
```

### Configure portal.arqe.io (Netlify)

1. Netlify → Domain settings → Add `portal.arqe.io`
2. Add DNS records from Netlify to registrar:
   - CNAME: `portal` → `<netlify-site>.netlify.app`

## Step 6: Configure Webhooks and Environment

### Update Clerk Webhook

1. Clerk Dashboard → Webhooks
2. Update endpoint URL: `https://api.arqe.io/api/v1/webhooks/clerk`
3. Test delivery

### Netlify Environment Variables

Netlify → Site Settings → Environment Variables:

```
VITE_API_URL=https://api.arqe.io
VITE_CLERK_PUBLISHABLE_KEY=pk_live_...
```

### GitHub Actions Secrets

Repository Settings → Secrets:

```
NETLIFY_AUTH_TOKEN=<token>
NETLIFY_SITE_ID_PORTAL=<site-id>
```

## Step 7: Deploy First Production Version

### Review Changes

```bash
make production-compare
git log --oneline -10
```

### Deploy

```bash
# First deployment
make deploy-production VERSION=0.1.0  # or v1.0.0 for stable
```

Triggers:
- Cloud Build (backend services)
- GitHub Actions (portal)
- Database migrations (automatic)

### Monitor Deployment

```bash
# Cloud Build
open https://console.cloud.google.com/cloud-build/builds
gcloud builds list --region=europe-west1 --limit=5

# GitHub Actions
open https://github.com/arqe-io/arqe/actions

# Verify services
gcloud run services list --region=europe-west1 | grep prod
```

## Step 8: Verify Production

### Smoke Tests

```bash
# Backend health
curl https://api.arqe.io/health

# Portal loads
curl -I https://portal.arqe.io
```

Expected: HTTP 200

### Functional Testing

1. Navigate to `https://portal.arqe.io`
2. Log in with Clerk
3. Verify user created in database
4. Check API authentication works
5. Test Clerk webhooks

### Check Logs

```bash
# REST API logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=saas-template-rest-prod" --limit=50

# Database operations
gcloud sql operations list --instance=production-cloudsql --limit=10
```

## Disaster Recovery

### Restoring from Backup

```bash
# List backups (automatic daily backups, 7-day retention)
gcloud sql backups list --instance=production-cloudsql

# Restore
gcloud sql backups restore BACKUP_ID \
  --backup-instance=production-cloudsql
```

### Point-in-Time Recovery

```bash
gcloud sql instances clone production-cloudsql production-cloudsql-clone \
  --point-in-time='2025-10-07T12:00:00Z'
```

### Recreating Infrastructure

1. Terraform state preserved in GCS: `gs://arqe-terraform-state/production/`
2. Secrets preserved in Secret Manager
3. Re-run Steps 3-7
4. Restore database from backup

## Next Steps

After initial setup, use ongoing operations:

```bash
make deploy-production-patch  # Bug fixes
make deploy-production-minor  # Features
make deploy-production-major  # Breaking changes
```

See [Production Operations Guide](./production-operations.md) for day-to-day operations.

## Reference

- [Production Operations](./production-operations.md) - Ongoing operations
- [Infrastructure README](../infra/README.md) - Infrastructure details
- [Database README](../db/README.md) - Database management
- [Main README](../README.md) - Project overview
