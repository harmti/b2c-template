output "job_id" {
  description = "ID of the Cloud Run job"
  value       = google_cloud_run_v2_job.job.id
}

output "job_name" {
  description = "Name of the Cloud Run job"
  value       = google_cloud_run_v2_job.job.name
}

output "job_location" {
  description = "Location of the Cloud Run job"
  value       = google_cloud_run_v2_job.job.location
}

output "scheduler_id" {
  description = "ID of the Cloud Scheduler job (if created)"
  value       = var.create_scheduler ? google_cloud_scheduler_job.scheduler[0].id : null
}

output "scheduler_name" {
  description = "Name of the Cloud Scheduler job (if created)"
  value       = var.create_scheduler ? google_cloud_scheduler_job.scheduler[0].name : null
}
