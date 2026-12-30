#!/usr/bin/env bash
# Prepare a freshly installed Debian 13 amd64 PC (ronin-*) as a side agent.
# Run locally on the new machine, either:
#   curl -fsSL https://raw.githubusercontent.com/rahulreddy15/dragon-warriors-fight/main/scripts/ronin-bootstrap.sh | sudo bash
#   wget -qO- <same URL> | sudo bash      # if curl is not installed yet
#   sudo bash ronin-bootstrap.sh          # copied over USB or SSH
# Safe to run again.
set -euo pipefail

die() { echo "Error: $*" >&2; exit 1; }
step() { echo; echo "==> $*"; }

install_packages() {
  step "Installing core packages"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update
  apt-get install -y sudo openssh-server ca-certificates curl gnupg openssl python3 \
    iptables iproute2 iputils-ping netcat-openbsd iperf3 pciutils

  step "Enabling SSH"
  systemctl enable --now ssh
  systemctl is-active --quiet ssh || die "the ssh service is not active."
}

configure_sudo() {
  local target_user="${SUDO_USER:-operator}"
  if [[ "$target_user" == "root" ]]; then
    target_user="operator"
  fi
  if [[ ! "$target_user" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]] || ! id "$target_user" >/dev/null 2>&1; then
    echo "Note: user '$target_user' does not exist; skipping passwordless sudo." >&2
    return 0
  fi
  step "Configuring passwordless sudo for $target_user"
  usermod -aG sudo "$target_user"
  local tmp
  tmp="$(mktemp)"
  printf '%s ALL=(ALL) NOPASSWD:ALL\n' "$target_user" >"$tmp"
  visudo -cf "$tmp" >/dev/null || die "generated sudoers file is invalid."
  install -o root -g root -m 0440 "$tmp" "/etc/sudoers.d/${target_user}-nopasswd"
  rm -f "$tmp"
}

disable_swap() {
  step "Disabling swap"
  swapoff -a
  if [[ -f /etc/fstab ]]; then
    [[ -e /etc/fstab.bak-pre-k3s ]] || cp -p /etc/fstab /etc/fstab.bak-pre-k3s
    cp -p /etc/fstab /etc/fstab.new
    awk '!/^[ \t]*#/ && $3 == "swap" { print "# " $0; next } { print }' /etc/fstab >/etc/fstab.new
    mv /etc/fstab.new /etc/fstab
  fi
  # systemd can auto-discover GPT swap partitions even without an fstab entry.
  systemctl mask swap.target
  systemctl daemon-reload
}

configure_power_and_logs() {
  step "Disabling sleep, suspend and hibernate"
  systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target

  step "Capping the systemd journal"
  mkdir -p /etc/systemd/journald.conf.d
  cat >/etc/systemd/journald.conf.d/maclab.conf <<'EOF'
[Journal]
SystemMaxUse=200M
EOF
  systemctl restart systemd-journald
}

summary() {
  local iface ip4 mac gpu fingerprint
  iface="$(ip -4 route show default | awk '{ for (i = 1; i < NF; i++) if ($i == "dev") { print $(i + 1); exit } }')"
  ip4=""
  mac=""
  if [[ -n "$iface" ]]; then
    ip4="$(ip -4 -o addr show dev "$iface" scope global | awk 'NR == 1 { split($4, a, "/"); print a[1] }')"
    mac="$(cat "/sys/class/net/$iface/address")"
  fi
  gpu="$(lspci -nn | grep -i nvidia || echo "None detected")"
  ssh-keygen -A >/dev/null
  fingerprint="$(ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub)"

  local target_user="${SUDO_USER:-operator}"
  [[ "$target_user" == "root" ]] && target_user="operator"

  cat <<EOF

================= ronin bootstrap complete =================
Hostname:        $(hostname)
User:            $target_user
Interface:       ${iface:-no default route}
IPv4 address:    ${ip4:-unknown}
MAC address:     ${mac:-unknown}   (reserve this in your router's DHCP)
NVIDIA GPU:
$gpu
SSH fingerprint: $fingerprint
============================================================

Next, on the M5 Pro (from the repository root):
  ./scripts/enroll-ronin.sh ${ip4:-<IP>} $(hostname) ${target_user}
EOF
}

main() {
  [[ "$(uname -s)" == "Linux" ]] || die "this script only runs on Linux."
  [[ "$(uname -m)" == "x86_64" ]] || die "an x86_64 (amd64) machine is required."
  [[ $EUID -eq 0 ]] || die "run as root (sudo bash ronin-bootstrap.sh)."

  install_packages
  configure_sudo
  disable_swap
  configure_power_and_logs
  summary
}

# Everything is parsed before this line runs, and stdin is detached, so that
# "curl ... | sudo bash" cannot be consumed or truncated by a child command.
main "$@" </dev/null
