#!/usr/bin/env bash
# Install the NVIDIA open kernel driver and NVIDIA Container Toolkit on a
# ronin-* Debian 13 machine (x86_64). Safe to run again.
# On the machine:    sudo bash scripts/ronin-gpu-setup.sh
# From the M5 Pro:   ssh ronin-1 'sudo bash -s' < scripts/ronin-gpu-setup.sh
set -euo pipefail

CUDA_REPO_URL="https://developer.download.nvidia.com/compute/cuda/repos/debian13/x86_64"
CUDA_KEYRING_DEB="${CUDA_REPO_URL}/cuda-keyring_1.1-1_all.deb"
TOOLKIT_KEYRING="/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg"
TOOLKIT_LIST="/etc/apt/sources.list.d/nvidia-container-toolkit.list"
SECURE_BOOT=0

die() { echo "Error: $*" >&2; exit 1; }
step() { echo; echo "==> $*"; }

secure_boot_warning() {
  [[ $SECURE_BOOT -eq 1 ]] || return 0
  cat >&2 <<'EOF'

!!!!!!!!!!!!!!!!!!!!!!!!!! WARNING: SECURE BOOT IS ENABLED !!!!!!!!!!!!!!!!!!!!!!!!!!
The DKMS-built NVIDIA module will be refused by the kernel unless you either:
  * disable Secure Boot in the BIOS/UEFI (simplest), or
  * enroll the DKMS signing key: sudo mokutil --import /var/lib/dkms/mok.pub
    then reboot and finish the MOK enrollment on the machine's own screen.
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
EOF
}

add_cuda_repo() {
  step "Adding NVIDIA's official Debian 13 CUDA repository (cuda-keyring)"
  apt-get install -y --no-install-recommends ca-certificates curl gnupg
  local tmp
  tmp="$(mktemp -d)"
  curl -fsSL "$CUDA_KEYRING_DEB" -o "$tmp/cuda-keyring.deb"
  dpkg -i "$tmp/cuda-keyring.deb"
  rm -rf "$tmp"
}

install_driver() {
  step "Installing the NVIDIA open kernel driver"
  apt-get update
  apt-cache show nvidia-open >/dev/null 2>&1 ||
    die "nvidia-open is not available; check the NVIDIA Debian 13 repo and network."

  # The official repo ships the latest Turing-capable open driver (620.x),
  # newer than Debian 13's own 550.x packages. nvidia-driver-cuda provides
  # nvidia-smi, so do not also install the standalone nvidia-smi package
  # (it conflicts with nvidia-driver-cuda). linux-image-amd64 keeps the
  # next boot kernel in step with the headers used by DKMS.
  apt-get install -y \
    linux-image-amd64 linux-headers-amd64 \
    nvidia-open nvidia-persistenced
}

install_toolkit() {
  step "Installing the NVIDIA Container Toolkit"
  local tmp
  tmp="$(mktemp -d)"
  curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey -o "$tmp/key"
  gpg --batch --yes --dearmor -o "$TOOLKIT_KEYRING" "$tmp/key"
  chmod 0644 "$TOOLKIT_KEYRING"
  curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list -o "$tmp/list"
  sed "s#deb https://#deb [signed-by=$TOOLKIT_KEYRING] https://#g" "$tmp/list" >"$tmp/list.signed"
  install -m 0644 "$tmp/list.signed" "$TOOLKIT_LIST"
  rm -rf "$tmp"
  apt-get update
  apt-get install -y nvidia-container-toolkit
  [[ -x /usr/bin/nvidia-container-runtime ]] || die "/usr/bin/nvidia-container-runtime is missing."
}

main() {
  [[ "$(uname -s)" == "Linux" ]] || die "this script only runs on Linux."
  [[ "$(uname -m)" == "x86_64" ]] || die "NVIDIA's debian13/x86_64 repository requires an x86_64 machine."
  [[ $EUID -eq 0 ]] || die "run as root (sudo)."
  export DEBIAN_FRONTEND=noninteractive

  command -v lspci >/dev/null 2>&1 || die "lspci not found; run ronin-bootstrap.sh first."
  local devices gpu_info
  devices="$(lspci -nn)"
  grep -iq nvidia <<<"$devices" || die "no NVIDIA GPU detected by lspci."

  if command -v mokutil >/dev/null 2>&1; then
    local state
    state="$(mokutil --sb-state 2>/dev/null || true)"
    if grep -iq "secureboot enabled" <<<"$state"; then SECURE_BOOT=1; fi
  fi
  secure_boot_warning

  add_cuda_repo
  install_driver
  install_toolkit

  if gpu_info="$(nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv 2>/dev/null)"; then
    echo
    echo "$gpu_info"
    echo
    echo "GPU is ready. On the M5 Pro run: ./scripts/join-ronin.sh"
  else
    secure_boot_warning
    cat <<'EOF'

Driver installed. Next:
  1. Reboot this machine:   sudo reboot
  2. Verify the GPU:        nvidia-smi
  3. From the M5 Pro run:   ./scripts/join-ronin.sh
EOF
  fi
}

# Detach stdin so child commands cannot eat the script under "sudo bash -s".
main "$@" </dev/null
