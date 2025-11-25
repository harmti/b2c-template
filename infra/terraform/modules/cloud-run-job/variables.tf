variable "job_name" {
  description = "Name of the Cloud Run job"
  type        = string
}

variable "region" {
  description = "The GCP region"
  type        = string
}

variable "project_id" {
  description = "The GCP project ID"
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

# Job Configuration
variable "parallelism" {
  description = "Number of parallel tasks"
  type        = number
  default     = 1
}

variable "task_count" {
  description = "Number of tasks to run"
  type        = number
  default     = 1
}

variable "max_retries" {
  description = "Maximum number of retries"
  type        = number
  default     = 3
}

# Resources
variable "cpu_limit" {
  description = "CPU limit (e.g., '2000m' for 2 CPUs)"
  type        = string
  default     = "2000m"
}

variable "memory_limit" {
  description = "Memory limit (e.g., '4Gi')"
  type        = string
  default     = "4Gi"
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

# Cloud Scheduler Configuration
variable "create_scheduler" {
  description = "Whether to create a Cloud Scheduler job"
  type        = bool
  default     = false
}

variable "scheduler_name" {
  description = "Name of the Cloud Scheduler job"
  type        = string
  default     = ""
}

variable "schedule" {
  description = "Schedule in cron format"
  type        = string
  default     = "0 0 * * *"
}

variable "time_zone" {
  description = "Time zone for the schedule"
  type        = string
  default     = "UTC"
}

variable "scheduler_body" {
  description = "HTTP body for the scheduler request"
  type        = any
  default     = {}
}

# Scheduler Retry Configuration
variable "scheduler_retry_count" {
  description = "Number of retries for the scheduler"
  type        = number
  default     = 0
}

variable "scheduler_max_retry_duration" {
  description = "Maximum retry duration"
  type        = string
  default     = "0s"
}

variable "scheduler_max_backoff_duration" {
  description = "Maximum backoff duration"
  type        = string
  default     = "3600s"
}

variable "scheduler_min_backoff_duration" {
  description = "Minimum backoff duration"
  type        = string
  default     = "5s"
}

variable "scheduler_max_doublings" {
  description = "Maximum number of doublings"
  type        = number
  default     = 16
}
