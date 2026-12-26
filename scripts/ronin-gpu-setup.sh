#!/usr/bin/env bash
# Install the NVIDIA open kernel driver and NVIDIA Container Toolkit on a
# ronin-* Debian 13 machine. Safe to run again.
# On the machine:    sudo bash scripts/ronin-gpu-setup.sh
# From the M5 Pro:   ssh ronin-1 'sudo bash -s' < scripts/ronin-gpu-setup.sh
set -euo pipefail

KEYRING="/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg"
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

# Replace $1 with the content of $2 if it differs, keeping a first-time backup
# outside sources.list.d (apt complains about unknown extensions there).
apply_change() {
  local file="$1" new="$2" backup
  backup="/etc/apt/$(basename "$file").bak-pre-nvidia"
  if ! cmp -s "$file" "$new"; then
    [[ -e "$backup" ]] || cp -p "$file" "$backup"
    cat "$new" >"$file"
    echo "Updated $file (backup: $backup)"
  fi
  rm -f "$new"
}

enable_components() {
  step "Enabling contrib, non-free and non-free-firmware"
  local tmp deb822=/etc/apt/sources.list.d/debian.sources classic=/etc/apt/sources.list

  if [[ -f "$deb822" ]]; then
    tmp="$(mktemp)"
    awk '
      function has(word,   i) { for (i = 2; i <= NF; i++) if ($i == word) return 1; return 0 }
      /^Components:/ && has("main") {
        n = split("contrib non-free non-free-firmware", want, " ")
        for (j = 1; j <= n; j++) if (!has(want[j])) $0 = $0 " " want[j]
      }
      { print }
    ' "$deb822" >"$tmp"
    apply_change "$deb822" "$tmp"
  fi

  if [[ -f "$classic" ]]; then
    tmp="$(mktemp)"
    awk '
      ($1 == "deb" || $1 == "deb-src") {
        line = $0; comment = ""
        p = index(line, "#")
        if (p) { comment = " " substr(line, p); line = substr(line, 1, p - 1); sub(/[ \t]+$/, "", line) }
        n = split(line, f, " ")
        i = 2
        if (f[i] ~ /^\[/) { while (i < n && f[i] !~ /\]$/) i++; i++ }
        if (f[i] ~ /\/debian/ && f[i + 1] ~ /^(trixie|stable)/) {
          split("", have)
          for (j = i + 2; j <= n; j++) have[f[j]] = 1
          if ("main" in have) {
            m = split("contrib non-free non-free-firmware", want, " ")
            for (j = 1; j <= m; j++) if (!(want[j] in have)) line = line " " want[j]
            print line comment
            next
          }
        }
      }
      { print }
    ' "$classic" >"$tmp"
    apply_change "$classic" "$tmp"
  fi
}

install_driver() {
  step "Installing the NVIDIA open kernel driver (headless)"
  apt-get update
  apt-cache show nvidia-open-kernel-dkms >/dev/null 2>&1 ||
    die "nvidia-open-kernel-dkms is not available; check the Debian 13 apt sources and network."

  # linux-image-amd64 keeps the next boot kernel in step with the headers.
  # nvidia-driver only recommends (or omits) the CUDA library and nvidia-smi,
  # so they are listed explicitly. The trailing "-" blocks the closed module.
  apt-get install -y --no-install-recommends \
    linux-image-amd64 linux-headers-amd64 firmware-misc-nonfree \
    nvidia-open-kernel-dkms nvidia-driver \
    nvidia-smi libcuda1 nvidia-modprobe nvidia-persistenced \
    nvidia-kernel-dkms-
}

install_toolkit() {
  step "Installing the NVIDIA Container Toolkit"
  apt-get install -y --no-install-recommends ca-certificates curl gnupg
  local tmp
  tmp="$(mktemp -d)"
  curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey -o "$tmp/key"
  gpg --batch --yes --dearmor -o "$KEYRING" "$tmp/key"
  chmod 0644 "$KEYRING"
  curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list -o "$tmp/list"
  sed "s#deb https://#deb [signed-by=$KEYRING] https://#g" "$tmp/list" >"$tmp/list.signed"
  install -m 0644 "$tmp/list.signed" "$TOOLKIT_LIST"
  rm -rf "$tmp"
  apt-get update
  apt-get install -y nvidia-container-toolkit
  [[ -x /usr/bin/nvidia-container-runtime ]] || die "/usr/bin/nvidia-container-runtime is missing."
}

main() {
  [[ "$(uname -s)" == "Linux" ]] || die "this script only runs on Linux."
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

  enable_components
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
