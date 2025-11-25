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
  name                    = "saas-template-test-vpc"
  auto_create_subnetworks = true
  mtu                     = 1460
  routing_mode            = "REGIONAL"
}

resource "google_compute_address" "static_ip" {
  name         = "saas-template-test-ip"
  region       = var.region
  address_type = "EXTERNAL"
  description  = "Static IP for test environment NAT gateway"

  labels = {
    environment = "test"
  }
}

resource "google_compute_router" "router" {
  name    = "saas-template-test-router"
  region  = var.region
  network = google_compute_network.vpc.id

  bgp {
    asn            = 64514
    advertise_mode = "DEFAULT"
  }
}

resource "google_compute_router_nat" "nat" {
  name   = "saas-template-test-nat"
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

# Service Accounts
resource "google_service_account" "rest_test" {
  account_id   = "saas-template-rest-test-sa"
  display_name = "REST API Test Service Account"
  description  = "Service account for REST API test"
}


# Basic IAM Bindings (simplified for testing)
resource "google_project_iam_member" "rest_secret_accessor" {
  project = var.project_id
  role    = "roles/secretmanager.secretAccessor"
  member  = "serviceAccount:${google_service_account.rest_test.email}"
}


# Simplified Cloud Run Service (minimal config for validation)
resource "google_cloud_run_v2_service" "rest_test" {
  name     = "saas-template-rest-test"
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.rest_test.email
    timeout         = "300s"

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
      }
    }
  }

  traffic {
    type    = "TRAFFIC_TARGET_ALLOCATION_TYPE_LATEST"
    percent = 100
  }
}

