variable "target_project_id" {
  description = "Project that receives the baseline org policies."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.target_project_id))
    error_message = "target_project_id must be a valid GCP project ID."
  }
}

variable "quota_project_id" {
  description = "Existing project (may be the target project) with orgpolicy.googleapis.com and cloudresourcemanager.googleapis.com enabled; used for API quota/billing."
  type        = string
}

variable "boolean_policies" {
  description = "Project-level boolean constraints (constraint name without 'constraints/' prefix)."
  type = map(object({
    enforce     = bool
    enabled     = optional(bool, true)
    description = optional(string, "")
  }))
  default = {}
}

variable "list_policies" {
  description = "Project-level list constraints (constraint name without 'constraints/' prefix)."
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
}

variable "service_accounts" {
  description = "Service accounts to create in the target project: account ID => description."
  type        = map(string)
  default     = {}
}

variable "project_iam_bindings" {
  description = "Project IAM role => members. Use 'sa:<key>' to reference an account from service_accounts, or serviceAccount:/group: members."
  type        = map(list(string))
  default     = {}
}
