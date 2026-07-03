data "aws_caller_identity" "current" {}

# --- Bucket that stores raw uploaded documents ---
resource "aws_s3_bucket" "documents" {
  bucket = "${var.project}-docs-${data.aws_caller_identity.current.account_id}"
  tags   = { Name = "${var.project}-docs" }
}

# Documents are private — block all public access.
resource "aws_s3_bucket_public_access_block" "documents" {
  bucket                  = aws_s3_bucket.documents.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Encrypt objects at rest.
resource "aws_s3_bucket_server_side_encryption_configuration" "documents" {
  bucket = aws_s3_bucket.documents.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}
