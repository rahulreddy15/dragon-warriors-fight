"""Check the single-server pilot in Debian as operator. See README.md."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
if (ROOT / "dragonlab" / "jobs.py").is_file():
    sys.path.insert(0, str(ROOT))
    from dragonlab.jobs import make_job, script_text
else:
    sys.path.insert(0, str(BASE))
    from jobs import make_job, script_text

NODE = "dragon-warrior-1"
ADMIN = ["sudo", "/usr/local/bin/k3s", "kubectl", "--kubeconfig=/etc/rancher/k3s/k3s.yaml"]
SUBMIT = ["sudo", "-u", "labsubmit", "env", "K3S_CONFIG_FILE=/dev/null",
          "/usr/local/bin/k3s", "kubectl",
          "--kubeconfig=/etc/maclab/submit.kubeconfig", "-n", "maclab"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def command(prefix, *args, data=None, deny=False):
    p = subprocess.run([*prefix, *args], input=data, text=True, stdout=subprocess.PIPE, timeout=65)
    if deny:
        require(p.returncode == 1 and p.stdout.strip() == "no",
                "Expected an explicit RBAC denial for " + " ".join(args))
    else:
        p.check_returncode()
    return p.stdout.strip()


def check_node(nodes):
    require(len(nodes) == 1, "This test is for exactly one node. Stop before adding workers.")
    node = nodes[0]
    require(node["metadata"]["name"] == NODE, "Unexpected node name")
    require("node-role.kubernetes.io/control-plane" in node["metadata"]["labels"], "Missing control-plane label")
    info = node["status"]["nodeInfo"]
    require((info["operatingSystem"], info["architecture"]) == ("linux", "amd64"), "Expected Linux amd64")
    require(not node["spec"].get("unschedulable"), "Node cordoned")
    conditions = {c["type"]: c["status"] for c in node["status"]["conditions"]}
    require(conditions.get("Ready") == "True", "Node is not Ready")
    for key in ["MemoryPressure", "DiskPressure", "PIDPressure"]:
        require(conditions.get(key) == "False", "Check " + key)


def submit(*args, **kwargs):
    return command(SUBMIT, *args, **kwargs)


def completed(name):
    end = time.monotonic() + 300
    while time.monotonic() < end:
        job = json.loads(submit("get", "job", name, "-o", "json"))
        for c in job.get("status", {}).get("conditions", []):
            if c["status"] == "True" and c["type"] in ("Failed", "FailureTarget"):
                raise ValueError(name + " failed. Inspect the Job events and worker logs.")
            if c["status"] == "True" and c["type"] == "Complete":
                return job["metadata"]["uid"]
        time.sleep(4)
    raise ValueError("Timed out waiting for " + name)


def results(name, uid):
    pods = json.loads(submit("get", "pods", "-l", "batch.kubernetes.io/job-name=" + name, "-o", "json"))
    found = {}
    for pod in pods["items"]:
        meta = pod["metadata"]
        if not any(x["uid"] == uid for x in meta.get("ownerReferences", [])):
            continue
        if pod["status"]["phase"] != "Succeeded":
            continue
        require(pod["spec"]["nodeName"] == NODE, "Wrong worker placement")
        index = int(meta["annotations"]["batch.kubernetes.io/job-completion-index"])
        row = json.loads(submit("logs", meta["name"], "-c", "worker"))
        require(index not in found and row["index"] == index and row["parts"] == 6 and row["node"] == NODE,
                "Duplicate or inconsistent shard result")
        found[index] = row["primes"]
    require(set(found) == set(range(6)) and sum(found.values()) == 17984, "Incorrect prime results")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Run the CPU workload locally without SSH or Kubernetes")
    args = parser.parse_args()
    for candidate in (ROOT / "examples" / "shards.py", BASE / "examples" / "shards.py", BASE / "shards.py"):
        if candidate.exists():
            path = candidate
            break
    else:
        raise FileNotFoundError("Could not locate shards.py")
    job = make_job(script_text(path), 6, 2, cpu=250, memory=128)
    if args.offline:
        import os
        cmd = job["spec"]["template"]["spec"]["containers"][0]["command"]
        rows = [json.loads(subprocess.check_output([sys.executable, *cmd[1:]],
                env=dict(os.environ, PARTS="6", JOB_COMPLETION_INDEX=str(i), NODE_NAME=NODE),
                timeout=30)) for i in range(6)]
        require([r["index"] for r in rows] == list(range(6)) and sum(r["primes"] for r in rows) == 17984,
                "Incorrect offline results")
        print("PASS offline only. Six shards returned 17,984 primes. Kubernetes was not contacted.")
        return
    require(sys.platform == "linux", "Run the live test inside the Debian server VM")
    require(command(["hostname"]) == "vm-" + NODE, "Wrong guest hostname")
    command(["systemctl"], "is-active", "--quiet", "k3s")
    command(["systemctl"], "is-enabled", "--quiet", "k3s")
    command(ADMIN, "get", "--raw=/readyz?verbose")
    command(ADMIN, "get", "--raw=/livez")
    check_node(json.loads(command(ADMIN, "get", "nodes", "-o", "json"))["items"])
    for ns, app in [("kube-system", "coredns"), ("maclab", "echo")]:
        command(ADMIN, "-n", ns, "rollout", "status", "deployment/" + app, "--timeout=45s")
    command(ADMIN, "top", "node", NODE)
    print("PASS API, one schedulable control plane, CoreDNS, echo and metrics", flush=True)
    require(submit("auth", "can-i", "create", "jobs") == "yes", "Cannot submit Jobs")
    submit("auth", "can-i", "get", "secrets", deny=True)
    submit("auth", "can-i", "create", "pods", deny=True)
    require(json.loads(submit("get", "cronjob", "nightly-check", "-o", "json"))["spec"]["suspend"] is True,
            "Expected nightly-check to be paused")
    probe = "check-server-" + uuid4().hex[:10]
    print("Submitting one copy of the paused schedule", probe, flush=True)
    submit("create", "job", probe, "--from=cronjob/nightly-check")
    completed(probe)
    require("OK: service DNS and 256 KiB transfer" in submit("logs", "job/" + probe),
            "Unexpected service probe response")
    name = job["metadata"]["name"]
    print("PASS restricted access and service transfer. Submitting", name, flush=True)
    submit("create", "-f", "-", data=json.dumps(job))
    results(name, completed(name))
    print("PASS six indexed shards on dragon-warrior-1 returned 17,984 primes.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        print("FAIL", exc, file=sys.stderr)
        sys.exit(1)
