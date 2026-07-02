output "state_bucket" {
  description = "S3 bucket that holds Terraform state (used by the main config's backend)."
  value       = aws_s3_bucket.state.id
}

output "lock_table" {
  description = "DynamoDB table used for state locking (used by the main config's backend)."
  value       = aws_dynamodb_table.lock.name
}
