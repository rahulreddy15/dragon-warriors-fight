#!/usr/bin/env bash
# Generate a shareable, namespace-limited kubeconfig for trusted Wi-Fi guests.
# Usage: ./scripts/make-guest-kubeconfig.sh [duration] [output-path]
# Example: ./scripts/make-guest-kubeconfig.sh 168h private/dragon-warriors-guest.kubeconfig
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DURATION="${1:-168h}"
OUT="${2:-$ROOT/private/dragon-warriors-guest.kubeconfig}"
SSH_OPTS=(-o BatchMode=yes -o StrictHostKeyChecking=yes)

mkdir -p "$(dirname "$OUT")"

# Ensure guest RBAC is applied on the K3s server.
ssh "${SSH_OPTS[@]}" lab-admin 'sudo /usr/local/bin/k3s kubectl apply -f -' < "$ROOT/k3s/auth/guest-rbac.yaml"

# Discover the server's LAN IPv4 from ~/.ssh/config for lab-admin.
SERVER_IP="$(ssh -G lab-admin | awk '$1=="hostname"{print $2; exit}')"
if [[ -z "$SERVER_IP" || "$SERVER_IP" == "lab-admin" ]]; then
  echo "Configure the lab-admin SSH alias with the server's LAN IP first." >&2
  exit 1
fi

CA_B64="$(ssh "${SSH_OPTS[@]}" lab-admin 'sudo base64 -w0 /var/lib/rancher/k3s/server/tls/server-ca.crt')"
TOKEN="$(ssh "${SSH_OPTS[@]}" lab-admin "sudo /usr/local/bin/k3s kubectl -n maclab-identity create token guest --duration=$DURATION")"

if [[ -z "$CA_B64" || -z "$TOKEN" ]]; then
  echo "Failed to fetch CA or guest token from lab-admin." >&2
  exit 1
fi

umask 077
cat > "$OUT" <<EOF
apiVersion: v1
kind: Config
current-context: dragon-warriors-guest
clusters:
  - name: dragon-warriors
    cluster:
      server: https://${SERVER_IP}:6443
      certificate-authority-data: ${CA_B64}
contexts:
  - name: dragon-warriors-guest
    context:
      cluster: dragon-warriors
      namespace: maclab
      user: dragon-warriors-guest
users:
  - name: dragon-warriors-guest
    user:
      token: ${TOKEN}
EOF

echo "Wrote $OUT (namespace: maclab, server: https://${SERVER_IP}:6443, requested lifetime: ${DURATION})"
echo "Share privately over your local network. Never commit this file to Git."
