output "app_url" {
  description = "Public URL of the running API (EC2 host on port 80)."
  value       = "http://${aws_instance.ecs_host.public_ip}"
}

output "ecr_repository_url" {
  description = "ECR repo to push the Docker image to (used by CI/CD)."
  value       = aws_ecr_repository.app.repository_url
}

output "ecs_cluster" {
  description = "ECS cluster name (used by CI/CD to trigger deploys)."
  value       = aws_ecs_cluster.main.name
}

output "ecs_service" {
  description = "ECS service name (used by CI/CD to force a new deployment)."
  value       = aws_ecs_service.app.name
}

output "rds_endpoint" {
  description = "RDS endpoint hostname."
  value       = aws_db_instance.main.address
}

output "documents_bucket" {
  description = "S3 bucket holding uploaded documents."
  value       = aws_s3_bucket.documents.id
}

output "github_actions_role_arn" {
  description = "ARN of the deploy role — set as the AWS_DEPLOY_ROLE_ARN GitHub secret."
  value       = aws_iam_role.github_actions.arn
}
