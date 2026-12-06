# Create the Azure resources with Terraform

Before you start: Azure account created, the **$10 budget alert** set (see the plan),
and `az`, `terraform`, `docker` installed.

Everything here runs on your Mac. Terraform asks before it changes anything:
read the plan it prints, then type `yes`.

## 1. Log in and prepare (once)

```bash
az login
az account show --query "{name:name, id:id}" -o table   # is this the right subscription?
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)   # Terraform reads this

# Let your subscription use these Azure services (takes a minute or two)
for ns in Microsoft.App Microsoft.OperationalInsights Microsoft.DBforPostgreSQL \
          Microsoft.ContainerRegistry Microsoft.Compute Microsoft.Network Microsoft.Storage \
          Microsoft.ManagedIdentity; do
  az provider register --namespace $ns
done

# An SSH key for logging in to the Jenkins VM (skip if ~/.ssh/id_ed25519.pub exists)
ssh-keygen -t ed25519
```

`ARM_SUBSCRIPTION_ID` only lasts for this terminal window. Set it again in a new one.

**Region.** Everything defaults to `swedencentral`. Some popular regions (West Europe,
for example) refuse new free accounts with "The selected region is currently not
accepting new customers". To use a different region, set it once and both Terraform
folders pick it up:

```bash
export TF_VAR_location=swedencentral   # or another region that accepts you
```

## 2. Storage for Terraform's state (once)

Terraform remembers what it created in a "state" file. We keep it in Azure so it's
safe and not on just one laptop.

```bash
cd infra/bootstrap
terraform init
terraform apply
terraform output -raw backend_config > ../backend.hcl
cd ..
```

## 3. Your settings

```bash
cp terraform.tfvars.example terraform.tfvars
```

Edit `terraform.tfvars`: set `my_ip` to your home IP ("what is my ip" in a search engine)
and the region. Both `terraform.tfvars` and `backend.hcl` are git-ignored.

## 4. Create the registry first

The Container App needs an image to start with, but the registry that holds the image
doesn't exist yet. So we create the registry on its own first. `-target` tells
Terraform "only this resource (and what it depends on)". Terraform will warn that
`-target` is for exceptional cases; this is one.

```bash
terraform init -backend-config=backend.hcl
terraform apply -target=azurerm_container_registry.main
```

## 5. First manual deploy: push the first image

```bash
ACR=$(terraform output -raw acr_name)
az acr login --name $ACR
cd ..
# --platform linux/amd64: your Mac is ARM, Azure runs x86. Without this, the app won't start.
docker build --platform linux/amd64 -t $ACR.azurecr.io/flashcard:initial .
docker push $ACR.azurecr.io/flashcard:initial
cd infra
```

## 6. Create everything else

```bash
terraform apply
```

This creates the database (the slowest part, around 10 minutes), the Container App,
and the Jenkins VM. Then:

```bash
terraform output app_url
```

Open that URL. The first load can take ~10 seconds while the app wakes up from zero.
Hour 4 milestone done: the app works on Azure.

If Azure says a size or service is not available in your region ("location is
restricted" or "not accepting new customers"), pick another region with
`export TF_VAR_location=...` and apply again.

If only the database fails with "We do not have sufficient capacity for the requested
compute size", keep the app where it is and move just the database:
`export TF_VAR_postgres_location=northeurope` (or another nearby region), then apply again.

## 7. Custom domain: app.mertrasna.com

```bash
terraform output dns_cname_target       # Namecheap CNAME, host "app"
terraform output dns_txt_verification   # Namecheap TXT, host "asuid.app"
```

Add the two records in Namecheap (step-by-step in the plan doc), wait until
`nslookup app.mertrasna.com` shows the `azurecontainerapps.io` name, then:

```bash
RG=$(terraform output -raw resource_group)
APP=$(terraform output -raw container_app_name)
ENV_NAME=cae-flashcard
az containerapp hostname add  -n $APP -g $RG --hostname app.mertrasna.com
az containerapp hostname bind -n $APP -g $RG --hostname app.mertrasna.com \
  --environment $ENV_NAME --validation-method CNAME
```

The free certificate can take up to ~20 minutes. We do this step with `az`, not
Terraform, because the certificate needs the DNS records to exist first.

## 7b. Logins

Add your admin email and Google OAuth values to `terraform.tfvars` and apply again.
Step by step in [AUTH.md](AUTH.md).

## 8. A login for Jenkins (service principal)

Jenkins needs its own Azure login, limited to this one resource group:

```bash
az ad sp create-for-rbac --name sp-flashcard-jenkins --role Contributor \
  --scopes $(az group show -n rg-flashcard --query id -o tsv)
```

The output contains `appId`, `password` and `tenant`. **The password is a secret**:
paste it straight into Jenkins (see [JENKINS.md](JENKINS.md)) and nowhere else. If it
leaks, run `az ad sp credential reset --id <appId>` to replace it.

## Pausing and deleting

```bash
# Stop the Jenkins VM when you're not using it (the app keeps running)
az vm deallocate -g rg-flashcard -n vm-flashcard-jenkins
az vm start      -g rg-flashcard -n vm-flashcard-jenkins

# Delete everything the app uses
terraform destroy
```

`terraform destroy` doesn't touch the state storage in `rg-flashcard-tfstate`
(it costs cents). Delete it with `cd bootstrap && terraform destroy` if you're done for good.
