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
