#!/usr/bin/env bash
# Join a prepared ronin-* GPU machine to the K3s cluster as a tainted agent and
# deploy the NVIDIA device plugin. Run on the M5 Pro. Safe to run again.
# Usage: ./scripts/join-ronin.sh [alias=ronin-1]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ALIAS="${1:-ronin-1}"
SERVER="lab-admin"
TEMPLATE="$ROOT/k3s/config/gpu-agent.yaml"
PLUGIN="$ROOT/k3s/gpu/nvidia-device-plugin.yaml"
OUT="$ROOT/private/${ALIAS}.yaml"
SSH_OPTS=(-T -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10)

die() { echo "Error: $*" >&2; exit 1; }
step() { echo; echo "==> $*"; }
# Arguments are deliberately expanded locally before being sent to the host.
on_server() { ssh "${SSH_OPTS[@]}" "$SERVER" "$@"; }
on_node() { ssh "${SSH_OPTS[@]}" "$ALIAS" "$@"; }
kube() { on_server "sudo /usr/local/bin/k3s kubectl $*"; }

[[ $# -le 1 ]] || die "usage: $0 [alias=ronin-1]"
# The alias doubles as the K3s node name; only ronin-* side agents belong here.
[[ "$ALIAS" =~ ^ronin-[1-9][0-9]{0,3}$ ]] || die "alias must look like ronin-1."
[[ -f "$TEMPLATE" ]] || die "missing $TEMPLATE"
[[ -f "$PLUGIN" ]] || die "missing $PLUGIN"

step "Checking SSH to $SERVER and $ALIAS"
on_server 'sudo -n true' || die "cannot reach $SERVER with passwordless sudo."
on_node 'sudo -n true' || die "cannot reach $ALIAS with passwordless sudo (run enroll-ronin.sh first)."

step "Checking GPU driver and container runtime on $ALIAS"
on_node 'nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv' ||
  die "nvidia-smi fails on $ALIAS. Run ronin-gpu-setup.sh and reboot first."
on_node 'test -x /usr/bin/nvidia-container-runtime' ||
  die "/usr/bin/nvidia-container-runtime is missing on $ALIAS. Run ronin-gpu-setup.sh first."
on_node 'test ! -e /etc/systemd/system/k3s.service' ||
  die "$ALIAS already has a K3s server installed; refusing to turn it into an agent."

step "Detecting cluster and node settings"
SERVER_IP="$(ssh -G "$SERVER" | awk '$1 == "hostname" { print $2; exit }')"
IPV4_RE='^([0-9]{1,3}\.){3}[0-9]{1,3}$'
[[ "$SERVER_IP" =~ $IPV4_RE ]] || die "set HostName for $SERVER in ~/.ssh/config to the server's LAN IPv4."

VERSION_OUTPUT="$(on_server 'sudo /usr/local/bin/k3s --version')"
K3S_VERSION="$(awk '$1 == "k3s" && $2 == "version" { print $3; exit }' <<<"$VERSION_OUTPUT")"
[[ "$K3S_VERSION" =~ ^v[0-9]+\.[0-9]+\.[0-9]+\+k3s[0-9]+$ ]] || die "could not read the server's K3s version."

ROUTE="$(on_node "ip -4 route get $SERVER_IP")"
route_value() {
  awk -v key="$1" '{ for (i = 1; i < NF; i++) if ($i == key) { print $(i + 1); exit } }' <<<"$ROUTE"
}
IFACE="$(route_value dev)"
NODE_IP="$(route_value src)"
[[ "$IFACE" =~ ^[a-zA-Z0-9_.-]{1,15}$ && "$IFACE" != "lo" ]] || die "could not detect the LAN interface on $ALIAS."
[[ "$NODE_IP" =~ $IPV4_RE ]] || die "could not detect the LAN address on $ALIAS."
echo "K3s $K3S_VERSION, interface $IFACE"

on_node "nc -vz -w 4 $SERVER_IP 6443" || die "$ALIAS cannot reach the K3s API on TCP 6443."

step "Writing $OUT"
mkdir -p "$ROOT/private"
(
  umask 077
  awk -v server="$SERVER_IP" -v name="$ALIAS" -v ip="$NODE_IP" -v iface="$IFACE" '
    /^server:/        { print "server: \"https://" server ":6443\""; n++; next }
    /^node-name:/     { print "node-name: " name; n++; next }
    /^node-ip:/       { print "node-ip: \"" ip "\""; n++; next }
    /^flannel-iface:/ { print "flannel-iface: " iface; n++; next }
    { print }
    END { if (n != 4) exit 1 }
  ' "$TEMPLATE" >"$OUT"
) || die "$TEMPLATE must contain server, node-name, node-ip and flannel-iface exactly once."

step "Installing the agent configuration and join token on $ALIAS"
on_node 'sudo install -d -m 0700 /etc/rancher/k3s &&
  sudo sh -c "umask 077; cat > /etc/rancher/k3s/config.yaml"' <"$OUT"

on_server 'sudo test ! -L /var/lib/rancher/k3s/server/agent-token' ||
  die "the server has no separate agent token (it is a symlink to the server token)."
# The token goes straight from one SSH pipe to the other and is never printed.
on_server 'sudo cat /var/lib/rancher/k3s/server/agent-token' |
  on_node 'sudo sh -c '\''
    umask 077
    tmp=/etc/rancher/k3s/agent.join.tmp
    cat > "$tmp"
    if grep -q "^K10.*::" "$tmp"; then
      chmod 600 "$tmp" && mv "$tmp" /etc/rancher/k3s/agent.join
    else
      rm -f "$tmp"; exit 1
    fi
  '\''' || die "failed to transfer the agent token."

step "Installing K3s agent $K3S_VERSION on $ALIAS"
on_node "sh -s -- '$K3S_VERSION'" <<'EOF'
set -eu
installer="$(mktemp)"
trap 'rm -f "$installer"' EXIT
curl -sfL https://get.k3s.io -o "$installer"
sudo env INSTALL_K3S_VERSION="$1" INSTALL_K3S_EXEC=agent sh "$installer" </dev/null
# Restart so that configuration or runtime changes apply on re-runs.
sudo systemctl restart k3s-agent </dev/null
EOF

step "Checking that K3s detected the NVIDIA runtime"
detected=0
for _ in $(seq 1 30); do
  if on_node 'sudo grep -q nvidia /var/lib/rancher/k3s/agent/etc/containerd/config.toml' 2>/dev/null; then
    detected=1
    break
  fi
  sleep 2
done
[[ $detected -eq 1 ]] || die "no nvidia runtime in K3s's containerd config. Check: ssh $ALIAS sudo journalctl -u k3s-agent"

step "Applying the NVIDIA device plugin"
on_server 'sudo /usr/local/bin/k3s kubectl apply -f -' <"$PLUGIN"

step "Waiting for node/$ALIAS to be Ready"
registered=0
for _ in $(seq 1 60); do
  if kube "get node $ALIAS" >/dev/null 2>&1; then
    registered=1
    break
  fi
  sleep 3
done
[[ $registered -eq 1 ]] || die "$ALIAS never registered. Check: ssh $ALIAS sudo journalctl -u k3s-agent
(after an OS reinstall, delete the stale node first: kubectl delete node $ALIAS)"
kube "wait --for=condition=Ready node/$ALIAS --timeout=300s"

step "Waiting for nvidia.com/gpu to be advertised"
gpus=""
for _ in $(seq 1 100); do
  gpus="$(kube "get node $ALIAS -o jsonpath='{.status.allocatable.nvidia\\.com/gpu}'" 2>/dev/null || true)"
  [[ "$gpus" =~ ^[1-9][0-9]*$ ]] && break
  sleep 3
done
[[ "$gpus" =~ ^[1-9][0-9]*$ ]] ||
  die "no GPU advertised. Check: kubectl -n kube-system logs -l name=nvidia-device-plugin-ds"

echo
kube "get node $ALIAS"
echo "Allocatable nvidia.com/gpu: $gpus"
