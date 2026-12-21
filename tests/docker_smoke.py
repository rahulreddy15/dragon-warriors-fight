"""Optional Docker engine check for Ubuntu in WSL, Windows or macOS. No cluster required."""
from pathlib import Path
import json
import subprocess
import sys
import argparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jobs import IMAGE, make_job, script_text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", action="store_true", help="use an already built local FFmpeg image")
    parser.add_argument("--plan", action="store_true", help="print a summary without using Docker")
    args = parser.parse_args()
    image = "localhost/maclab-ffmpeg:v1" if args.video else IMAGE
    script = ROOT / "examples" / ("encode.py" if args.video else "shards.py")
    n = 1 if args.video else 2
    spec = make_job(script_text(script), n, 1, image=image)["spec"]["template"]["spec"]
    command = spec["containers"][0]["command"]
    print(f"Image {image}, linux/amd64, {n} parts, test {script.name}", flush=True)
    if args.plan:
        return
    platform = subprocess.check_output(
        ["docker", "info", "--format", "{{.OSType}}"], text=True, timeout=25).strip()
    if platform != "linux":
        raise RuntimeError("A Linux container engine is required.")
    records = []
    for i in range(n):
        cmd = ["docker", "run", "--rm", "--network=none", "--read-only",
               "--security-opt=no-new-privileges", "--cap-drop=ALL", "--user=10001:10001",
               "--tmpfs=/tmp:rw,nosuid,nodev,size=192m,mode=1777", "--workdir=/tmp",
               "--platform=linux/amd64", "--memory=512m", "--cpus=1",
               "--pull=never" if args.video else "--pull=missing",
               "-e", "NODE_NAME=docker-test", "-e", f"PARTS={n}", "-e", f"JOB_COMPLETION_INDEX={i}",
               image, *command]
        row = json.loads(subprocess.check_output(cmd, timeout=600))
        if row["index"] != i:
            raise RuntimeError("Wrong index")
        print(row)
        records.append(row)
    if args.video:
        if records[0]["bytes"] < 1:
            raise RuntimeError("Empty test clip")
    elif sum(r["primes"] for r in records) != 17984:
        raise RuntimeError("Wrong shard total")
    print("Container test passed")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError) as exc:
        print(f"Container test could not complete: {exc}", file=sys.stderr)
        raise SystemExit(1)
