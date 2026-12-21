"""Run as root on the new K3s server to issue a short-lived, namespace-limited client file."""
import base64
import grp
import json
import os
from pathlib import Path
import subprocess
import tempfile

K3S = "/usr/local/bin/k3s"
DEST = Path("/etc/maclab")


def client(ca, token):
    return {
        "apiVersion": "v1", "kind": "Config", "current-context": "maclab",
        "clusters": [{"name": "home", "cluster": {
            "server": "https://127.0.0.1:6443",
            "certificate-authority-data": base64.b64encode(ca).decode("ascii")}}],
        "contexts": [{"name": "maclab", "context": {
            "cluster": "home", "namespace": "maclab", "user": "submit"}}],
        "users": [{"name": "submit", "user": {"token": token}}]
    }


def main():
    if os.geteuid() != 0:
        raise SystemExit("Run on the K3s server with sudo.")
    gid = grp.getgrnam("labsubmit").gr_gid
    ca = Path("/var/lib/rancher/k3s/server/tls/server-ca.crt").read_bytes()
    token = subprocess.check_output(
        [K3S, "kubectl", "--kubeconfig=/etc/rancher/k3s/k3s.yaml",
         "-n", "maclab-identity", "create", "token", "submit", "--duration=12h"],
        text=True, timeout=30).strip()
    if not token or not ca:
        raise SystemExit("Could not load CA or obtain a token")
    DEST.mkdir(mode=0o750, exist_ok=True)
    if DEST.is_symlink() or DEST.stat().st_uid != 0 or DEST.stat().st_mode & 0o022:
        raise SystemExit("Unsafe permissions on /etc/maclab")
    os.chown(DEST, 0, gid)
    os.chmod(DEST, 0o750)
    with tempfile.NamedTemporaryFile(mode="w", dir=DEST, delete=False) as out:
        tmp = Path(out.name)
        json.dump(client(ca, token), out)
    try:
        os.chown(tmp, 0, gid)
        os.chmod(tmp, 0o640)
        os.replace(tmp, DEST / "submit.kubeconfig")
    finally:
        tmp.unlink(missing_ok=True)
    print("Updated the limited maclab credential. Requested lifetime is 12 hours.")


if __name__ == "__main__":
    main()
