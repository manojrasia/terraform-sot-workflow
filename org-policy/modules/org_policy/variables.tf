variable "parent" {
  description = "Resource that owns the policies: organizations/ID, folders/ID or projects/ID."
  type        = string

  validation {
    condition     = can(regex("^(organizations|folders|projects)/[A-Za-z0-9_-]+$", var.parent))
    error_message = "parent must look like organizations/123456789012, folders/123456789012 or projects/my-project-id."
  }
}

variable "boolean_policies" {
  description = "Boolean constraints. Key is the constraint name without the 'constraints/' prefix, e.g. compute.requireOsLogin. Entries with enabled = false are ignored."
  type = map(object({
    enforce     = bool
    enabled     = optional(bool, true)
    description = optional(string, "")
  }))
  default = {}

  validation {
    condition     = alltrue([for k in keys(var.boolean_policies) : can(regex("^(custom\\.)?[A-Za-z0-9.]+$", k))])
    error_message = "Constraint names must not include the 'constraints/' prefix (use compute.requireOsLogin, not constraints/compute.requireOsLogin)."
  }
}

variable "list_policies" {
  description = <<-EOT
    List constraints. Key is the constraint name without the 'constraints/' prefix.
    Use exactly one of: allow_all, deny_all, or allowed_values/denied_values.
    inherit_from_parent merges the parent's values with these (only valid with allowed/denied values).
  EOT
  type = map(object({
    allowed_values      = optional(list(string), [])
    denied_values       = optional(list(string), [])
    allow_all           = optional(bool, false)
    deny_all            = optional(bool, false)
    inherit_from_parent = optional(bool, false)
    enabled             = optional(bool, true)
    description         = optional(string, "")
  }))
  default = {}

  validation {
    condition     = alltrue([for k in keys(var.list_policies) : can(regex("^(custom\\.)?[A-Za-z0-9.]+$", k))])
    error_message = "Constraint names must not include the 'constraints/' prefix."
  }

  validation {
    condition = alltrue([
      for p in values(var.list_policies) : !p.enabled ||
      (p.allow_all ? 1 : 0) + (p.deny_all ? 1 : 0) + ((length(p.allowed_values) + length(p.denied_values)) > 0 ? 1 : 0) == 1
    ])
    error_message = "Each list policy must set exactly one of allow_all, deny_all, or allowed_values/denied_values."
  }

  validation {
    condition     = alltrue([for p in values(var.list_policies) : !(p.inherit_from_parent && (p.allow_all || p.deny_all))])
    error_message = "inherit_from_parent cannot be combined with allow_all or deny_all."
  }
}
