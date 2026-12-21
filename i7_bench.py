"""Run the i7 pair by default or the second i9 in a separate, explicit run."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import threading
from time import perf_counter
import urllib.request
import zipfile
import dragon2

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "private" / "i7-cache"
HOSTS = ("dragon-warrior-3", "dragon-warrior-4")
DRAGON2_OPTIONS = []
TAG = "20261215"
PROJECT = "astral-sh/python-build-standalone"
API = "https://api.github.com/repos/" + PROJECT + "/releases"
PYHOME = ".local/share/dragon-warriors/cpython-3.14-" + TAG
PY = PYHOME + "/bin/python3"
WHEEL = "imageio_ffmpeg-0.6.0-py3-none-win_amd64.whl"
WHEEL_SHA = "02fa47c83703c37df6bfe4896aab339013f62bf02c5ebf2dce6da56af04ffc0a"
SSH = ["ssh", "-T", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", "-oForwardAgent=no",
       "-oConnectTimeout=8", "-oClearAllForwardings=yes", "-oServerAliveInterval=10", "-oServerAliveCountMax=3"]
LOCK = threading.Lock()
SECONDS, FPS = 8, 30


def checked(args, data=b"", timeout=90):
    p = subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if p.returncode:
        detail = (p.stderr or p.stdout).decode(errors="replace").strip()[-480:]
        raise RuntimeError(detail or f"{Path(args[0]).name} failed with status {p.returncode}")
    return p


def ssh(host, command, data=b"", timeout=90):
    options = DRAGON2_OPTIONS if host == dragon2.NODE else []
    return checked([*SSH, *options, host, command], data=data, timeout=timeout)


def get_bytes(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "dragon-warriors-i7/1"})
    with urllib.request.urlopen(req, timeout=45) as response:
        if not response.url.startswith("https://"):
            raise RuntimeError("Expected HTTPS download")
        data = response.read(limit + 1)
    if len(data) > limit:
        raise RuntimeError("Unexpected download size")
    return data


def get_json(url):
    return json.loads(get_bytes(url, 16 * 1024**2))


def fetch(url, filename, digest):
    if not re.fullmatch("[0-9a-f]{64}", digest) or not url.startswith("https://"):
        raise ValueError("Missing SHA-256 or HTTPS URL")
    CACHE.mkdir(parents=True, exist_ok=True)
    dest = CACHE / filename
    if dest.is_file() and sha256(dest.read_bytes()).hexdigest() == digest:
        return dest
    content = get_bytes(url, 100 * 1024**2)
    if sha256(content).hexdigest() != digest:
        raise ValueError("Download checksum mismatch for " + filename)
    tmp = dest.with_suffix(".tmp-" + secrets.token_hex(5))
    tmp.write_bytes(content)
    tmp.replace(dest)
    return dest


def python_asset(assets):
    for a in assets:
        name = a["name"]
        if not re.fullmatch(r"cpython-3\.14\.\d+\+" + TAG + r"-x86_64-apple-darwin-install_only\.tar\.gz", name):
            continue
        url = a["browser_download_url"]
        prefix = f"https://github.com/{PROJECT}/releases/download/{TAG}/"
        digest = a.get("digest") or ""
        if not url.startswith(prefix) or not re.fullmatch("sha256:[0-9a-f]{64}", digest):
            raise ValueError("Missing release checksum or unexpected Python origin")
        return fetch(url, name, digest[7:]), digest[7:]
    return None


def python_download():
    release = get_json(f"{API}/tags/{TAG}")
    if release["tag_name"] != TAG or release.get("prerelease") or release.get("draft"):
        raise ValueError("Unexpected Python release")
    chosen = python_asset(release.get("assets", []))
    if chosen:
        return chosen
    for page in range(1, 16):
        items = get_json(f"{API}/{int(release['id'])}/assets?per_page=100&page={page}")
        chosen = python_asset(items)
        if chosen:
            return chosen
        if len(items) < 100:
            break
    raise RuntimeError("No Intel macOS CPython 3.14 install-only archive for release " + TAG)


def locate_ffmpeg():
    # Use only the Windows wheel member, after checking its complete archive.
    if sys.platform != "win32":
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("This controller needs FFmpeg for the synthetic video test")
        return ffmpeg
    meta = get_json("https://pypi.org/pypi/imageio-ffmpeg/0.6.0/json")
    url = next(item["url"] for item in meta["urls"] if item["filename"] == WHEEL)
    if not url.startswith("https://files.pythonhosted.org/"):
        raise ValueError("Unexpected FFmpeg wheel origin")
    wheel = fetch(url, WHEEL, WHEEL_SHA)
    with zipfile.ZipFile(wheel) as z:
        members = [x for x in z.namelist() if re.fullmatch(r"imageio_ffmpeg/binaries/ffmpeg[^/]*\.exe", x)]
        if len(members) != 1:
            raise ValueError("Unexpected FFmpeg archive contents")
        exe = CACHE / ("ffmpeg-" + secrets.token_hex(6) + ".exe")
        with z.open(members[0]) as src, exe.open("xb") as target:
            shutil.copyfileobj(src, target)
    return str(exe)


def make_video(ff, dest):
    checked([ff, "-nostdin", "-v", "error", "-f", "lavfi", "-i",
             f"testsrc2=size=1920x1080:rate={FPS}:duration={SECONDS}", "-an", "-c:v", "libx264",
             "-pix_fmt", "yuv420p", "-threads", "2", "-preset", "veryfast", "-crf", "22",
             "-movflags", "+faststart", "-n", str(dest)])


def validate_video(ff, filename):
    decoded = checked([ff, "-nostdin", "-hide_banner", "-xerror", "-i", str(filename),
                       "-map", "0:v:0", "-an", "-progress", "pipe:1", "-nostats", "-f", "null", "-"])
    frames = re.findall(rb"(?m)^frame=\s*(\d+)", decoded.stdout)
    count = int(frames[-1]) if frames else 0
    if not re.search(rb"Video:[^\n]*\b1280x720\b", decoded.stderr) or abs(count - FPS * SECONDS) > 1:
        raise ValueError(f"Expected 720p and {FPS * SECONDS} frames, decoded {count}. Inspect {filename.name}.")
    return count


def setup_python(host, stage, archive):
    probe = ssh(host, f"if [ -x {PY} ]; then {PY} -I -B -V; fi").stdout.strip()
    if probe:
        if not probe.startswith(b"Python 3.14."):
            raise RuntimeError("Existing destination contains a different Python")
        return probe.decode() + " (existing per-user install)"
    file, digest = archive.result()
    ssh(host, f"umask 077 && cat > {stage}/python.tar.gz", file.read_bytes(), 180)
    # A unique staging directory and a no-clobber move protect existing installations.
    cmd = f"""set -eu
