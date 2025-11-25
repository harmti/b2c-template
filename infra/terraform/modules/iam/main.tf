terraform {
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

# Service Accounts
resource "google_service_account" "service_accounts" {
  for_each = var.service_accounts

  project      = var.project_id
  account_id   = each.value.account_id
  display_name = each.value.display_name
  description  = each.value.description
}

# Project IAM bindings
resource "google_project_iam_member" "project_bindings" {
  for_each = var.project_iam_bindings

  project = var.project_id
  role    = each.value.role
  member  = each.value.member
}
