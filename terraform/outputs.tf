output "project_id" {
  description = "GCP project ID managed by this configuration."
  value       = var.project_id
}

output "enabled_apis" {
  description = "APIs managed by this configuration."
  value       = { for key, api in google_project_service.enabled_apis : key => api.service }
}

output "managed_service_accounts" {
  description = "Google service accounts created by this configuration."
  value = {
    for key, account in google_service_account.managed : key => {
      email     = account.email
      name      = account.name
      project   = account.project
      unique_id = account.unique_id
    }
  }
}

output "project_iam_members" {
  description = "Project IAM member bindings managed from project_roles."
  value = {
    for key, binding in google_project_iam_member.standard_role_bindings : key => {
      project = binding.project
      role    = binding.role
      member  = binding.member
    }
  }
}
