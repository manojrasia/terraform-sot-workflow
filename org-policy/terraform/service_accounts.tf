resource "google_service_account" "this" {
  for_each = var.service_accounts

  project      = var.target_project_id
  account_id   = each.key
  display_name = each.key
  description  = each.value
}

locals {
  # "sa:<key>" in the SOT resolves to the email of the account created above.
  sa_member_refs = { for k, sa in google_service_account.this : "sa:${k}" => "serviceAccount:${sa.email}" }

  project_iam_assignments = {
    for pair in flatten([
      for role, members in var.project_iam_bindings : [
        for m in members : {
          role   = role
          member = lookup(local.sa_member_refs, m, m)
        }
      ]
    ]) : "${pair.role}|${pair.member}" => pair
  }
}

# Additive (non-authoritative) so other bindings on the project are never removed.
resource "google_project_iam_member" "this" {
  for_each = local.project_iam_assignments

  project = var.target_project_id
  role    = each.value.role
  member  = each.value.member
}
