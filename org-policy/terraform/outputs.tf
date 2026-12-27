output "baseline_policy_names" {
  description = "Policies managed by this configuration."
  value       = module.baseline.policy_names
}

output "service_account_emails" {
  description = "Emails of service accounts created by this configuration."
  value       = { for k, sa in google_service_account.this : k => sa.email }
}
