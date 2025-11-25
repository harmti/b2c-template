output "connection_name" {
  description = "Cloud SQL instance connection name"
  value       = google_sql_database_instance.main.connection_name
}

output "database_name" {
  description = "Database name"
  value       = google_sql_database.main.name
}

output "instance_name" {
  description = "Cloud SQL instance name"
  value       = google_sql_database_instance.main.name
}

output "private_ip_address" {
  description = "Private IP address of the Cloud SQL instance"
  value       = google_sql_database_instance.main.private_ip_address
}

output "database_user" {
  description = "Database user name"
  value       = google_sql_user.app_user.name
}

output "secret_name" {
  description = "Name of the secret containing the database connection string"
  value       = google_secret_manager_secret.db_connection.secret_id
}
