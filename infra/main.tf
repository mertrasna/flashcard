# Everything for the app lives in one resource group, so the Azure portal
# shows it all in one place and `terraform destroy` removes it all.

resource "random_string" "suffix" {
  # Some Azure names (registry, database server) must be unique worldwide.
  length  = 5
  upper   = false
  special = false
}

locals {
  name   = var.prefix
  unique = "${var.prefix}${random_string.suffix.result}"
  tags = {
    project    = "flashcard"
    managed_by = "terraform"
  }
}

resource "azurerm_resource_group" "main" {
  name     = "rg-${local.name}"
  location = var.location
  tags     = local.tags
}
