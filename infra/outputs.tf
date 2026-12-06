output "resource_group" {
  value = azurerm_resource_group.main.name
}

output "acr_name" {
  value = azurerm_container_registry.main.name
}

output "acr_login_server" {
  value = azurerm_container_registry.main.login_server
}

output "container_app_name" {
  value = azurerm_container_app.main.name
}

output "app_url" {
  description = "Default HTTPS URL of the app (before the custom domain)."
  value       = "https://${azurerm_container_app.main.ingress[0].fqdn}"
}

output "dns_cname_target" {
  description = "Namecheap CNAME record: host 'app', value = this."
  value       = azurerm_container_app.main.ingress[0].fqdn
}

output "dns_txt_verification" {
  description = "Namecheap TXT record: host 'asuid.app', value = this."
  value       = azurerm_container_app.main.custom_domain_verification_id
  # Azure marks this as sensitive. It isn't really secret (it ends up in public
  # DNS), but Terraform needs us to confirm. `terraform output -raw` still shows it.
  sensitive = true
}

output "jenkins_url" {
  value = "http://${azurerm_public_ip.jenkins.ip_address}:8080"
}

output "jenkins_ssh" {
  value = "ssh azureuser@${azurerm_public_ip.jenkins.ip_address}"
}

output "jenkinsfile_environment" {
  description = "Paste these values into the environment block at the top of the Jenkinsfile."
  value       = <<-EOT
    ACR_NAME       = '${azurerm_container_registry.main.name}'
    RESOURCE_GROUP = '${azurerm_resource_group.main.name}'
    CONTAINER_APP  = '${azurerm_container_app.main.name}'
  EOT
}
