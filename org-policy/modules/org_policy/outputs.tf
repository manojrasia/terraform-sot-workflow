output "policy_names" {
  description = "Full resource names of all managed policies."
  value = concat(
    [for p in google_org_policy_policy.boolean : p.name],
    [for p in google_org_policy_policy.list : p.name],
  )
}