umask 077
cd "$HOME"
[ ! -e {PYHOME} ] && [ ! -L {PYHOME} ] || exit 65
echo '{digest}  {stage}/python.tar.gz' | /usr/bin/shasum -a 256 -c - >/dev/null
/usr/bin/tar -xzf {stage}/python.tar.gz -C {stage}
{stage}/python/bin/python3 -I -B -c 'import sys, ssl, platform, multiprocessing; assert sys.version_info[:2] == (3,14) and platform.machine() == "x86_64"'
mkdir -p .local/share/dragon-warriors
/bin/mv -n {stage}/python {PYHOME}
{PY} -I -B -V
"""
    return ssh(host, "/bin/sh -s", cmd.encode(), 180).stdout.decode().strip() + " (installed)"


def cpu_trial(host, stage):
    ssh(host, f"cat > {stage}/cpu.py", (ROOT / "i7_cpu.py").read_bytes())
    result = ssh(host, f"/usr/bin/caffeinate -i {PY} -I -B {stage}/cpu.py", timeout=180)
    return json.loads(result.stdout)


def video_trial(host, stage, media, out):
    ff, source = media.result()
    payload = source.read_bytes()
    start = perf_counter()
    ssh(host, f"cat > {stage}/in.mp4", payload, 150)
    upload = perf_counter() - start
    # The Mac times only avconvert. SSH, transfers and controller validation are outside this timer.
    cmd = (f"env LC_ALL=C /usr/bin/caffeinate -i /usr/bin/time -p /usr/bin/avconvert "
           f"--source {stage}/in.mp4 --output {stage}/out.mov --preset Preset1280x720")
    finished = ssh(host, cmd, timeout=180)
    timing = re.search(rb"(?m)^\s*real\s+([\d.]+)", finished.stderr + b"\n" + finished.stdout)
    if not timing or float(timing[1]) <= 0:
        raise RuntimeError("The Mac did not return a usable encode time")
    encode = float(timing[1])
    start = perf_counter()
    content = ssh(host, f"cat {stage}/out.mov", timeout=150).stdout
    download = perf_counter() - start
    dest = out / (host + "-720p.mov")
    dest.write_bytes(content)
    frames = validate_video(ff, dest)
    return dict(input_bytes=len(payload), input_sha256=sha256(payload).hexdigest(),
                output_bytes=len(content), output=dest.name, width=1280, height=720, frames=frames,
                upload_s=round(upload, 3), encode_s=encode, download_s=round(download, 3),
                encode_fps=round(frames / encode, 1))


def log(host, msg):
    with LOCK:
        print(f"[{host}] {msg}", flush=True)


def preflight(host):
    if host not in (*HOSTS, dragon2.NODE):
        raise ValueError("Unknown SSH alias")
    script = """set -eu
