"""Small, dependency-free control client for trusted home workers."""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import queue
import re
import shlex
import subprocess as sp
import sys
import time
from uuid import uuid4

from dragonlab.jobs import IMAGE, NAMESPACE, make_job, script_text

ROOT = Path(__file__).resolve().parents[1]
SSH = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=8",
       "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3"]
KUBE = ["env", "K3S_CONFIG_FILE=/dev/null", "/usr/local/bin/k3s", "kubectl",
        "--kubeconfig=/etc/maclab/submit.kubeconfig", "-n", NAMESPACE]
PROBE = r"""
set -e
uname -ms
if [ "$(uname -s)" = Darwin ]; then
  sw_vers -productVersion
  for k in hw.model machdep.cpu.brand_string hw.physicalcpu hw.logicalcpu hw.memsize kern.hv_support; do
    sysctl "$k" || true
  done
  df -h "$HOME"
  command -v avconvert || true
  for binary in "$HOME/.local/share/dragon-warriors/cpython-3.14-20261215/bin/python3" /usr/local/bin/python3; do
    if [ -x "$binary" ]; then "$binary" -V; break; fi
  done
else
  hostname
  nproc
  free -h
  df -h /
  ip -brief -4 address
  command -v python3 || true
fi
command -v ffmpeg || true
"""


def alias(value):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}", value):
        raise argparse.ArgumentTypeError("Use a simple SSH config alias, e.g. dragon-warrior-3")
    return value


def remote(host, cmd, **kwargs):
    return sp.run(["ssh", "-T", *SSH, host, cmd], check=True, **kwargs)


def kube(args, payload=None, tunnel=False):
    cmd = shlex.join([*KUBE, *args])
    if tunnel:
        return sp.run(["ssh", "-T", *SSH, "-o", "ExitOnForwardFailure=yes", "-L",
                       "127.0.0.1:18080:127.0.0.1:18080", "lab-api", cmd], check=True)
    return remote("lab-api", cmd, input=payload, timeout=90)


def inspect_node(host):
    try:
        p = remote(host, "sh -s", input=PROBE.encode(), capture_output=True, timeout=25)
        print(f"[{host}]\n{p.stdout.decode(errors='replace')}", flush=True)
        return True
    except (sp.SubprocessError, OSError) as exc:
        print(f"[{host}] {error_text(exc)}", file=sys.stderr)
        return False


def error_text(exc):
    return (getattr(exc, "stderr", None) or str(exc).encode()).decode(errors="replace").strip()


def video(host, src, dest, engine, log):
    """Stage one file. Never overwrite originals. Clean only our two generated files."""
    stage = "maclab-" + uuid4().hex
    source = stage + "/in" + src.suffix.lower()
    target = stage + "/out.mp4"
    tmp = dest.with_suffix(".partial")
    if engine == "avconvert":
        argv = ["/usr/bin/avconvert", "--source", source, "--preset", "Preset1280x720", "--output", target]
    else:
        argv = ["ffmpeg", "-nostdin", "-v", "error", "-i", source, "-map", "0:v:0", "-map", "0:a:0?",
                "-vf", "scale=-2:min(720\\,ih)", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
                "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-map_metadata", "-1",
                "-movflags", "+faststart", target]
    cmd = 'export PATH="$HOME/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"; ' + shlex.join(argv)
    opts = dict(stdout=log, stderr=sp.STDOUT, timeout=7200)
    tool = "test -x /usr/bin/avconvert" if engine == "avconvert" else 'PATH="$HOME/bin:/usr/local/bin:/opt/homebrew/bin:$PATH" command -v ffmpeg'
    remote(host, f"{tool} && mkdir -m 700 {stage}", **opts)
    converted = False
    try:
        sp.run(["scp", "-q", *SSH, "./" + src.name, host + ":" + source],
               cwd=src.parent, check=True, **opts)
        remote(host, cmd, **opts)
        converted = True
        sp.run(["scp", "-q", *SSH, host + ":" + target, "./" + tmp.name],
               cwd=dest.parent, check=True, **opts)
        if tmp.stat().st_size == 0:
            raise ValueError("Empty conversion output")
        tmp.rename(dest)
    finally:
        if converted and not dest.exists():
            print(f"Retrieve the staged output from {host}:{target} before cleanup", file=sys.stderr)
        else:
            try:
                remote(host, f"rm -f {source} {target} && rmdir {stage}", **opts)
            except (sp.SubprocessError, OSError):
                print(f"Check leftover stage {host}:{stage}", file=sys.stderr)


