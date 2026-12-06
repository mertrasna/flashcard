# ---------------------------------------------------------------------------
# Bootstrap: a storage account that holds Terraform's "state" file.
#
# Terraform keeps a state file that records which Azure resources it created.
# Keeping it in Azure (not on your laptop) means you don't lose it, and Jenkins
# or another machine could use it later. This folder is run ONCE, by hand, and
# keeps its own small state locally (bootstrap/terraform.tfstate, git-ignored).
#
#   cd infra/bootstrap
#   terraform init
#   terraform apply
#   terraform output -raw backend_config > ../backend.hcl
# ---------------------------------------------------------------------------

terraform {
  required_version = ">= 1.9"
  required_providers {
    azurerm = { source = "hashicorp/azurerm", version = "~> 5.16" }
    random  = { source = "hashicorp/random", version = "~> 3.9" }
  }
}

provider "azurerm" {
  features {}
  # The subscription comes from `az login` / the ARM_SUBSCRIPTION_ID variable.
}

# Set the region once for both folders with:  export TF_VAR_location=swedencentral
variable "location" {
  type    = string
  default = "swedencentral"
}

resource "random_string" "suffix" {
  length  = 6
  upper   = false
  special = false
}

resource "azurerm_resource_group" "tfstate" {
  name     = "rg-flashcard-tfstate"
  location = var.location
}

# Storage account names must be globally unique, 3-24 lowercase letters/digits.
resource "azurerm_storage_account" "tfstate" {
  name                            = "flashcardtf${random_string.suffix.result}"
  resource_group_name             = azurerm_resource_group.tfstate.name
  location                        = azurerm_resource_group.tfstate.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS" # cheapest; costs cents a month
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
}

resource "azurerm_storage_container" "tfstate" {
  name                  = "tfstate"
  storage_account_id    = azurerm_storage_account.tfstate.id
  container_access_type = "private"
}

output "backend_config" {
  description = "Contents for infra/backend.hcl"
  value       = <<-EOT
    resource_group_name  = "${azurerm_resource_group.tfstate.name}"
    storage_account_name = "${azurerm_storage_account.tfstate.name}"
    container_name       = "${azurerm_storage_container.tfstate.name}"
    key                  = "flashcard.tfstate"
  EOT
}
