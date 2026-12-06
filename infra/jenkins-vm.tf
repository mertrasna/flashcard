# A small Linux VM that runs Jenkins in Docker.
# Standard_B2ats_v2 (2 vCPU, 1 GiB RAM) + a 64 GB Premium SSD are free for
# 12 months on a new account. The public IP is the one thing you pay for (~$4/month).
# Only YOUR IP can reach it (SSH on 22, Jenkins on 8080).

resource "azurerm_virtual_network" "jenkins" {
  name                = "vnet-${local.name}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  address_space       = ["10.10.0.0/16"]
  tags                = local.tags
}

resource "azurerm_subnet" "jenkins" {
  name                 = "snet-jenkins"
  resource_group_name  = azurerm_resource_group.main.name
  virtual_network_name = azurerm_virtual_network.jenkins.name
  address_prefixes     = ["10.10.1.0/24"]
}

resource "azurerm_public_ip" "jenkins" {
  name                = "pip-${local.name}-jenkins"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  allocation_method   = "Static"
  sku                 = "Standard"
  tags                = local.tags
}

# Network security group = the VM's firewall.
resource "azurerm_network_security_group" "jenkins" {
  name                = "nsg-${local.name}-jenkins"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  tags                = local.tags

  security_rule {
    name                       = "ssh-from-my-ip"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "22"
    source_address_prefix      = "${var.my_ip}/32"
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "jenkins-from-my-ip"
    priority                   = 110
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "8080"
    source_address_prefix      = "${var.my_ip}/32"
    destination_address_prefix = "*"
  }
  # Everything else inbound is denied by Azure's default rules.
}

resource "azurerm_network_interface" "jenkins" {
  name                = "nic-${local.name}-jenkins"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  tags                = local.tags

  ip_configuration {
    name                          = "internal"
    subnet_id                     = azurerm_subnet.jenkins.id
    private_ip_address_allocation = "Dynamic"
    public_ip_address_id          = azurerm_public_ip.jenkins.id
  }
}

resource "azurerm_network_interface_security_group_association" "jenkins" {
  network_interface_id      = azurerm_network_interface.jenkins.id
  network_security_group_id = azurerm_network_security_group.jenkins.id
}

resource "azurerm_linux_virtual_machine" "jenkins" {
  name                  = "vm-${local.name}-jenkins"
  resource_group_name   = azurerm_resource_group.main.name
  location              = azurerm_resource_group.main.location
  size                  = var.jenkins_vm_size
  admin_username        = "azureuser"
  network_interface_ids = [azurerm_network_interface.jenkins.id]
  tags                  = local.tags

  # SSH key login only; password login is disabled.
  disable_password_authentication = true
  admin_ssh_key {
    username   = "azureuser"
    public_key = file(pathexpand(var.ssh_public_key_path))
  }

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "Premium_LRS" # the free tier covers a 64 GB Premium SSD (P6)
    disk_size_gb         = 64
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "ubuntu-24_04-lts"
    sku       = "server"
    version   = "latest"
  }

  # cloud-init runs once on first boot: adds swap, installs Docker,
  # and starts the Jenkins container from the files in ../jenkins.
  custom_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", {
    jenkins_dockerfile = file("${path.module}/../jenkins/Dockerfile")
    jenkins_compose    = file("${path.module}/../jenkins/docker-compose.yml")
  }))

  lifecycle {
    # Changing cloud-init would rebuild the VM (and wipe Jenkins). Don't.
    ignore_changes = [custom_data]
  }
}
