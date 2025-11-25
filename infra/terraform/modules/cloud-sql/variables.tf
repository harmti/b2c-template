variable "instance_name" {
  description = "Name of the Cloud SQL instance"
  type        = string
}

variable "database_version" {
  description = "PostgreSQL version"
  type        = string
  default     = "POSTGRES_15"
}

variable "tier" {
  description = "Machine type"
  type        = string
  default     = "db-f1-micro"
}

variable "region" {
  description = "GCP region"
  type        = string
}

variable "environment" {
  description = "Environment (staging/production)"
  type        = string
}

variable "enable_backup" {
  description = "Enable automated backups"
  type        = bool
  default     = true
}

variable "enable_ha" {
  description = "Enable high availability"
  type        = bool
  default     = false
}

variable "vpc_network" {
  description = "VPC network ID for private IP configuration"
  type        = string
}
