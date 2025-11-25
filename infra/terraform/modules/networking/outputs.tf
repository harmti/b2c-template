output "vpc_id" {
  description = "The ID of the VPC network"
  value       = google_compute_network.vpc.id
}

output "vpc_name" {
  description = "The name of the VPC network"
  value       = google_compute_network.vpc.name
}

output "vpc_self_link" {
  description = "The URI of the VPC network"
  value       = google_compute_network.vpc.self_link
}

output "static_ip_address" {
  description = "The static IP address (if created)"
  value = var.create_static_ip ? (
    var.protect_static_ip ?
    google_compute_address.static_ip_protected[0].address :
    google_compute_address.static_ip[0].address
  ) : null
}

output "static_ip_self_link" {
  description = "The self_link of the static IP address (if created)"
  value = var.create_static_ip ? (
    var.protect_static_ip ?
    google_compute_address.static_ip_protected[0].self_link :
    google_compute_address.static_ip[0].self_link
  ) : null
}

output "static_ip_name" {
  description = "The name of the static IP address (if created)"
  value = var.create_static_ip ? (
    var.protect_static_ip ?
    google_compute_address.static_ip_protected[0].name :
    google_compute_address.static_ip[0].name
  ) : null
}

output "router_id" {
  description = "The ID of the Cloud Router (if created)"
  value       = var.create_nat ? google_compute_router.router[0].id : null
}

output "router_name" {
  description = "The name of the Cloud Router (if created)"
  value       = var.create_nat ? google_compute_router.router[0].name : null
}

output "nat_name" {
  description = "The name of the Cloud NAT (if created)"
  value       = var.create_nat ? google_compute_router_nat.nat[0].name : null
}
