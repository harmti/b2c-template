terraform {
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

resource "google_cloudbuild_trigger" "trigger" {
  project     = var.project_id
  name        = var.trigger_name
  description = var.description

  github {
    owner = var.github_owner
    name  = var.github_repo

    dynamic "push" {
      for_each = var.trigger_on == "branch" ? [1] : []
      content {
        branch = var.branch_pattern
      }
    }

    dynamic "push" {
      for_each = var.trigger_on == "tag" ? [1] : []
      content {
        tag = var.tag_pattern
      }
    }

    dynamic "pull_request" {
      for_each = var.trigger_on == "pull_request" ? [1] : []
      content {
        branch = var.branch_pattern
      }
    }
  }

  filename = var.build_config_filename

  service_account = var.service_account

  substitutions = var.substitutions

  include_build_logs = var.include_build_logs

  disabled = var.disabled

  # Note: Filter functionality should be handled by branch patterns in github block

  dynamic "approval_config" {
    for_each = var.approval_required ? [1] : []
    content {
      approval_required = true
    }
  }
}
