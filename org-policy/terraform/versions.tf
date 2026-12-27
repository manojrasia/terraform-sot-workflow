terraform {
  required_version = ">= 1.5.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 6.0, < 7.0"
    }
  }

  backend "gcs" {
    bucket = "terraform-state-buckets-svc"
    prefix = "org-policy/terraform.tfstate"
  }
}

# The Org Policy API is quota/billed against a project, so user_project_override
# and billing_project are required when authenticating as a service account.
provider "google" {
  user_project_override = true
  billing_project       = var.quota_project_id
}
