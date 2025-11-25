resource "google_sql_database_instance" "main" {
  name             = var.instance_name
  database_version = var.database_version
  region           = var.region

  settings {
    tier              = var.tier
    edition           = "ENTERPRISE"
    disk_size         = var.environment == "production" ? 50 : 20
    disk_type         = "PD_SSD"
    disk_autoresize   = true
    availability_type = var.enable_ha ? "REGIONAL" : "ZONAL"

    backup_configuration {
      enabled                        = var.enable_backup
      start_time                     = "03:00"
      point_in_time_recovery_enabled = var.environment == "production"
      transaction_log_retention_days = var.environment == "production" ? 7 : 3
    }

    maintenance_window {
      day          = 7 # Sunday
      hour         = 4
      update_track = "stable"
    }

    database_flags {
      name  = "max_connections"
      value = "100"
    }

    ip_configuration {
      ipv4_enabled = true
      ssl_mode     = "ENCRYPTED_ONLY"
    }
  }

  deletion_protection = var.environment == "production"
}

resource "google_sql_database" "main" {
  name     = "arqedb"
  instance = google_sql_database_instance.main.name
}

# Generate secure password for database user
resource "random_password" "db_password" {
  length  = 32
  special = false # Avoid URL encoding issues with special chars
  upper   = true
  lower   = true
  numeric = true
}

# Create database user with generated password
resource "google_sql_user" "app_user" {
  name     = "arqeuser"
  instance = google_sql_database_instance.main.name
  password = random_password.db_password.result

  depends_on = [google_sql_database_instance.main]
}

# Create Secret Manager secret for database connection string
resource "google_secret_manager_secret" "db_connection" {
  secret_id = "db-${var.environment}-cloudsql"

  replication {
    auto {}
  }
}

# Store the complete database connection string in the secret
resource "google_secret_manager_secret_version" "db_connection" {
  secret      = google_secret_manager_secret.db_connection.id
  secret_data = "postgresql://${google_sql_user.app_user.name}:${random_password.db_password.result}@/arqedb?host=/cloudsql/${google_sql_database_instance.main.connection_name}"

  depends_on = [
    google_sql_user.app_user,
    google_sql_database.main
  ]
}
