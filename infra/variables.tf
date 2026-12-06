variable "location" {
  description = "Azure region for everything. Override once for both folders with: export TF_VAR_location=<region>"
  type        = string
  default     = "swedencentral"
}

variable "prefix" {
  description = "Short name used in every resource name."
  type        = string
  default     = "flashcard"
}

variable "my_ip" {
  description = "Your home public IP (e.g. 203.0.113.7). Only this IP can reach Jenkins and SSH."
  type        = string

  validation {
    condition     = can(cidrhost("${var.my_ip}/32", 0))
    error_message = "my_ip must be a plain IPv4 address like 203.0.113.7."
  }
}

variable "ssh_public_key_path" {
  description = "Path to the SSH public key you'll use to log in to the Jenkins VM."
  type        = string
  default     = "~/.ssh/id_ed25519.pub"
}

variable "jenkins_vm_size" {
  description = "Standard_B2ats_v2 is in the 12-month free tier. Bigger sizes cost money."
  type        = string
  default     = "Standard_B2ats_v2"
}

variable "postgres_location" {
  description = "Region for the database only. Empty = same as location. Use this when the main region has no capacity for the free B1MS size: export TF_VAR_postgres_location=<region>"
  type        = string
  default     = ""
}

variable "postgres_sku" {
  description = "B_Standard_B1ms with 32 GB is in the 12-month free tier. Bigger sizes cost money."
  type        = string
  default     = "B_Standard_B1ms"
}

variable "initial_image_tag" {
  description = "Tag of the image you push by hand before the first full apply."
  type        = string
  default     = "initial"
}

# ---------- Login ----------

variable "public_url" {
  description = "The address people use for the app. Google sends users back to <public_url>/api/auth/google/callback."
  type        = string
  default     = "https://app.mertrasna.com"
}

variable "admin_email" {
  description = "Your Google account's email. Signing in with Google as this address makes you admin."
  type        = string
  default     = ""
}

variable "google_client_id" {
  description = "OAuth client ID from Google Cloud (ends in .apps.googleusercontent.com). Empty = Google sign-in off."
  type        = string
  default     = ""
}

variable "google_client_secret" {
  description = "OAuth client secret from Google Cloud. Put it in terraform.tfvars (git-ignored), never in Git."
  type        = string
  default     = ""
  sensitive   = true # Terraform hides it in plan output
}