cd "$HOME"
test "$(uname -s)" = Darwin
test "$(uname -m)" = x86_64
/usr/sbin/sysctl -n machdep.cpu.brand_string
/usr/bin/sw_vers -productVersion
for field in hw.model hw.physicalcpu hw.logicalcpu hw.memsize kern.hv_support; do /usr/sbin/sysctl -n "$field"; done
/bin/df -kP "$HOME" | /usr/bin/awk 'END {print $4}'
if [ -x /usr/bin/avconvert ]; then echo yes; else echo no; fi
/usr/bin/pmset -g batt | head -1
"""
    lines = ssh(host, "/bin/sh -s", script.encode(), 22).stdout.decode().strip().splitlines()
    cpu = "i9-9880H" if host == dragon2.NODE else "i7-"
    if len(lines) < 3 or cpu not in lines[0]:
        raise RuntimeError(f"Expected {cpu} on {host}. Check the SSH destination.")
    source = next((name for name in ("AC Power", "Battery Power", "UPS Power") if name in lines[-1]), "Unknown")
    row = {"processor": lines[0], "macos": lines[1], "power": source}
    if len(lines) == 10:
        row.update(model=lines[2], physical_cores=int(lines[3]), logical_cpus=int(lines[4]),
                   ram_gib=int(lines[5]) // 2**30, hypervisor=lines[6] == "1",
                   free_gib=int(lines[7]) // 2**20, avconvert=lines[8] == "yes")
    if host == dragon2.NODE:
        if row.get("model") != "MacBookPro15,1":
            raise RuntimeError("Expected Dragon 2's MacBookPro15,1 before proceeding")
        primes = ssh(host, "/usr/bin/awk 'BEGIN {for(n=2;n<200000;n++){for(d=2;d*d<=n;d++){if(n%d==0)break}if(d*d>n)c++}print c}'")
        row["awk_primes"] = int(primes.stdout.strip())
        if row["awk_primes"] != 17984:
            raise RuntimeError("Unexpected prime count")
        log(host, "Built-in awk passed: 17,984 primes")
    return row


def trial(host, row, archive, media, out):
    stage = ".dragon-bench-" + secrets.token_hex(12)
    try:
        ssh(host, f"umask 077 && mkdir {stage}")
    except Exception as exc:
        row["errors"]["staging"] = str(exc)
        return
    try:
        try:
            log(host, "Checking Python and installing the per-user runtime if needed")
            row["python"] = setup_python(host, stage, archive)
            log(host, row["python"])
            log(host, "Benchmarking one and four CPU processes")
            row["cpu"] = cpu_trial(host, stage)
            log(host, f"CPU passed, {row['cpu']['parallel_tasks_s']} tasks/s with four processes")
        except Exception as exc:
            row["errors"]["python_cpu"] = str(exc)
            log(host, "Python/CPU failed: " + str(exc))
        try:
            log(host, "Converting and decoding the 8-second test clip")
            row["video"] = video_trial(host, stage, media, out)
            log(host, f"720p video passed, {row['video']['encode_fps']} fps")
        except Exception as exc:
            row["errors"]["video"] = str(exc)
            log(host, "Video failed: " + str(exc))
    finally:
        try:
            # This is the one freshly-created, random directory in the SSH user's home.
            ssh(host, f'cd "$HOME" && /bin/rm -rf ./{stage}', timeout=35)
        except Exception:
            row["errors"]["cleanup"] = "Confirm temporary directory removal on Mac: " + stage


def report(out, data):
    (out / "results.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    def table_row(host, r):
        cpu, video = r.get("cpu", {}), r.get("video", {})
        passed = "Passed" if not r["errors"] and cpu and video else "Check log"
        link = f'<a href="{host}-720p.mov">720p clip</a>' if video else ""
        fields = [host, passed, r.get("power", "-"), r.get("python", "-"), cpu.get("serial_tasks_s", "-"),
                  cpu.get("parallel_tasks_s", "-"), cpu.get("speedup", "-"),
                  video.get("encode_fps", "-"), video.get("upload_s", "-"),
                  video.get("encode_s", "-"), video.get("download_s", "-")]
        return "<tr>" + "".join(f"<td>{escape(str(x))}</td>" for x in fields) + f"<td>{link}</td></tr>"
    rows = "".join(table_row(host, row) for host, row in data.items())
    errors = "".join(f"<p><b>{host} / {escape(step)}</b> &nbsp; {escape(error)}</p>"
                     for host, row in data.items() for step, error in row["errors"].items())
    html = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<title>Dragon Warriors | Intel benchmark</title>
<style>body{{font:16px/1.5 system-ui;margin:5%;color:#193235;background:#f7faf9}}
h1{{letter-spacing:-1px}}table{{border-collapse:collapse;background:white;width:100%}}
td,th{{padding:12px;text-align:left;border-bottom:1px solid #d6e0dc}}
th{{background:#134d48;color:white}}a{{color:#075e57}}section{{color:#952c13}}p{{max-width:85ch}}
small{{color:#42635f}}</style><small>DRAGON WARRIORS &nbsp; / &nbsp; {out.name}</small>
<h1>Intel Mac benchmark</h1>
<table><thead><tr><th>Host</th><th>Result</th><th>Power</th><th>Python</th><th>1 process<br>tasks/s</th>
<th>4 processes<br>tasks/s</th><th>Speedup</th><th>Encode<br>fps</th>
<th>Upload<br>s</th><th>Encode<br>s</th><th>Download<br>s</th><th>Output</th></tr></thead>
<tbody>{rows}</tbody></table><section>{errors}</section>
<p>CPU throughput uses the median of three timed samples after warming up.
Each task verifies 17,984 primes below 200,000. Higher throughput is faster.</p>
<p>Video uses 8 seconds of generated 1080p video at 30 fps on each selected Mac.
Only the Mac conversion is timed as encoding. The controller decodes the 720p result
to verify dimensions and frame count. Transfer times include opening SSH sessions.</p>
<a href="results.json">Detailed measurements</a></html>"""
    (out / "report.html").write_text(html, encoding="utf-8")


