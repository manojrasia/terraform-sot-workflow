variable "project_id" {
  description = "GCP project ID for all managed resources."
  type        = string
}

variable "enabled_api_services" {
  description = "Google APIs to enable in the project."
  type        = list(string)
  default     = []
}

variable "standard_role_bindings" {
  description = "Standard project IAM roles mapped to principal objects."
  type = map(list(object({
    principal = string
  })))
  default = {}
}

variable "service_accounts" {
  description = "Logical service account names mapped to their descriptions."
  type        = map(string)
}

variable "service_accounts_role_bindings_version" {
  description = "Schema version for service account IAM role bindings."
  type        = number
  default     = 1
}

variable "service_accounts_role_bindings" {
  description = "Service account keys mapped to role and member bindings."
  type = map(list(object({
    role    = string
    members = list(string)
  })))
  default = {}
}
