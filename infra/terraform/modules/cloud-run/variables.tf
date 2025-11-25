variable "project_id" {
  description = "The GCP project ID"
  type        = string
}

variable "service_name" {
  description = "Name of the Cloud Run service"
  type        = string
}

variable "region" {
  description = "The GCP region"
  type        = string
}

variable "image" {
  description = "Container image to deploy"
  type        = string
}

variable "service_account_email" {
  description = "Email of the service account to use"
  type        = string
}

# Networking
variable "ingress" {
  description = "The ingress traffic setting"
  type        = string
  default     = "INGRESS_TRAFFIC_ALL"
  validation {
    condition = contains([
      "INGRESS_TRAFFIC_ALL",
      "INGRESS_TRAFFIC_INTERNAL_ONLY",
      "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"
    ], var.ingress)
    error_message = "Invalid ingress traffic setting."
  }
}

variable "vpc_connector_name" {
  description = "Name of VPC connector (empty string to disable VPC access)"
  type        = string
  default     = ""
}

variable "vpc_network_name" {
  description = "Name of the VPC network"
  type        = string
  default     = ""
}

variable "vpc_subnetwork_name" {
  description = "Name of the VPC subnetwork"
  type        = string
  default     = ""
}

variable "network_tags" {
  description = "Network tags for the service"
  type        = list(string)
  default     = []
}

variable "vpc_egress" {
  description = "VPC egress setting"
  type        = string
  default     = "ALL_TRAFFIC"
  validation {
    condition     = contains(["ALL_TRAFFIC", "PRIVATE_RANGES_ONLY"], var.vpc_egress)
    error_message = "VPC egress must be either ALL_TRAFFIC or PRIVATE_RANGES_ONLY."
  }
}

# Container Configuration
variable "container_port" {
  description = "Port the container listens on"
  type        = number
  default     = 8080
}

variable "port_name" {
  description = "Name of the port"
  type        = string
  default     = "http1"
}

variable "timeout" {
  description = "Request timeout for the service"
  type        = string
  default     = "300s"
}

# Scaling
variable "min_instances" {
  description = "Minimum number of instances"
  type        = number
  default     = 0
}

variable "max_instances" {
  description = "Maximum number of instances"
  type        = number
  default     = 10
}

# Resources
variable "cpu_limit" {
  description = "CPU limit (e.g., '1000m' for 1 CPU)"
  type        = string
  default     = "1000m"
}

variable "memory_limit" {
  description = "Memory limit (e.g., '512Mi')"
  type        = string
  default     = "512Mi"
}

variable "cpu_idle" {
  description = "Whether CPU should be throttled when idle"
  type        = bool
  default     = true
}

variable "startup_cpu_boost" {
  description = "Whether to boost CPU during startup"
  type        = bool
  default     = true
}

# Startup Probe Configuration
variable "startup_probe_enabled" {
  description = "Whether to enable startup probe"
  type        = bool
  default     = false
}

variable "startup_probe_type" {
  description = "Type of startup probe (tcp or http)"
  type        = string
  default     = "tcp"
  validation {
    condition     = contains(["tcp", "http"], var.startup_probe_type)
    error_message = "Startup probe type must be either tcp or http."
  }
}

variable "startup_probe_initial_delay" {
  description = "Initial delay for startup probe"
  type        = number
  default     = 0
}

variable "startup_probe_timeout" {
  description = "Timeout for startup probe"
  type        = number
  default     = 240
}

variable "startup_probe_period" {
  description = "Period for startup probe"
  type        = number
  default     = 240
}

variable "startup_probe_failure_threshold" {
  description = "Failure threshold for startup probe"
  type        = number
  default     = 1
}

variable "startup_probe_path" {
  description = "HTTP path for startup probe"
  type        = string
  default     = "/health"
}

# Liveness Probe Configuration
variable "liveness_probe_enabled" {
  description = "Whether to enable liveness probe"
  type        = bool
  default     = false
}

variable "liveness_probe_type" {
  description = "Type of liveness probe (http only currently supported)"
  type        = string
  default     = "http"
  validation {
    condition     = contains(["http"], var.liveness_probe_type)
    error_message = "Liveness probe type must be http."
  }
}

variable "liveness_probe_initial_delay" {
  description = "Initial delay for liveness probe"
  type        = number
  default     = 60
}

variable "liveness_probe_timeout" {
  description = "Timeout for liveness probe"
  type        = number
  default     = 30
}

variable "liveness_probe_period" {
  description = "Period for liveness probe"
  type        = number
  default     = 120
}

variable "liveness_probe_failure_threshold" {
  description = "Failure threshold for liveness probe"
  type        = number
  default     = 3
}

variable "liveness_probe_path" {
  description = "HTTP path for liveness probe"
  type        = string
  default     = "/health"
}

# Environment Variables
variable "env_vars" {
  description = "Environment variables as key-value pairs"
  type        = map(string)
  default     = {}
}

variable "env_secrets" {
  description = "Environment variables from secrets"
  type = map(object({
    secret  = string
    version = string
  }))
  default = {}
}

# Volumes
variable "volume_mounts" {
  description = "Volume mounts for the container"
  type = list(object({
    name       = string
    mount_path = string
  }))
  default = []
}

variable "secret_volumes" {
  description = "Secret volumes to mount"
  type = list(object({
    name   = string
    secret = string
    items = list(object({
      version = string
      path    = string
    }))
  }))
  default = []
}
