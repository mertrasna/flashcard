terraform {
  required_version = ">= 1.9"

  required_providers {
    azurerm = { source = "hashicorp/azurerm", version = "~> 5.16" }
    random  = { source = "hashicorp/random", version = "~> 3.9" }
  }

  # State lives in the storage account made by infra/bootstrap.
  # The names come from backend.hcl:  terraform init -backend-config=backend.hcl
  backend "azurerm" {}
}

provider "azurerm" {
  features {
    resource_group {
      # Let `terraform destroy` remove the group even if Azure added
      # something inside it on its own.
      prevent_deletion_if_contains_resources = false
    }
  }
  # The subscription comes from `az login` / the ARM_SUBSCRIPTION_ID variable.
}
