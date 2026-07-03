# --- Subnet group: RDS lives across the two private subnets (must span 2 AZs) ---
resource "aws_db_subnet_group" "main" {
  name       = "${var.project}-db-subnet-group"
  subnet_ids = [aws_subnet.private_a.id, aws_subnet.private_b.id]
  tags       = { Name = "${var.project}-db-subnet-group" }
}

# --- PostgreSQL instance (the app enables pgvector at startup) ---
resource "aws_db_instance" "main" {
  identifier     = "${var.project}-db"
  engine         = "postgres"
  engine_version = "16"
  instance_class = var.db_instance_class

  allocated_storage = 20 # GB (free-tier ceiling)
  storage_encrypted = true

  db_name  = var.db_name
  username = var.db_username
  password = var.db_password

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.rds.id]
  publicly_accessible    = false # no public endpoint — private subnets only

  multi_az            = false # single-AZ to stay in free tier (warmup)
  skip_final_snapshot = true  # don't block `destroy` on a final snapshot
  deletion_protection = false # allow `terraform destroy`

  tags = { Name = "${var.project}-db" }
}
