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
resource "google_compute_network" "vpc" {
  name                    = "saas-template-vpc"
  auto_create_subnetworks = true
  mtu                     = 1460
  routing_mode            = "REGIONAL"
}

resource "google_compute_address" "static_ip" {
  name         = "saas-template-staging-ip"
  region       = var.region
  address_type = "EXTERNAL"
  description  = "Static IP for staging environment NAT gateway"

  labels = {
    environment = "staging"
  }
}

resource "google_compute_router" "router" {
  name    = "saas-template-staging-router"
  region  = var.region
  network = google_compute_network.vpc.id

  bgp {
    asn            = 64514
    advertise_mode = "DEFAULT"
  }
}

resource "google_compute_router_nat" "nat" {
  name   = "saas-template-staging-nat"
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

  instance_name    = "staging-cloudsql"
  database_version = "POSTGRES_17"
  tier             = "db-custom-1-4096" # 1 vCPU, 4GB RAM
  region           = var.region
  environment      = var.environment
  vpc_network      = google_compute_network.vpc.id
  enable_backup    = true
  enable_ha        = false
}


# Service Accounts
resource "google_service_account" "rest_staging" {
  account_id   = "saas-template-rest-staging-sa"
  display_name = "REST API Staging Service Account"
  description  = "Service account for REST API staging service"
}



# IAM Bindings for Service Accounts
# Note: These are basic permissions - you may need to add more based on your requirements


# Cloud SQL client permissions for Cloud Run service accounts
resource "google_project_iam_member" "rest_sql_client" {
  project = var.project_id
  role    = "roles/cloudsql.client"
  member  = "serviceAccount:${google_service_account.rest_staging.email}"
}


# Secret Manager access for all services
resource "google_project_iam_member" "rest_secret_accessor" {
  project = var.project_id
  role    = "roles/secretmanager.secretAccessor"
  member  = "serviceAccount:${google_service_account.rest_staging.email}"
}



# Cloud Run Services
resource "google_cloud_run_v2_service" "rest_staging" {
  name     = "saas-template-rest-staging"
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.rest_staging.email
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
        tags       = ["saas-template-rest"]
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
            secret  = "db-staging-cloudsql"
            version = "latest"
          }
        }
      }

      env {
        name = "CLERK_SECRET_KEY"
        value_source {
          secret_key_ref {
            secret  = "clerk-secret-key"
            version = "latest"
          }
        }
      }

      env {
        name = "CLERK_WEBHOOK_SIGNING_SECRET"
        value_source {
          secret_key_ref {
            secret  = "clerk-webhook-secret"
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
resource "google_cloud_run_service_iam_binding" "rest_staging_public_access" {
  location = google_cloud_run_v2_service.rest_staging.location
  service  = google_cloud_run_v2_service.rest_staging.name
  role     = "roles/run.invoker"
  members  = ["allUsers"]
}

# Cloud Build Triggers using modules
module "rest_trigger" {
  source = "../../modules/cloud-build"

  project_id   = var.project_id
  trigger_name = "deploy-rest-staging"
  description  = "Build and deploy REST API to staging on push to main"

  github_owner   = "your-org"
  github_repo    = "your-repo"
  branch_pattern = "^main$"

  build_config_filename = "infra/terraform/cloudbuild/rest.yaml"
  service_account       = "projects/${var.project_id}/serviceAccounts/REPLACE_WITH_YOUR_SERVICE_ACCOUNT"

  substitutions = {
    _ENVIRONMENT                   = "staging"
    _CLOUD_RUN_TARGET_SERVICE_NAME = "saas-template-rest-staging"
    _ENV_CLOUD_RUN_SERVICE_ACCOUNT = google_service_account.rest_staging.email
    _ENV_SECRET_DATABASE_URL       = "db-staging-cloudsql:latest"
    _ENV_SECRET_CLERK_KEY          = "clerk-secret-key:latest"
    _ENV_SECRET_CLERK_WEBHOOK      = "clerk-webhook-secret:latest"
  }
}

# Additional triggers can be added for other services as needed
