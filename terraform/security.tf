# --- EC2 / ECS host firewall ---
resource "aws_security_group" "ec2" {
  name        = "${var.project}-ec2-sg"
  description = "Allow HTTP and SSH to the app host"
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "HTTP (the API)"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "SSH (warmup: open to all; restrict to your IP for real use)"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "All outbound (ECR, Gemini, Clerk, S3, etc.)"
    from_port   = 0
    to_port     = 0
    protocol    = "-1" # -1 = every protocol
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "${var.project}-ec2-sg" }
}

# --- RDS firewall: only the EC2 host may connect ---
resource "aws_security_group" "rds" {
  name        = "${var.project}-rds-sg"
  description = "Allow PostgreSQL only from the EC2 host"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "PostgreSQL from the EC2 security group"
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.ec2.id] # SG-to-SG, not a CIDR range
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "${var.project}-rds-sg" }
}
