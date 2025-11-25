output "service_account_emails" {
  description = "Email addresses of created service accounts"
  value = {
    for name, sa in google_service_account.service_accounts : name => sa.email
  }
}

output "service_account_ids" {
  description = "IDs of created service accounts"
  value = {
    for name, sa in google_service_account.service_accounts : name => sa.id
  }
}

output "service_account_names" {
  description = "Names of created service accounts"
  value = {
    for name, sa in google_service_account.service_accounts : name => sa.name
  }
}
