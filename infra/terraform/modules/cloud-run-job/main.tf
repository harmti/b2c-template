terraform {
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

resource "google_cloud_run_v2_job" "job" {
  project  = var.project_id
  name     = var.job_name
  location = var.region

  template {
    parallelism = var.parallelism
    task_count  = var.task_count

    template {
      service_account = var.service_account_email
      max_retries     = var.max_retries

      containers {
        image = var.image

        resources {
          limits = {
            cpu    = var.cpu_limit
            memory = var.memory_limit
          }
        }

        # Environment variables
        dynamic "env" {
          for_each = var.env_vars
          content {
            name  = env.key
            value = env.value
          }
        }

        # Environment variables from secrets
        dynamic "env" {
          for_each = var.env_secrets
          content {
            name = env.key
            value_source {
              secret_key_ref {
                secret  = env.value.secret
                version = env.value.version
              }
            }
          }
        }

        # Volume mounts
        dynamic "volume_mounts" {
          for_each = var.volume_mounts
          content {
            name       = volume_mounts.value.name
            mount_path = volume_mounts.value.mount_path
          }
        }
      }

      # Volumes
      dynamic "volumes" {
        for_each = var.secret_volumes
        content {
          name = volumes.value.name
          secret {
            secret = volumes.value.secret
            dynamic "items" {
              for_each = volumes.value.items
              content {
                version = items.value.version
                path    = items.value.path
              }
            }
          }
        }
      }
    }
  }
}

# Cloud Scheduler Job (optional)
resource "google_cloud_scheduler_job" "scheduler" {
  count = var.create_scheduler ? 1 : 0

  project   = var.project_id
  name      = var.scheduler_name
  region    = var.region
  schedule  = var.schedule
  time_zone = var.time_zone

  http_target {
    http_method = "POST"
    uri         = "https://${var.region}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${var.project_id}/jobs/${google_cloud_run_v2_job.job.name}:run"

    oauth_token {
      service_account_email = var.service_account_email
    }

    body = base64encode(jsonencode(var.scheduler_body))
  }

  retry_config {
    retry_count          = var.scheduler_retry_count
    max_retry_duration   = var.scheduler_max_retry_duration
    max_backoff_duration = var.scheduler_max_backoff_duration
    min_backoff_duration = var.scheduler_min_backoff_duration
    max_doublings        = var.scheduler_max_doublings
  }
}
