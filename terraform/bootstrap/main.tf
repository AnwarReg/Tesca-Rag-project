# Look up the current AWS account so we can build a globally-unique bucket name.
data "aws_caller_identity" "current" {}

locals {
  state_bucket = "${var.project}-tfstate-${data.aws_caller_identity.current.account_id}"
  lock_table   = "${var.project}-tflock"
}

# --- S3 bucket that will hold the Terraform state file ---
resource "aws_s3_bucket" "state" {
  bucket = local.state_bucket
}

# Keep every version of the state file, so a bad apply can be rolled back.
resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration {
    status = "Enabled"
  }
}

# Encrypt state at rest — it can contain secrets (like the DB password).
resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# State must never be public — block all public access.
resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# --- DynamoDB table for state locking ---
resource "aws_dynamodb_table" "lock" {
  name         = local.lock_table
  billing_mode = "PAY_PER_REQUEST" # no capacity to manage; pay per request
  hash_key     = "LockID"          # the S3 backend requires this exact key name

  attribute {
    name = "LockID"
    type = "S" # S = string
  }
}