def dispatch(hosts, count, action, outdir):
    """One active item per worker. Retire failing workers without replaying ambiguous jobs."""
    outdir.mkdir(parents=True, exist_ok=False)
    pending = queue.Queue()
    for i in range(count):
        pending.put(i)
    results = [dict(index=i, status="unassigned") for i in range(count)]

    def worker(host):
        while True:
            try:
                i = pending.get_nowait()
            except queue.Empty:
                return
            row = results[i]
            prefix = outdir / f"{i:04d}"
            start = time.monotonic()
            row.update(host=host)
            try:
                with prefix.with_suffix(".log").open("wb") as log:
                    action(host, i, prefix, log)
                row["status"] = "ok"
            except (sp.SubprocessError, OSError, ValueError) as exc:
                row.update(status="failed", reason=error_text(exc))
            row["seconds"] = round(time.monotonic() - start, 3)
            print(f"[{host}] {i} {row['status']} in {row['seconds']}s", flush=True)
            if row["status"] != "ok":
                return

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(hosts)) as pool:
        list(pool.map(worker, hosts))
    (outdir / "run.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("Results saved in", outdir)
    return int(any(r["status"] != "ok" for r in results))


def run_batch(a):
    outdir = ROOT / "runs" / (time.strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:6])
    if a.action == "video":
        files = [Path(src).resolve(strict=True) for src in a.files]
        if any(not x.is_file() or x.suffix.lower() not in (".mov", ".mp4", ".m4v") for x in files):
            raise ValueError("Provide MOV, MP4 or M4V files")
        count = len(files)

        def action(host, i, prefix, log):
            log.write((files[i].name + "\n").encode())
            log.flush()
            video(host, files[i], prefix.with_suffix(".mp4"), a.engine, log)
    else:
        code = script_text(a.script).encode()
        count = a.parts
        if not 1 <= count <= 10000:
            raise ValueError("Use 1..10000 parts")

        def action(host, i, prefix, log):
            env = {"PARTS": str(count), "JOB_COMPLETION_INDEX": str(i), "NODE_NAME": host}
            opts = dict(input=code, stdout=log, stderr=sp.STDOUT, timeout=3600)
            if a.action == "local":
                sp.run([sys.executable, "-B", "-u", "-"], env={**os.environ, **env}, check=True, **opts)
            else:
                cmd = ["env", *[f"{k}={v}" for k, v in env.items()]]
                if a.python:
                    cmd.extend([a.python, "-B", "-u", "-"])
                else:
                    cmd.extend(["/bin/sh", "-c",
                                'py="$HOME/.local/share/dragon-warriors/cpython-3.14-20261215/bin/python3"; '
                                '[ -x "$py" ] || py=/usr/local/bin/python3; exec "$py" -B -u -'])
                remote(host, shlex.join(cmd), **opts)
    if a.action == "local":
        if not 1 <= a.parallel <= 32:
            raise ValueError("Use 1..32 local slots")
        hosts = [f"local-{i}" for i in range(min(count, a.parallel))]
    else:
        hosts = a.hosts
    return dispatch(hosts, count, action, outdir)


def collect(name):
    """Download one JSON record per completed index. Reject missing or ambiguous results."""
    def fetch(*args):
        return remote("lab-api", shlex.join([*KUBE, *args]), stdout=sp.PIPE, timeout=60).stdout

    job = json.loads(fetch("get", "job", name, "-o", "json"))
    conditions = job.get("status", {}).get("conditions", [])
    if job["spec"].get("completionMode") != "Indexed" or not any(
            c.get("type") == "Complete" and c.get("status") == "True" for c in conditions):
        raise ValueError("Expected a completed indexed Job. Check ./lab status and ./lab logs first.")
    count = job["spec"]["completions"]
    pods = json.loads(fetch("get", "pods", "-l", "batch.kubernetes.io/job-name=" + name, "-o", "json"))
    selected = {}
    for pod in pods["items"]:
        if pod["status"]["phase"] != "Succeeded":
            continue
        meta = pod["metadata"]
        if not any(owner["uid"] == job["metadata"]["uid"] for owner in meta.get("ownerReferences", [])):
            continue
        idx = int(meta["annotations"]["batch.kubernetes.io/job-completion-index"])
        if idx in selected:
            raise ValueError(f"More than one successful pod at index {idx}. Inspect logs before combining.")
        selected[idx] = meta["name"]
    if set(selected) != set(range(count)):
        raise ValueError("Incomplete pod history. Check TTL and job logs before retrying.")
    results = []
    for idx in range(count):
        record = json.loads(fetch("logs", selected[idx], "-c", "worker", "--tail=-1"))
        if not isinstance(record, dict) or record.get("index") != idx:
            raise ValueError(f"Expected one JSON object with index {idx} on stdout")
        results.append(record)
    folder = ROOT / "runs" / (name + "-" + uuid4().hex[:6])
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("Results saved in", folder / "results.json")


