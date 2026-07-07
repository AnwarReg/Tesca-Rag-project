terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    # Used once, to fetch GitHub's OIDC certificate thumbprint at plan time.
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
  }

  # Remote state — created by the bootstrap config.
  # Note: backend blocks cannot use variables; values must be literals.
  backend "s3" {
    bucket         = "tesca-rag-tfstate-191022260783"
    key            = "app/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "tesca-rag-tflock"
    encrypt        = true
  }
}

provider "aws" {
  region = var.region
}
