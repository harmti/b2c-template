variable "project_id" {
  description = "The GCP project ID"
  type        = string
}

variable "vpc_name" {
  description = "Name of the VPC network"
  type        = string
}

variable "region" {
  description = "The GCP region"
  type        = string
}

variable "environment" {
  description = "Environment name (staging/production)"
  type        = string
}

variable "auto_create_subnetworks" {
  description = "Whether to auto-create subnetworks"
  type        = bool
  default     = true
}

variable "mtu" {
  description = "Maximum Transmission Unit in bytes"
  type        = number
  default     = 1460
}

variable "routing_mode" {
  description = "The network routing mode"
  type        = string
  default     = "REGIONAL"
  validation {
    condition     = contains(["REGIONAL", "GLOBAL"], var.routing_mode)
    error_message = "Routing mode must be either REGIONAL or GLOBAL."
  }
}

# Static IP Configuration
variable "create_static_ip" {
  description = "Whether to create a static IP address"
  type        = bool
  default     = true
}

variable "static_ip_name" {
  description = "Name of the static IP address"
  type        = string
  default     = ""
}

variable "static_ip_description" {
  description = "Description of the static IP address"
  type        = string
  default     = ""
}

variable "static_ip_labels" {
  description = "Labels to apply to the static IP address"
  type        = map(string)
  default     = {}
}

variable "protect_static_ip" {
  description = "Whether to enable prevent_destroy lifecycle rule on static IP"
  type        = bool
  default     = true
}

# NAT Configuration
variable "create_nat" {
  description = "Whether to create Cloud Router and NAT"
  type        = bool
  default     = true
}

variable "router_name" {
  description = "Name of the Cloud Router"
  type        = string
  default     = ""
}

variable "nat_name" {
  description = "Name of the Cloud NAT"
  type        = string
  default     = ""
}

variable "bgp_asn" {
  description = "BGP ASN for the router"
  type        = number
  default     = 64514
}

variable "bgp_advertise_mode" {
  description = "BGP advertise mode"
  type        = string
  default     = "DEFAULT"
  validation {
    condition     = contains(["DEFAULT", "CUSTOM"], var.bgp_advertise_mode)
    error_message = "BGP advertise mode must be either DEFAULT or CUSTOM."
  }
}

variable "nat_ip_allocate_option" {
  description = "How external IPs should be allocated for this NAT"
  type        = string
  default     = "AUTO_ONLY"
  validation {
    condition     = contains(["AUTO_ONLY", "MANUAL_ONLY"], var.nat_ip_allocate_option)
    error_message = "NAT IP allocate option must be either AUTO_ONLY or MANUAL_ONLY."
  }
}

variable "nat_ips" {
  description = "List of self_links of external IPs"
  type        = list(string)
  default     = []
}

variable "source_subnetwork_ip_ranges_to_nat" {
  description = "How NAT should be configured per Subnetwork"
  type        = string
  default     = "ALL_SUBNETWORKS_ALL_IP_RANGES"
  validation {
    condition = contains([
      "ALL_SUBNETWORKS_ALL_IP_RANGES",
      "ALL_SUBNETWORKS_ALL_PRIMARY_IP_RANGES",
      "LIST_OF_SUBNETWORKS"
    ], var.source_subnetwork_ip_ranges_to_nat)
    error_message = "Invalid source_subnetwork_ip_ranges_to_nat value."
  }
}

variable "nat_log_enable" {
  description = "Whether to enable NAT logging"
  type        = bool
  default     = false
}

variable "nat_log_filter" {
  description = "Specifies the desired filtering of logs on this NAT"
  type        = string
  default     = "ALL"
  validation {
    condition     = contains(["ALL", "ERRORS_ONLY", "TRANSLATIONS_ONLY"], var.nat_log_filter)
    error_message = "NAT log filter must be one of: ALL, ERRORS_ONLY, TRANSLATIONS_ONLY."
  }
}