def main(dragon_2=False, interactive=False):
    hosts = (dragon2.NODE,) if dragon_2 else HOSTS
    label = "dragon-warrior-2" if dragon_2 else "i7"
    out = ROOT / "runs" / (datetime.now().strftime(label + "-%Y%m%d-%H%M%S-") + secrets.token_hex(2))
    out.mkdir(parents=True)
    data = {h: {"errors": {}} for h in hosts}
    print("Dragon Warriors   /  ", label, "benchmark\nResults:", out)
    print("Keep the selected Macs awake. Both battery and AC power are supported.")
    report(out, data)
    binaries = []

    def prepare_video():
        ff = locate_ffmpeg()
        if sys.platform == "win32":
            binaries.append(Path(ff))
        src = out / "input-1080p.mp4"
        make_video(ff, src)
        return ff, src

    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            if dragon_2:
                try:
                    DRAGON2_OPTIONS[:] = dragon2.connect(interactive)
                except Exception as exc:
                    data[dragon2.NODE]["errors"]["ssh_setup"] = str(exc)
                    log(dragon2.NODE, str(exc))
                    hosts = ()
            probes = {host: pool.submit(preflight, host) for host in hosts}
            active = []
            for host, probe in probes.items():
                try:
                    data[host].update(probe.result())
                    active.append(host)
                    log(host, "SSH connected, " + data[host]["processor"])
                except Exception as exc:
                    data[host]["errors"]["ssh_preflight"] = str(exc)
                    log(host, str(exc))
            if active:
                archive = pool.submit(python_download)
                media = pool.submit(prepare_video)
                work = {h: pool.submit(trial, h, data[h], archive, media, out) for h in active}
                for h, job in work.items():
                    try:
                        job.result()
                    except Exception as exc:
                        data[h]["errors"]["worker"] = str(exc)
    finally:
        report(out, data)
        for file in binaries:
            try:
                file.unlink(missing_ok=True)
            except OSError:
                print("Temporary FFmpeg binary still present:", file)
    print("Report:", out / "report.html")
    if "--open" in sys.argv and sys.platform == "win32":
        os.startfile(str(out / "report.html"))
    return int(any(row["errors"] for row in data.values()))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dragon-2", action="store_true", help="Target only dragon-warrior-2")
    parser.add_argument("--setup-ssh", action="store_true", help="Offer interactive first contact for Dragon 2")
    parser.add_argument("--open", action="store_true", help="Open the HTML report on Windows")
    args = parser.parse_args()
    if args.setup_ssh and not args.dragon_2:
        parser.error("--setup-ssh requires --dragon-2")
    raise SystemExit(main(args.dragon_2, args.setup_ssh))
