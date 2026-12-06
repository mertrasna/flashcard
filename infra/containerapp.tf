# Azure Container Apps runs our Docker image without us managing servers.
# It scales to zero replicas when nobody visits, so it stays in the free grant.

# Log Analytics collects the app's logs (first 5 GB a month are free).
resource "azurerm_log_analytics_workspace" "main" {
  name                = "log-${local.name}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  sku                 = "PerGB2018"
  retention_in_days   = 30
  tags                = local.tags
}

# The "environment" is the shared home for one or more container apps.
resource "azurerm_container_app_environment" "main" {
  name                       = "cae-${local.name}"
  resource_group_name        = azurerm_resource_group.main.name
  location                   = azurerm_resource_group.main.location
  logs_destination           = "log-analytics" # required in azurerm 5.x to send logs to the workspace
  log_analytics_workspace_id = azurerm_log_analytics_workspace.main.id
  tags                       = local.tags
}

# An identity for the app, allowed to pull images from our registry.
# This replaces a registry username/password.
resource "azurerm_user_assigned_identity" "app" {
  name                = "id-${local.name}-app"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  tags                = local.tags
}

resource "azurerm_role_assignment" "app_acr_pull" {
  scope                = azurerm_container_registry.main.id
  role_definition_name = "AcrPull"
  principal_id         = azurerm_user_assigned_identity.app.principal_id
}

resource "azurerm_container_app" "main" {
  name                         = "ca-${local.name}"
  resource_group_name          = azurerm_resource_group.main.name
  container_app_environment_id = azurerm_container_app_environment.main.id
  revision_mode                = "Single"
  tags                         = local.tags

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.app.id]
  }

  registry {
    server   = azurerm_container_registry.main.login_server
    identity = azurerm_user_assigned_identity.app.id
  }

  # Secrets are stored encrypted by Azure and exposed to the app as env vars.
  secret {
    name  = "database-url"
    value = local.database_url
  }

  # Only added once you've put the Google secret in terraform.tfvars
  # (Azure doesn't allow an empty secret).
  dynamic "secret" {
    for_each = var.google_client_secret == "" ? [] : [1]
    content {
      name  = "google-client-secret"
      value = var.google_client_secret
    }
  }

  ingress {
    external_enabled = true # reachable from the internet over HTTPS
    target_port      = 8000
    transport        = "auto"
    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  template {
    min_replicas = 0 # scale to zero when idle = free
    max_replicas = 1

    container {
      name = "app"
      # The first image is the one you push by hand before the full apply
      # (see docs/AZURE.md). After that, Jenkins sets the image on every deploy.
      image  = "${azurerm_container_registry.main.login_server}/flashcard:${var.initial_image_tag}"
      cpu    = 0.25
      memory = "0.5Gi"

      env {
        name        = "DATABASE_URL"
        secret_name = "database-url"
      }

      # Login settings (see backend/app/config.py). These aren't secret.
      env {
        name  = "PUBLIC_URL"
        value = var.public_url
      }
      env {
        name  = "ADMIN_EMAIL"
        value = var.admin_email
      }
      env {
        name  = "GOOGLE_CLIENT_ID"
        value = var.google_client_id
      }
      dynamic "env" {
        for_each = var.google_client_secret == "" ? [] : [1]
        content {
          name        = "GOOGLE_CLIENT_SECRET"
          secret_name = "google-client-secret"
        }
      }
    }
  }

  lifecycle {
    # After the first apply, Jenkins owns the image tag. Without this,
    # every `terraform apply` would roll the app back to the placeholder.
    ignore_changes = [template[0].container[0].image]
  }

  depends_on = [azurerm_role_assignment.app_acr_pull]
}
