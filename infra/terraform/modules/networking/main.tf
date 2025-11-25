terraform {
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

# VPC Network
resource "google_compute_network" "vpc" {
  project                 = var.project_id
  name                    = var.vpc_name
  auto_create_subnetworks = var.auto_create_subnetworks
  mtu                     = var.mtu
  routing_mode            = var.routing_mode
}

# Static IP Address (unprotected)
resource "google_compute_address" "static_ip" {
  count = var.create_static_ip && !var.protect_static_ip ? 1 : 0

  project      = var.project_id
  name         = var.static_ip_name
  region       = var.region
  address_type = "EXTERNAL"
  description  = var.static_ip_description

  labels = merge(
    {
      environment = var.environment
    },
    var.static_ip_labels
  )
}

# Static IP Address (protected)
resource "google_compute_address" "static_ip_protected" {
  count = var.create_static_ip && var.protect_static_ip ? 1 : 0

  project      = var.project_id
  name         = var.static_ip_name
  region       = var.region
  address_type = "EXTERNAL"
  description  = var.static_ip_description

  labels = merge(
    {
      environment = var.environment
    },
    var.static_ip_labels
  )

  lifecycle {
    prevent_destroy = true
  }
}

# Cloud Router
resource "google_compute_router" "router" {
  count = var.create_nat ? 1 : 0

  project = var.project_id
  name    = var.router_name
  region  = var.region
  network = google_compute_network.vpc.id

  bgp {
    asn            = var.bgp_asn
    advertise_mode = var.bgp_advertise_mode
  }
}

# Cloud NAT
resource "google_compute_router_nat" "nat" {
  count = var.create_nat ? 1 : 0

  project = var.project_id
  name    = var.nat_name
  router  = google_compute_router.router[0].name
  region  = var.region

  nat_ip_allocate_option = var.nat_ip_allocate_option
  nat_ips = var.create_static_ip ? [
    var.protect_static_ip ? google_compute_address.static_ip_protected[0].self_link : google_compute_address.static_ip[0].self_link
  ] : var.nat_ips
  source_subnetwork_ip_ranges_to_nat = var.source_subnetwork_ip_ranges_to_nat

  log_config {
    enable = var.nat_log_enable
    filter = var.nat_log_filter
  }
}
