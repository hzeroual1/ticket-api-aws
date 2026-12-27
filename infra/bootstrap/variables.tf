variable "region" {
  type    = string
  default = "eu-central-1"
}

variable "budget_email" {
  description = "Address that receives the budget alerts."
  type        = string
}

variable "github_subject_prefix" {
  description = <<-EOT
    Start of the OIDC "sub" claim for this repo. Repos created after 15 July 2026 include the
    numeric IDs: repo:OWNER@OWNER_ID/REPO@REPO_ID
  EOT
  type        = string

  validation {
    condition     = can(regex("^repo:[^/*]+/[^:*]+$", var.github_subject_prefix))
    error_message = "Expected repo:OWNER@ID/REPO@ID without wildcards."
  }
}
