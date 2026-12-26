#!/usr/bin/env bash
# Set up key-based SSH from this controller (macOS/Linux) to a ronin-* machine.
# Usage: ./scripts/enroll-ronin.sh <ipv4> [alias=ronin-1] [user=operator]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
die() { echo "Error: $*" >&2; exit 1; }
usage() { die "usage: $0 <ipv4> [alias=ronin-1] [user=operator]"; }

[[ $# -ge 1 && $# -le 3 ]] || usage
IP="$1"
ALIAS="${2:-ronin-1}"
REMOTE_USER="${3:-operator}"

OCTET='(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])'
[[ "$IP" =~ ^$OCTET\.$OCTET\.$OCTET\.$OCTET$ ]] || die "'$IP' is not an IPv4 address."
[[ "$IP" =~ ^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.) ]] || die "'$IP' is not a private LAN address."
[[ "$ALIAS" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}$ ]] || die "invalid alias '$ALIAS'."
[[ "$REMOTE_USER" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]] || die "invalid username '$REMOTE_USER'."

KEY="$HOME/.ssh/maclab_admin_ed25519"
if [[ ! -f "$KEY" || ! -f "$KEY.pub" ]]; then
  die "missing $KEY(.pub). Generate it with:
  ssh-keygen -t ed25519 -f ~/.ssh/maclab_admin_ed25519 -C m5-admin"
fi

mkdir -p "$HOME/.ssh"
chmod 700 "$HOME/.ssh"
KNOWN_HOSTS="$HOME/.ssh/known_hosts"
CONFIG="$HOME/.ssh/config"

echo "Scanning the ED25519 host key of $IP ..."
HOST_KEY="$(ssh-keyscan -T 5 -t ed25519 "$IP" 2>/dev/null)" || true
[[ -n "$HOST_KEY" ]] || die "no ED25519 host key from $IP. Is ssh running and the address correct?"
echo
ssh-keygen -lf - <<<"$HOST_KEY"
echo
echo "Compare with the SSH fingerprint ronin-bootstrap.sh printed on the machine's own screen."
read -r -p "Do they match exactly? [y/N] " answer
[[ "$answer" == [yY] ]] || die "fingerprint not confirmed; nothing was changed."

if [[ -f "$KNOWN_HOSTS" ]]; then
  ssh-keygen -R "$IP" -f "$KNOWN_HOSTS" >/dev/null 2>&1 || true
  if [[ -s "$KNOWN_HOSTS" && -n "$(tail -c 1 "$KNOWN_HOSTS")" ]]; then
    echo >>"$KNOWN_HOSTS"
  fi
fi
printf '%s\n' "$HOST_KEY" >>"$KNOWN_HOSTS"
chmod 600 "$KNOWN_HOSTS"

echo "Installing the public key (enter ${REMOTE_USER}'s password if asked) ..."
# The remote script is intentionally single-quoted; the key arrives on stdin.
# shellcheck disable=SC2016
ssh -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -i "$KEY" "$REMOTE_USER@$IP" '
  set -e
  umask 077
  mkdir -p ~/.ssh
  chmod 700 ~/.ssh
  file=~/.ssh/authorized_keys
  touch "$file"
  chmod 600 "$file"
  read -r type blob comment
  if ! grep -qF -- "$type $blob" "$file"; then
    if [ -s "$file" ] && [ -n "$(tail -c 1 "$file")" ]; then echo >>"$file"; fi
    printf "%s %s %s\n" "$type" "$blob" "$comment" >>"$file"
  fi
' <"$KEY.pub"

START="# --- ronin-${ALIAS}-start ---"
END="# --- ronin-${ALIAS}-end ---"
touch "$CONFIG"
chmod 600 "$CONFIG"
TMP="$(mktemp "$HOME/.ssh/config.XXXXXX")"
trap 'rm -f "$TMP" "$TMP.block" "$TMP.rest"' EXIT

cat >"$TMP.block" <<EOF
$START
Host $ALIAS
    HostName $IP
    User $REMOTE_USER
    IdentityFile ~/.ssh/maclab_admin_ed25519
    IdentitiesOnly yes
$END
EOF

# Drop any previous block for this alias.
awk -v start="$START" -v end="$END" '
  $0 == start { skip = 1; next }
  skip && $0 == end { skip = 0; next }
  !skip { print }
  END { if (skip) exit 1 }
' "$CONFIG" >"$TMP.rest" || die "unterminated '$START' block in $CONFIG; fix it by hand."

# SSH uses the first value it finds, so place the block ahead of the first
# Host/Match (or fenced block), while leaving global options above it intact.
awk -v blockfile="$TMP.block" '
  function emit(   line) { while ((getline line < blockfile) > 0) print line; done = 1 }
  !done && (tolower($0) ~ /^[ \t]*(host|match)[ \t=]/ || $0 ~ /^# --- .*start ---$/) { emit() }
  { print }
  END { if (!done) emit() }
' "$TMP.rest" >"$TMP"

# Write through the existing file so a symlinked config stays a symlink.
cat "$TMP" >"$CONFIG"
echo "Updated $CONFIG (Host $ALIAS)."

echo "Verifying passwordless SSH ..."
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10 "$ALIAS" hostname ||
  die "key login failed. If the key has a passphrase, run: ssh-add ~/.ssh/maclab_admin_ed25519"

"$ROOT/lab" probe "$ALIAS"

echo
echo "Enrolled $ALIAS. Next:"
echo "  ssh $ALIAS 'sudo bash -s' < scripts/ronin-gpu-setup.sh"
