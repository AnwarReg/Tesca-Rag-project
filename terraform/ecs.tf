# ECS-optimized Amazon Linux 2 AMI, kept current by AWS and fetched via SSM.
data "aws_ssm_parameter" "ecs_ami" {
  name = "/aws/service/ecs/optimized-ami/amazon-linux-2/recommended/image_id"
}

# --- Cluster ---
resource "aws_ecs_cluster" "main" {
  name = "${var.project}-cluster"
}

# --- EC2 host: runs the ECS agent and registers into the cluster ---
resource "aws_instance" "ecs_host" {
  ami                    = data.aws_ssm_parameter.ecs_ami.value
  instance_type          = var.ec2_instance_type
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.ec2.id]
  iam_instance_profile   = aws_iam_instance_profile.ecs_instance.name

  # Tell the ECS agent which cluster to join.
  user_data = <<-EOF
    #!/bin/bash
    echo ECS_CLUSTER=${aws_ecs_cluster.main.name} >> /etc/ecs/ecs.config
  EOF

  tags = { Name = "${var.project}-ecs-host" }
}

# --- Log group the container writes to ---
resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/${var.project}-app"
  retention_in_days = 7
}

# --- Task definition: how to run one copy of the container ---
resource "aws_ecs_task_definition" "app" {
  family                   = "${var.project}-app"
  requires_compatibilities = ["EC2"]
  network_mode             = "bridge"
  execution_role_arn       = aws_iam_role.ecs_task_execution.arn # infra: pull image + logs
  task_role_arn            = aws_iam_role.ecs_task.arn           # app: talk to S3

  container_definitions = jsonencode([{
    name      = "app"
    image     = "${aws_ecr_repository.app.repository_url}:latest"
    essential = true
    memory    = 512

    portMappings = [{
      containerPort = 80
      hostPort      = 80
    }]

    environment = [
      { name = "DATABASE_URL", value = "postgresql+psycopg2://${var.db_username}:${var.db_password}@${aws_db_instance.main.address}:5432/${var.db_name}" },
      { name = "GEMINI_API_KEY", value = var.gemini_api_key },
      { name = "CLERK_ISSUER", value = var.clerk_issuer },
      { name = "CLERK_JWKS_URL", value = var.clerk_jwks_url },
      { name = "DEV_AUTH_BYPASS", value = "false" },
      { name = "S3_BUCKET", value = aws_s3_bucket.documents.id },
      { name = "AWS_REGION", value = var.region },
      { name = "FRONTEND_ORIGIN", value = var.frontend_origin },
    ]

    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = aws_cloudwatch_log_group.app.name
        "awslogs-region"        = var.region
        "awslogs-stream-prefix" = "app"
      }
    }
  }])
}

# --- Service: keep exactly one task running on the cluster ---
resource "aws_ecs_service" "app" {
  name            = "${var.project}-service"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.app.arn
  desired_count   = 1
  launch_type     = "EC2"

  # Don't try to place the task before the host has joined the cluster.
  depends_on = [aws_instance.ecs_host]
}
