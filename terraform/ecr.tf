# --- Private registry that stores the app's Docker image ---
resource "aws_ecr_repository" "app" {
  name                 = "${var.project}-app"
  image_tag_mutability = "MUTABLE"
  force_delete         = true # let `terraform destroy` remove it even with images inside

  image_scanning_configuration {
    scan_on_push = true # free basic vulnerability scan on each push
  }

  tags = { Name = "${var.project}-app" }
}