def parser():
    p = argparse.ArgumentParser(description="Submit trusted jobs from macOS or Linux.")
    commands = p.add_subparsers(dest="action", required=True)
    sub = {n: commands.add_parser(n, help=h) for n, h in {
        "probe": "inspect named hosts over SSH",
        "local": "exercise a script locally without network access by the launcher",
        "ssh": "run Python shards directly on the named hosts",
        "video": "copy, transcode and retrieve one preview per file over SSH",
        "render": "print a Kubernetes Job as JSON without connecting",
        "submit": "send a Job to K3s via lab-api and return",
        "status": "list Jobs, CronJobs, pods and services",
        "collect": "save one JSON object per successful index to a local results file",
        "logs": "read all available pod logs for a Job",
        "view": "open the demo service on http://127.0.0.1:18080"
    }.items()}
    sub["probe"].add_argument("hosts", nargs="+", type=alias)
    for n in ("local", "ssh", "submit", "render"):
        sub[n].add_argument("script")
        sub[n].add_argument("--parts", default=1, type=int)
    for n in ("local", "submit", "render"):
        sub[n].add_argument("--parallel", default=1, type=int)
    for n in ("submit", "render"):
        sub[n].add_argument("--cpu", type=int, default=500, help="millicores per pod")
        sub[n].add_argument("--memory", type=int, default=512, help="MiB per pod")
        sub[n].add_argument("--pool", help="match a maclab.pool node label")
        sub[n].add_argument("--image", default=IMAGE, help="trusted amd64 image with python on PATH")
    for n in ("ssh", "video"):
        sub[n].add_argument("--hosts", nargs="+", required=True, type=alias)
    sub["ssh"].add_argument("--python", help="override the per-user or /usr/local/bin/python3 interpreter")
    sub["video"].add_argument("files", nargs="+")
    sub["video"].add_argument("--engine", choices=["avconvert", "ffmpeg"], default="avconvert")
    sub["collect"].add_argument("name", type=alias)
    sub["logs"].add_argument("name", type=alias)
    return p


def main():
    a = parser().parse_args()
    try:
        if hasattr(a, "hosts") and (len(a.hosts) > 32 or len(set(a.hosts)) != len(a.hosts)):
            raise ValueError("Use up to 32 unique aliases")
        if a.action == "probe":
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(a.hosts)) as workers:
                outcomes = list(workers.map(inspect_node, a.hosts))
                return int(not all(outcomes))
        if a.action in ("local", "ssh", "video"):
            return run_batch(a)
        if a.action in ("render", "submit"):
            obj = make_job(script_text(a.script), a.parts, a.parallel, a.cpu, a.memory, a.pool, a.image)
            data = json.dumps(obj, indent=2)
            if a.action == "render":
                print(data)
            else:
                print("Job name:", obj["metadata"]["name"], flush=True)
                kube(["create", "-f", "-"], data.encode())
        elif a.action == "status":
            kube(["get", "jobs,cronjobs,pods,services", "-o", "wide"])
        elif a.action == "collect":
            collect(a.name)
        elif a.action == "logs":
            kube(["logs", "-l", "batch.kubernetes.io/job-name=" + a.name,
                  "--prefix=true", "--tail=-1", "--max-log-requests=32"])
        elif a.action == "view":
            print("Open http://127.0.0.1:18080 after forwarding starts. Ctrl+C closes it.", flush=True)
            kube(["port-forward", "--address=127.0.0.1", "svc/echo", "18080:8080"], tunnel=True)
        return 0
    except (OSError, SyntaxError, ValueError, KeyError, sp.SubprocessError) as exc:
        print(error_text(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
