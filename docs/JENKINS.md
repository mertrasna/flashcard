# Jenkins: from empty VM to automatic deploys

## What Jenkins does here

Jenkins is a server that watches your GitHub repo and runs the steps in
`Jenkinsfile` whenever the code changes. Our pipeline:

| Stage | What it does |
|---|---|
| Checkout | Gets the latest code from GitHub, works out the commit ID |
| Test | `docker build --target test`: runs pytest inside Docker. Fails the build if a test fails |
| Build | Builds the real image, tagged with the commit ID |
| Push | Logs in to Azure as the service principal, pushes the image to ACR |
| Deploy | `az containerapp update --image ...`: Azure switches to the new image |
| Smoke test | Calls `/api/health` on the live app to confirm it's up |

Words: a **job** (or pipeline) is one automated workflow; a **stage** is one box in
the UI; **credentials** are secrets stored inside Jenkins, used by name in the
Jenkinsfile so they never appear in Git.

## How the Jenkins server is set up

Terraform created the VM. On its first boot, `infra/cloud-init.yaml.tftpl` ran:

1. Added a 4 GB swap file (the VM has only 1 GiB of RAM)
2. Installed Docker
3. Built `jenkins/Dockerfile` (Jenkins + docker CLI + Azure CLI) and started it
   with `jenkins/docker-compose.yml`

Jenkins runs in a container but uses the VM's Docker (through `/var/run/docker.sock`),
so `docker build` in the pipeline runs on the VM.

This first boot takes 10 to 15 minutes. To watch it:

```bash
cd infra
$(terraform output -raw jenkins_ssh)              # ssh azureuser@<ip>
tail -f /var/log/cloud-init-output.log            # wait for "finished"
sudo docker ps                                    # "jenkins" should be Up
```

## 1. Unlock Jenkins

```bash
sudo docker exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword
```

Open `terraform output jenkins_url` (http://<ip>:8080) in your browser, paste that
password, choose **Install suggested plugins**, and create your admin user.

The UI is plain HTTP, which is OK only because the firewall allows nobody but your IP.
If your home IP changes, update `my_ip` in `terraform.tfvars` and run `terraform apply`.

## 2. Add the credentials

**Manage Jenkins > Credentials > System > Global credentials > Add Credentials**

| Kind | ID (exactly this) | Value |
|---|---|---|
| Username with password | `azure-sp` | username = `appId`, password = `password` from the service principal |
| Secret text | `azure-tenant-id` | `tenant` from the service principal |

If the GitHub repo is private, also add a **Username with password** with ID `github`:
your GitHub username, and as password a fine-grained personal access token with
read-only **Contents** access to `mertrasna/flashcard`.

## 3. Point the Jenkinsfile at your resources

```bash
cd infra && terraform output jenkinsfile_environment
```

Copy those three values into the `environment { ... }` block at the top of
`Jenkinsfile` (replacing `CHANGE_ME`), then commit and push. They're names, not secrets.

## 4. Create the pipeline job

1. **New Item** > name `flashcard` > **Pipeline** > OK
2. Under **Pipeline**, Definition: **Pipeline script from SCM**
3. SCM: **Git**. Repository URL: `https://github.com/mertrasna/flashcard.git`.
   Credentials: `github` if the repo is private, otherwise none.
4. Branch: `*/main`. Script Path: `Jenkinsfile`
5. **Save**, then **Build Now**

The first build is slow (it downloads base images onto the VM). Click the build,
then **Console Output** to follow it. Hour 7 milestone: all stages green.

After that first run, Jenkins has read the `pollSCM` trigger from the Jenkinsfile and
checks GitHub every ~2 minutes by itself.

## 5. Prove it works

Change a word in `frontend/src/App.jsx` (e.g. the "Flashcards" heading), commit, push,
and watch a new build start within ~2 minutes and the change appear on
https://app.mertrasna.com with no manual step.

## When something fails

- **Click the red stage** to see just that stage's log.
- `permission denied ... docker.sock`: Jenkins can't use Docker. SSH in and run
  `cd /opt/jenkins && sudo DOCKER_GID=$(getent group docker | cut -d: -f3) docker compose up -d`.
- Build killed or very slow: out of memory. `free -h` on the VM; swap should show 4 GB.
  Fallback: run the same `jenkins/` setup on your Mac (`docker compose up -d --build`
  inside `jenkins/`, with `DOCKER_GID=0`), the pipeline works the same.
- `AuthorizationFailed` in Push/Deploy: the service principal's role is missing or
  scoped to the wrong resource group. Re-run the command in AZURE.md step 8.
- Smoke test fails but Deploy passed: check the app's logs in the Azure portal
  (Container App > Log stream), usually a database connection problem.
