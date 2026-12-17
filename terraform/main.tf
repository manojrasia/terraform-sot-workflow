locals {
  target_project_id = var.project_id

  standard_role_binding_assignments = flatten([
    for role, bindings in var.standard_role_bindings : [
      for binding in bindings : {
        project_id = local.target_project_id
        role       = role
        member     = binding.principal
      }
    ]
  ])

  project_role_map = {
    for item in local.standard_role_binding_assignments :
    jsonencode([item.project_id, item.role, item.member]) => item
  }

  # service_account_role_assignments and service_account_role_map are disabled
  # until service_accounts_role_bindings in the SOT is populated.

  enabled_api_map = {
    for service in var.enabled_api_services : service => service
  }
}
