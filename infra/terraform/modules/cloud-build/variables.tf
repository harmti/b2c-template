variable "project_id" {
  description = "The GCP project ID"
  type        = string
}

variable "trigger_name" {
  description = "Name of the Cloud Build trigger"
  type        = string
}

variable "description" {
  description = "Description of the trigger"
  type        = string
  default     = ""
}

variable "github_owner" {
  description = "GitHub owner/organization"
  type        = string
}

variable "github_repo" {
  description = "GitHub repository name"
  type        = string
}

variable "trigger_type" {
  description = "Type of trigger (push or pull_request)"
  type        = string
  default     = "push"
  validation {
    condition     = contains(["push", "pull_request"], var.trigger_type)
    error_message = "Trigger type must be either push or pull_request."
  }
}

variable "trigger_on" {
  description = "What to trigger on: branch, tag, or pull_request"
  type        = string
  default     = "branch"
  validation {
    condition     = contains(["branch", "tag", "pull_request"], var.trigger_on)
    error_message = "Trigger on must be either branch, tag, or pull_request."
  }
}

variable "branch_pattern" {
  description = "Branch pattern to trigger on (when trigger_on is branch or pull_request)"
  type        = string
  default     = "^main$"
}

variable "tag_pattern" {
  description = "Tag pattern to trigger on (when trigger_on is tag)"
  type        = string
  default     = ""
}

variable "build_config_filename" {
  description = "Path to the build configuration file"
  type        = string
  default     = "cloudbuild.yaml"
}

variable "service_account" {
  description = "Service account to use for the build"
  type        = string
  default     = ""
}

variable "substitutions" {
  description = "Substitution variables for the build"
  type        = map(string)
  default     = {}
}

variable "include_build_logs" {
  description = "Whether to include build logs"
  type        = string
  default     = "INCLUDE_BUILD_LOGS_WITH_STATUS"
  validation {
    condition = contains([
      "INCLUDE_BUILD_LOGS_UNSPECIFIED",
      "INCLUDE_BUILD_LOGS_WITH_STATUS",
      "INCLUDE_BUILD_LOGS_WITH_SYNC"
    ], var.include_build_logs)
    error_message = "Invalid include_build_logs value."
  }
}

variable "disabled" {
  description = "Whether the trigger is disabled"
  type        = bool
  default     = false
}


variable "approval_required" {
  description = "Whether manual approval is required"
  type        = bool
  default     = false
}
