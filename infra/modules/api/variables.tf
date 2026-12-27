variable "environment" {
  description = "Environment name, e.g. dev or prod."
  type        = string
}

variable "name" {
  description = "Name of the table, function and API."
  type        = string
}

variable "package_dir" {
  description = "Folder with the unzipped Lambda package (see scripts/build_lambda.py)."
  type        = string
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

variable "throttle_rate" {
  description = "Requests per second."
  type        = number
  default     = 50
}

variable "throttle_burst" {
  type    = number
  default = 100
}
