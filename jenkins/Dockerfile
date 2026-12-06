# Our Jenkins image = the official Jenkins LTS image + the tools our pipeline needs:
#   - docker CLI + buildx: to build and push images (it talks to the VM's Docker
#     through the mounted /var/run/docker.sock, so builds run on the VM itself)
#   - Azure CLI (az): to log in to Azure and deploy to Container Apps
FROM jenkins/jenkins:lts-jdk21

USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl gnupg git python3 python3-venv \
 && install -m 0755 -d /etc/apt/keyrings \
 && curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc \
 && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
      > /etc/apt/sources.list.d/docker.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends docker-ce-cli docker-buildx-plugin \
 && rm -rf /var/lib/apt/lists/*

# Azure CLI in its own Python virtual environment (works on any Debian version).
RUN python3 -m venv /opt/azure-cli \
 && /opt/azure-cli/bin/pip install --no-cache-dir azure-cli \
 && ln -s /opt/azure-cli/bin/az /usr/local/bin/az
# If a command needs an az extension, install it automatically instead of
# stopping to ask a question nobody is there to answer.
ENV AZURE_EXTENSION_USE_DYNAMIC_INSTALL=yes_without_prompt

USER jenkins
