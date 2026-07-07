variable "region" {
  description = "AWS region for all resources."
  type        = string
  default     = "us-east-1"
}

variable "project" {
  description = "Prefix used when naming resources."
  type        = string
  default     = "tesca-rag"
}

variable "db_name" {
  description = "Name of the application database."
  type        = string
  default     = "tesca"
}

variable "db_username" {
  description = "Master username for the RDS PostgreSQL instance."
  type        = string
  default     = "tesca"
}

variable "db_password" {
  description = "Master password for RDS. Supply via a gitignored tfvars file or TF_VAR_db_password."
  type        = string
  sensitive   = true

  validation {
    condition     = length(var.db_password) >= 8
    error_message = "db_password must be at least 8 characters (RDS requirement)."
  }
}

variable "db_instance_class" {
  description = "RDS instance size."
  type        = string
  default     = "db.t3.micro" # free-tier eligible
}

variable "ec2_instance_type" {
  description = "EC2 instance size for the ECS container host."
  type        = string
  default     = "t3.micro" # free-tier eligible
}

# --- Application config injected into the container ---
variable "gemini_api_key" {
  description = "Google Gemini API key for embeddings + generation."
  type        = string
  sensitive   = true
}

variable "clerk_issuer" {
  description = "Clerk issuer URL (must match the token 'iss' claim)."
  type        = string
}

variable "clerk_jwks_url" {
  description = "Clerk JWKS URL used to validate JWTs."
  type        = string
}

variable "frontend_origin" {
  description = "Browser origin allowed by CORS."
  type        = string
  default     = "http://localhost:5173"
}

variable "github_repo" {
  description = "GitHub repo (owner/name) allowed to assume the deploy role via OIDC."
  type        = string
  default     = "AnwarReg/Tesca-Rag-project"
}
