variable "project_id" {
  description = "The GCP project ID"
  type        = string
}

variable "service_accounts" {
  description = "Map of service accounts to create"
  type = map(object({
    account_id   = string
    display_name = string
    description  = string
  }))
  default = {}
}

variable "project_iam_bindings" {
  description = "Map of project IAM bindings"
  type = map(object({
    role   = string
    member = string
  }))
  default = {}
}
