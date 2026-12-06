# Azure Database for PostgreSQL Flexible Server.
# B1MS with 32 GB storage is free for 12 months on a new account.

# Terraform generates the password. It is stored only in the Terraform state
# (in your private storage account) and in a Container Apps secret, never in Git.
resource "random_password" "db" {
  length  = 32
  special = false # avoids characters that would need escaping in the connection URL
}

# The database can live in a different region from the app when the main
# region runs out of free-size capacity. The app still reaches it over the
# Azure network; requests just take a few milliseconds longer.
locals {
  postgres_location = var.postgres_location != "" ? var.postgres_location : var.location
}

resource "azurerm_postgresql_flexible_server" "main" {
  # The region is part of the name: Azure keeps a server's name tied to its
  # region, so moving regions needs a new name.
  name                = "psql-${local.unique}-${local.postgres_location}"
  resource_group_name = azurerm_resource_group.main.name
  location            = local.postgres_location

  version    = "16"
  sku_name   = var.postgres_sku
  storage_mb = 32768 # 32 GB, the free-tier maximum

  administrator_login    = "flashcardadmin"
  administrator_password = random_password.db.result

  backup_retention_days         = 7
  geo_redundant_backup_enabled  = false
  public_network_access_enabled = true # protected by the firewall rule below

  tags = local.tags

  lifecycle {
    # Azure picks an availability zone; don't fight it on later applies.
    ignore_changes = [zone]
  }
}

resource "azurerm_postgresql_flexible_server_database" "app" {
  name      = "flashcard"
  server_id = azurerm_postgresql_flexible_server.main.id
  charset   = "UTF8"
  collation = "en_US.utf8"
}

# The special 0.0.0.0 rule means "allow connections from Azure services",
# which is how the Container App reaches the database. Nothing else on the
# internet can connect. (A private network would be stricter but costs more.)
resource "azurerm_postgresql_flexible_server_firewall_rule" "azure_services" {
  name             = "allow-azure-services"
  server_id        = azurerm_postgresql_flexible_server.main.id
  start_ip_address = "0.0.0.0"
  end_ip_address   = "0.0.0.0"
}

locals {
  database_url = format(
    "postgresql+psycopg://%s:%s@%s:5432/%s?sslmode=require",
    azurerm_postgresql_flexible_server.main.administrator_login,
    random_password.db.result,
    azurerm_postgresql_flexible_server.main.fqdn,
    azurerm_postgresql_flexible_server_database.app.name,
  )
}
