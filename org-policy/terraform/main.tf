module "baseline" {
  source = "../modules/org_policy"

  parent           = "projects/${var.target_project_id}"
  boolean_policies = var.boolean_policies
  list_policies    = var.list_policies
}
