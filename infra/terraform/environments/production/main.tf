terraform {
  required_version = ">= 1.5.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

provider "google-beta" {
  project = var.project_id
  region  = var.region
}

# Networking Resources
# NOTE: For production with its own VPC, see staging environment for reference
# This configuration assumes shared VPC with staging for cost optimization

# Create production VPC network
resource "google_compute_network" "vpc" {
  name                    = "saas-template-prod-vpc"
  auto_create_subnetworks = true
  mtu                     = 1460
  routing_mode            = "REGIONAL"
}

resource "google_compute_address" "static_ip" {
  name         = "saas-template-prod-ip"
  region       = var.region
  address_type = "EXTERNAL"
  description  = "Static IP for production environment NAT gateway"

  labels = {
    environment = "production"
  }
}

resource "google_compute_router" "router" {
  name    = "saas-template-prod-router"
  region  = var.region
  network = google_compute_network.vpc.id

  bgp {
    asn            = 64514
    advertise_mode = "DEFAULT"
  }
}

resource "google_compute_router_nat" "nat" {
  name   = "saas-template-prod-nat"
  router = google_compute_router.router.name
  region = var.region

  nat_ip_allocate_option             = "MANUAL_ONLY"
  nat_ips                            = [google_compute_address.static_ip.self_link]
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"

  log_config {
    enable = false
    filter = "ALL"
  }
}

# Cloud SQL Database
module "cloud_sql" {
  source = "../../modules/cloud-sql"

  instance_name    = "production-cloudsql"
  database_version = "POSTGRES_17"
  tier             = "db-custom-1-4096" # 1 vCPU, 4GB RAM
  region           = var.region
  environment      = var.environment
  vpc_network      = google_compute_network.vpc.id
  enable_backup    = true
  enable_ha        = false # Can enable HA later when needed
}

# Service Accounts
resource "google_service_account" "rest_production" {
  account_id   = "saas-template-rest-prod-sa"
  display_name = "REST API Production Service Account"
  description  = "Service account for REST API production service"
}


# IAM Bindings for Service Accounts

# Cloud SQL client permissions for Cloud Run service accounts
resource "google_project_iam_member" "rest_sql_client" {
  project = var.project_id
  role    = "roles/cloudsql.client"
  member  = "serviceAccount:${google_service_account.rest_production.email}"
}


# Secret Manager access for all services
resource "google_project_iam_member" "rest_secret_accessor" {
  project = var.project_id
  role    = "roles/secretmanager.secretAccessor"
  member  = "serviceAccount:${google_service_account.rest_production.email}"
}



# Cloud Run Services
resource "google_cloud_run_v2_service" "rest_production" {
  name                = "saas-template-rest-prod"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false

  template {
    service_account = google_service_account.rest_production.email
    timeout         = "300s"

    scaling {
      max_instance_count = 10
    }

    volumes {
      name = "cloudsql"
      cloud_sql_instance {
        instances = [module.cloud_sql.connection_name]
      }
    }

    vpc_access {
      network_interfaces {
        network    = google_compute_network.vpc.name
        subnetwork = google_compute_network.vpc.name
        tags       = ["saas-template-rest-prod"]
      }
      egress = "ALL_TRAFFIC"
    }

    containers {
      image = "gcr.io/cloudrun/placeholder"

      ports {
        name           = "http1"
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "1000m"
          memory = "512Mi"
        }
        cpu_idle          = true
        startup_cpu_boost = true
      }

      startup_probe {
        initial_delay_seconds = 0
        timeout_seconds       = 240
        period_seconds        = 240
        failure_threshold     = 1
        tcp_socket {
          port = 8080
        }
      }

      env {
        name = "DATABASE_URL"
        value_source {
          secret_key_ref {
            secret  = "db-production-cloudsql"
            version = "latest"
          }
        }
      }

      env {
        name = "CLERK_SECRET_KEY"
        value_source {
          secret_key_ref {
            secret  = "clerk-secret-key-prod"
            version = "latest"
          }
        }
      }

      env {
        name = "CLERK_WEBHOOK_SIGNING_SECRET"
        value_source {
          secret_key_ref {
            secret  = "clerk-webhook-secret-prod"
            version = "latest"
          }
        }
      }

      volume_mounts {
        name       = "cloudsql"
        mount_path = "/cloudsql"
      }
    }
  }

  traffic {
    type    = "TRAFFIC_TARGET_ALLOCATION_TYPE_LATEST"
    percent = 100
  }
}

# IAM policy to allow public access to REST API (for Netlify portal)
resource "google_cloud_run_service_iam_binding" "rest_production_public_access" {
  location = google_cloud_run_v2_service.rest_production.location
  service  = google_cloud_run_v2_service.rest_production.name
  role     = "roles/run.invoker"
  members  = ["allUsers"]
}

# Production Cloud Build Triggers - Tag-based deployment
module "rest_trigger_production" {
  source = "../../modules/cloud-build"

  project_id   = var.project_id
  trigger_name = "deploy-rest-production"
  description  = "Build and deploy REST API to production on version tags"

  github_owner = "your-org"
  github_repo  = "your-repo"

  trigger_on  = "tag"
  tag_pattern = "^v[0-9]+\\.[0-9]+\\.[0-9]+$"

  build_config_filename = "infra/terraform/cloudbuild/rest.yaml"
  service_account       = "projects/${var.project_id}/serviceAccounts/REPLACE_WITH_YOUR_SERVICE_ACCOUNT"

  substitutions = {
    _ENVIRONMENT                   = "production"
    _CLOUD_RUN_TARGET_SERVICE_NAME = "saas-template-rest-prod"
    _ENV_CLOUD_RUN_SERVICE_ACCOUNT = google_service_account.rest_production.email
    _ENV_SECRET_DATABASE_URL       = "db-production-cloudsql:latest"
    _ENV_SECRET_CLERK_KEY          = "clerk-secret-key-prod:latest"
    _ENV_SECRET_CLERK_WEBHOOK      = "clerk-webhook-secret-prod:latest"
  }
}
