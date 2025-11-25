# Infrastructure as Code

Terraform configurations for GCP deployment. All resources are managed via Terraform with remote state in GCS.

## Structure

```
infra/
├── terraform/
│   ├── environments/         # Environment-specific configurations
│   │   ├── test/            # Test environment
│   │   ├── staging/         # Staging environment
│   │   └── production/      # Production environment
│   ├── modules/             # Reusable Terraform modules
│   │   ├── cloud-sql/       # Cloud SQL database instances
│   │   ├── networking/      # VPC, NAT, static IP
│   │   ├── cloud-run/       # Cloud Run services
│   │   ├── cloud-run-job/   # Cloud Run jobs
│   │   ├── cloud-build/     # Cloud Build triggers
│   │   └── iam/             # Service accounts and IAM
│   └── cloudbuild/          # Cloud Build configurations
│       └── rest.yaml        # REST API build
└── README.md
```

## Prerequisites

- Terraform >= 1.5.0
- Google Cloud SDK
- `gcloud auth application-default login`

## Commands

```bash
make lint-terraform                      # Validate syntax
make format-terraform                    # Auto-format
make test-terraform-plan ENV=staging     # Preview changes
make test-terraform-plan ENV=production  # Preview production
```

## State Management

- Backend: `gs://your-project-terraform-state/{environment}/`
- Locking enabled via GCS

## Artifact Registry

All Docker images are stored in Google Artifact Registry:

- **Repository**: `cloud-run-source-deploy`
- **Location**: `europe-west1` (or your region)
- **Format**: Docker

### Images
- `{project}-rest`: REST API service

## Infrastructure Overview

### Test Environment
- **Database**: Cloud SQL PostgreSQL
- **Services**: REST API (Cloud Run)
- **Purpose**: Automated testing, CI/CD validation

### Staging Environment
- **Database**: Cloud SQL PostgreSQL with password authentication
- **Networking**: VPC, static IP, NAT Gateway
- **Services**: REST API (Cloud Run)
- **CI/CD**: CloudBuild triggers (auto-deploy on push to main)
- **IAM**: Service accounts with minimal required permissions

### Production Environment
- **Database**: Cloud SQL PostgreSQL with password authentication
- **Networking**: VPC, static IP, NAT Gateway
- **Services**: REST API (Cloud Run)
- **CI/CD**: Tag-based deployment (deploys on `v*.*.*` tags)
- **IAM**: Dedicated production service accounts with minimal permissions

## Deployment Triggers

### Staging Triggers (Branch-based)
Staging services auto-deploy on push to `main` branch:
- `deploy-rest-staging`: REST API service

### Production Triggers (Tag-based)
Production services deploy only on semantic version tags (`v*.*.*`):
- `deploy-rest-production`: Triggers on tags matching `^v[0-9]+\.[0-9]+\.[0-9]+$`

**Deployment workflow:**
```bash
# Deploy to production (from project root)
make deploy-production-patch  # Auto-increment patch version
make deploy-production-minor  # Auto-increment minor version
make deploy-production VERSION=1.2.3  # Specific version
```

See [Production Operations](../docs/production-operations.md) for detailed deployment workflow.

## Infrastructure Management

### Initial Setup

**1. Configure GCP project:**
```bash
# Set your GCP project ID
export GCP_PROJECT_ID="your-project-id"
gcloud config set project $GCP_PROJECT_ID

# Enable required APIs
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  sqladmin.googleapis.com \
  secretmanager.googleapis.com \
  compute.googleapis.com
```

**2. Create Terraform state bucket:**
```bash
gsutil mb -p $GCP_PROJECT_ID -l europe-west1 gs://$GCP_PROJECT_ID-terraform-state
gsutil versioning set on gs://$GCP_PROJECT_ID-terraform-state
```

**3. Deploy staging infrastructure:**
```bash
cd infra/terraform/environments/staging
terraform init
terraform plan
terraform apply  # After review
```

**4. Deploy production infrastructure:**
```bash
cd infra/terraform/environments/production
terraform init
terraform plan
terraform apply  # After review
```

## Customization Guide

### Updating for Your Project

1. **Update GCP project IDs** in environment configs:
   - `infra/terraform/environments/*/terraform.tfvars`
   - Replace project IDs with your own

2. **Update service names**:
   - Replace "arqe" with your project name in all `main.tf` files
   - Update Cloud Run service names
   - Update Artifact Registry image names

3. **Update regions** (if needed):
   - Default: `europe-west1`
   - Update in all environment configs

4. **Configure secrets**:
   - Clerk API keys (CLERK_SECRET_KEY)
   - Database passwords
   - Any domain-specific API keys

5. **Update networking**:
   - Configure VPC CIDR ranges if needed
   - Update NAT Gateway configuration
   - Reserve static IPs for your services

### Adding New Services

To add a new Cloud Run service:

1. **Create Cloud Build config**:
   - `infra/terraform/cloudbuild/your-service.yaml`

2. **Add service account** in environment config:
```hcl
resource "google_service_account" "your_service_staging" {
  account_id   = "your-service-staging-sa"
  display_name = "Your Service Staging"
}
```

3. **Add Cloud Run service**:
```hcl
resource "google_cloud_run_v2_service" "your_service_staging" {
  name     = "your-service-staging"
  location = var.region
  # ... configuration
}
```

4. **Add Cloud Build trigger**:
```hcl
module "your_service_trigger" {
  source = "../../modules/cloud-build"
  # ... configuration
}
```

## Security Best Practices

1. **Service Accounts**: Each service has its own SA with minimal permissions
2. **Secrets**: Use Secret Manager for all sensitive data
3. **VPC**: Services communicate within private VPC
4. **IAM**: Follow principle of least privilege
5. **State**: Terraform state is encrypted and versioned in GCS

## Monitoring and Logging

### Cloud Run Services
```bash
# View REST API logs (staging)
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name={project}-rest-staging" --limit=50

# View REST API logs (production)
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name={project}-rest-prod" --limit=50
```

### Database
```bash
# View Cloud SQL logs
gcloud logging read "resource.type=cloudsql_database" --limit=50

# Connect to Cloud SQL proxy (staging)
make connect-staging-proxy

# Connect to Cloud SQL proxy (production)
make connect-production-proxy
```

## Troubleshooting

### Cloud Run Service Won't Start
1. Check logs: `gcloud logging read ...`
2. Verify environment variables in Terraform config
3. Check service account permissions
4. Verify secrets exist in Secret Manager

### Database Connection Issues
1. Verify Cloud SQL Proxy is running
2. Check VPC connector configuration
3. Verify service account has `cloudsql.client` role
4. Check DATABASE_URL format

### Build Failures
1. Check Cloud Build logs in GCP Console
2. Verify Dockerfile exists and is valid
3. Check source repository connection
4. Verify IAM permissions for Cloud Build SA

## Cost Optimization

- **Cloud Run**: Scales to zero when idle
- **Cloud SQL**: Use appropriate instance size for environment
- **Staging**: Can use smaller instances, scheduled downtime
- **Production**: Enable high availability, backups, point-in-time recovery

## Resources

- [Terraform Google Provider Docs](https://registry.terraform.io/providers/hashicorp/google/latest/docs)
- [Cloud Run Documentation](https://cloud.google.com/run/docs)
- [Cloud SQL Documentation](https://cloud.google.com/sql/docs)
- [Production Setup Guide](../docs/production-setup.md)
- [Production Operations Guide](../docs/production-operations.md)
