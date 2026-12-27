locals {
  boolean_enabled = { for k, v in var.boolean_policies : k => v if v.enabled }
  list_enabled    = { for k, v in var.list_policies : k => v if v.enabled }

  overlapping = setintersection(keys(local.boolean_enabled), keys(local.list_enabled))
}

resource "terraform_data" "no_overlap" {
  lifecycle {
    precondition {
      condition     = length(local.overlapping) == 0
      error_message = "A constraint cannot be both boolean and list: ${join(", ", local.overlapping)}."
    }
  }
}

resource "google_org_policy_policy" "boolean" {
  for_each = local.boolean_enabled

  name   = "${var.parent}/policies/${each.key}"
  parent = var.parent

  spec {
    rules {
      enforce = each.value.enforce ? "TRUE" : "FALSE"
    }
  }

  depends_on = [terraform_data.no_overlap]
}

resource "google_org_policy_policy" "list" {
  for_each = local.list_enabled

  name   = "${var.parent}/policies/${each.key}"
  parent = var.parent

  spec {
    inherit_from_parent = each.value.inherit_from_parent

    rules {
      allow_all = each.value.allow_all ? "TRUE" : null
      deny_all  = each.value.deny_all ? "TRUE" : null

      dynamic "values" {
        for_each = (!each.value.allow_all && !each.value.deny_all) ? [1] : []
        content {
          allowed_values = each.value.allowed_values
          denied_values  = each.value.denied_values
        }
      }
    }
  }

  depends_on = [terraform_data.no_overlap]
}
