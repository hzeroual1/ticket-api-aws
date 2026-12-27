# The application stack. dev and prod share this code and differ only in their
# .tfvars file and state file:
#
#   terraform init -backend-config="bucket=<state bucket>" -backend-config="key=app/dev.tfstate"
#   terraform apply -var-file=dev.tfvars

terraform {
  required_version = ">= 1.10"

  backend "s3" {
    region       = "eu-central-1"
    encrypt      = true
    use_lockfile = true
  }

  required_providers {
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.6"
    }
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "aws" {
  region = "eu-central-1"

  default_tags {
    tags = {
      Project     = "ticket-api"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}

module "api" {
  source = "../modules/api"

  environment            = var.environment
  name                   = "ticket-api-${var.environment}"
  package_dir            = "${path.root}/../../build/lambda"
  log_retention_days     = var.log_retention_days
  point_in_time_recovery = var.point_in_time_recovery
  deletion_protection    = var.deletion_protection
}
