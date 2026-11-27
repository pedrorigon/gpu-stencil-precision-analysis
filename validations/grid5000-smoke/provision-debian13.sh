#!/bin/bash
# Root provisioning of a Grid'5000 node deployed with debian13-big for the stencil container runtime. ReproHPC runs
# it through 'reprohpc experiment deploy --provision' after installing its control helper and the sudo rule limited
# to that helper. Adapted from a colleague's Kadeploy postinstall: the node comes from the verified OAR job instead
# of a fixed name, host keys stay checked, Podman replaces Apptainer and no blanket sudo rule is added.
set -euo pipefail

user=${1:?deploying user}
toolkit_version=1.20.2-1
repository=https://nvidia.github.io/libnvidia-container
keyring=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
subordinate_start=200000
subordinate_count=65536

export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q --no-install-recommends ca-certificates curl gnupg git numactl linux-cpupower podman slirp4netns uidmap

curl -fsSL "$repository/gpgkey" | gpg --batch --yes --dearmor -o "$keyring"
gpg --batch --show-keys --with-fingerprint "$keyring"
curl -fsSL "$repository/stable/deb/nvidia-container-toolkit.list" |
  sed "s#deb https://#deb [signed-by=$keyring] https://#g" > /etc/apt/sources.list.d/nvidia-container-toolkit.list
apt-get update -q
apt-get install -y -q "nvidia-container-toolkit=$toolkit_version" "nvidia-container-toolkit-base=$toolkit_version" \
  "libnvidia-container-tools=$toolkit_version" "libnvidia-container1=$toolkit_version"
nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml

# Rootless Podman cannot keep overlay storage on the NFS home, so it uses the node's local disk.
install -d -m 0755 /etc/containers
cat > /etc/containers/storage.conf <<'CONF'
[storage]
driver = "overlay"
runroot = "/run/containers/storage"
graphroot = "/var/lib/containers/storage"
rootless_storage_path = "/tmp/containers-storage-$USER"
CONF

for map in /etc/subuid /etc/subgid; do
  grep -q "^$user:" "$map" 2>/dev/null || printf '%s:%s:%s\n' "$user" "$subordinate_start" "$subordinate_count" >> "$map"
done

podman --version
nvidia-ctk --version
nvidia-ctk cdi list
nvidia-smi --query-gpu=uuid,name,driver_version --format=csv,noheader
