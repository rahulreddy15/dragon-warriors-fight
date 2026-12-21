"""Interactive first contact for the optional i9 worker. Never read a password."""
import ipaddress
import json
from pathlib import Path
import re
import shlex
import subprocess

NODE = "dragon-warrior-2"
SETTINGS = Path(__file__).resolve().parent / "private" / (NODE + ".json")
IDENTITY = Path.home() / ".ssh" / "id_ed25519"
COMMON = ["ssh", "-T", "-oConnectTimeout=8", "-oForwardAgent=no", "-oClearAllForwardings=yes"]
# Check the inventory before changing any access on a newly contacted Mac.
CHECK = (
    'test "$(uname -s)" = Darwin && '
    'test "$(/usr/sbin/sysctl -n hw.model)" = MacBookPro15,1 && '
    '/usr/sbin/sysctl -n machdep.cpu.brand_string | grep -Fq i9-9880H'
)


def options(address, user):
    address = ipaddress.IPv4Address(address)
    if not any(address in ipaddress.ip_network(c) for c in
               ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        raise ValueError("Use the Mac's private Wi-Fi IPv4 address")
    if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,62}", user):
        raise ValueError("Use the short macOS account name")
    return ["-oHostName=" + str(address), "-l", user, "-oIdentitiesOnly=yes", "-i", str(IDENTITY)]


def install_command(public_line):
    parts = public_line.strip().split()
    if len(parts) < 2 or parts[0] != "ssh-ed25519" or not re.fullmatch(r"[a-zA-Z0-9+/]+={0,2}", parts[1]):
        raise ValueError("Expected the existing Windows Ed25519 public key")
    key = " ".join(parts[:2])
    return (CHECK + " || { echo 'Expected the inventoried i9-9880H MacBookPro15,1.' >&2; exit 64; }; "
            'set -eu; cd "$HOME"; umask 077; '
            'test ! -L .ssh; test ! -L .ssh/authorized_keys; '
            'mkdir -p .ssh; chmod 700 .ssh; touch .ssh/authorized_keys; chmod 600 .ssh/authorized_keys; '
            f"grep -qF {shlex.quote(key)} .ssh/authorized_keys || "
            f"printf '\\n%s\\n' {shlex.quote(key)} >> .ssh/authorized_keys")


def connect(interactive):
    settings = json.loads(SETTINGS.read_text(encoding="utf-8-sig")) if SETTINGS.exists() else {}
    address = settings.get("address")
    user = settings.get("username", NODE)
    if not address:
        current = subprocess.run(["ssh", "-G", NODE], capture_output=True, text=True, timeout=10, check=True)
        fields = dict(line.split(" ", 1) for line in current.stdout.splitlines() if " " in line)
        if fields.get("hostname", NODE) != NODE:
            return []  # Keep a configured SSH alias and its own key.
        if not interactive:
            raise ValueError("Configure the SSH alias or provide private/dragon-warrior-2.json")
        address = input("Dragon 2 Wi-Fi IPv4 address: ").strip()
    args = options(address, user)

    def remember():
        if settings.get("address") == address and settings.get("username") == user:
            return
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        if SETTINGS.is_symlink():
            raise ValueError("Expected an ordinary private settings file")
        with SETTINGS.open("w" if settings else "x", encoding="utf8") as f:
            json.dump({**settings, "address": address, "username": user}, f)

    def probe():
        return subprocess.run([*COMMON, "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
                               *args, NODE, CHECK], capture_output=True, text=True, timeout=25)

    print("Checking verified SSH access to", NODE, flush=True)
    first = probe()
    if first.returncode == 0:
        remember()
        return args
    if first.returncode != 255:
        raise ValueError("The login worked but the Mac does not match Dragon 2's i9 inventory")
    error = first.stderr.strip()
    if not interactive or "REMOTE HOST IDENTIFICATION HAS CHANGED" in error or not (
            "host key verification failed" in error.lower() or "permission denied (" in error.lower()):
        raise RuntimeError(error or "SSH connection failed")
    print("First connection. Verify the Mac's SSH fingerprint before accepting.")
    print("The next step adds only your Windows public key to this Mac account.")
    print("OpenSSH may ask for the Mac password. The launcher never reads or saves it.")
    answer = input(f"Use {user}@{address}? [Y / different short username / N to stop] ").strip()
    if answer.lower() in ("n", "no"):
        raise RuntimeError("Enrollment cancelled")
    if answer.lower() not in ("", "y", "yes"):
        user = answer
        args = options(address, user)
    cmd = install_command(IDENTITY.with_suffix(".pub").read_text(encoding="utf-8"))
    enrolled = subprocess.run([*COMMON, "-oStrictHostKeyChecking=ask", "-oHostKeyAlgorithms=ssh-ed25519",
                               "-oBatchMode=no", "-oNumberOfPasswordPrompts=2", *args, NODE, cmd])
    if enrolled.returncode:
        raise RuntimeError("Key setup failed. Verify the account, fingerprint and Remote Login access.")
    again = probe()
    if again.returncode:
        raise RuntimeError(again.stderr.strip() or "Password-free SSH verification failed")
    remember()
    return args
