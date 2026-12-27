variable "environment" {
  type = string

  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "environment must be dev or prod."
  }
}

variable "log_retention_days" {
  type = number
}

variable "point_in_time_recovery" {
  type = bool
}

variable "deletion_protection" {
  type = bool
}
