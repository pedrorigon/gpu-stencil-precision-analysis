#!/bin/bash
# Root provisioning of the official Ubuntu Grace Hopper image for the control smoke. ReproHPC runs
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

# Verify CUDA before installing the rootless container runtime.
cuda_ready() {
    runuser -u "$user" -- python3 -c '
import ctypes as ct
lib = ct.CDLL("libcuda.so.1")
code = lib.cuInit(0)
print(f"Unprivileged cuInit returned {code}")
if code:
    raise SystemExit(1)
count = ct.c_int()
result = lib.cuDeviceGetCount(ct.byref(count))
print(f"CUDA devices: {count.value}")
if result or count.value != 1:
    raise SystemExit(1)
'
}
if ! cuda_ready; then
    uname -r
    grep -E '^(ID|VERSION_ID)=' /etc/os-release
    cat /proc/cmdline
    ls -l /dev/nvidia* || true
    if ! test -c /dev/nvidia-uvm; then
        modprobe nvidia_uvm
        if command -v nvidia-modprobe >/dev/null; then
            nvidia-modprobe -u -c 0
        fi
    fi
    if ! cuda_ready; then
        dmesg | grep -iE 'NVRM|nvidia|ATS|SMMU' | tail -35 || true
        exit 1
    fi
fi

# The image's preinstalled Mellanox repository is outside this job's package scope.
# Select only signed official sources for this provisioning step.
test "$(dpkg --print-architecture)" = arm64
test -r /usr/share/keyrings/ubuntu-archive-keyring.gpg
sources=$(mktemp -d)
trap 'rm -rf -- "$sources"' EXIT
cat > "$sources/ubuntu.sources" <<'UBUNTU_APT'
Types: deb
URIs: https://ports.ubuntu.com/ubuntu-ports
Suites: noble noble-updates noble-security
Components: main universe
Architectures: arm64
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
UBUNTU_APT
apt_sources=(-o Dir::Etc::sourcelist=/dev/null -o "Dir::Etc::sourceparts=$sources")

export DEBIAN_FRONTEND=noninteractive
apt-get "${apt_sources[@]}" update -q
apt-get "${apt_sources[@]}" install -y -q --no-install-recommends ca-certificates curl gnupg git numactl podman uidmap

curl -fsSL "$repository/gpgkey" | gpg --batch --yes --dearmor -o "$keyring"
gpg --batch --show-keys --with-fingerprint "$keyring"
curl -fsSL "$repository/stable/deb/nvidia-container-toolkit.list" |
  sed "s#deb https://#deb [signed-by=$keyring] https://#g" > "$sources/nvidia-container-toolkit.list"
apt-get "${apt_sources[@]}" update -q
apt-get "${apt_sources[@]}" install -y -q "nvidia-container-toolkit=$toolkit_version" "nvidia-container-toolkit-base=$toolkit_version" \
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

