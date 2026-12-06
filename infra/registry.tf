# Azure Container Registry (ACR): a private Docker Hub for our images.
# Jenkins pushes images here; the Container App pulls them from here.
# Standard SKU is free for 12 months on a new account (Basic is cheapest after).

resource "azurerm_container_registry" "main" {
  name                = "acr${local.unique}" # letters and digits only
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  sku                 = "Standard"
  admin_enabled       = false # no shared admin password; we use identities instead
  tags                = local.tags
}
