# 4 · Offload work, schedule it and get the result back

## Which route fits the job?

| Work | Start with | How it scales |
|---|---|---|
| One small script or Mac-specific API | Direct SSH | One task per alias with a shared pending queue on the M5 |
| A directory of videos | Native `avconvert` or Debian `ffmpeg` over SSH | One file per host. Check transfer cost first |
| CPU sweeps, tests, media analysis on independent files | Indexed Job | One logical index per partition. Limit parallel pods and choose a pool |
| Nightly maintenance | CronJob | K3s creates discrete Jobs on a clock, even if every controller sleeps |
| Small HTTP service | Deployment and ClusterIP | Replace failed pods. Add replicas only for a stateless service that needs them |
| Single large process needing 24 GiB | A machine with enough RAM | It cannot borrow RAM from another Mac. Split the algorithm or keep it on the larger machine |

## First useful batch

Run these from the repository root on a macOS or Linux controller.

```sh
./lab local examples/shards.py --parts 6 --parallel 2
./lab ssh examples/shards.py --parts 6 --hosts dragon-warrior-3 dragon-warrior-4
./lab submit examples/shards.py --parts 6 --parallel 2 --cpu 500 --memory 512 --pool worker
./lab status
./lab logs py-0123456789ab
./lab collect py-0123456789ab
```

Use the worker selector only after the first i7 guest has joined. Use the actual Job ID returned by `submit`. Any configured controller can query a submitted job. Run `collect` after completion on the machine where you want the result. The script emits one JSON object per shard with a numeric `index`. The collector looks up successful pods owned by this exact Job, checks for missing or duplicate indexes and writes a single ordered `runs/<job>-<suffix>/results.json`. It uses one SSH call per result, appropriate for small batches. Logs may disappear on eviction, rotation or automatic cleanup. A regular status check cannot replace durable artifact storage.

For the sample, sum the results from the printed path using this command with your actual filename.

```sh
python3 -c 'import json,sys; print(sum(x["primes"] for x in json.load(open(sys.argv[1]))))' runs/REPLACE/results.json
```

Expected total **17,984**. This deliberately small check tests partitioning and correctness. It will often finish faster locally because of container startup and SSH overhead. Increase task size to minutes before comparing throughput.

### Write a Python worker once

```python
import json, os
i = int(os.environ["JOB_COMPLETION_INDEX"])
n = int(os.environ["PARTS"])
items = list(range(10000))
value = sum(x*x for x in items[i::n])
print(json.dumps({"index": i, "parts": n, "sum_squares": value}))
```

Save a trusted, self-contained script in the project and substitute its path for `examples/shards.py`. Read `NODE_NAME` for placement. Avoid local imports, `__file__`, interactive input and secrets. Local and SSH transport use standard input. The Kubernetes command embeds the source in the Job specification, encoded only to preserve special characters. Anyone with suitable API access can read that code. The launcher caps scripts at 32 KiB. Use a prebuilt image for dependencies. Configure that image with Python on PATH. The default worker has a read-only root, non-root UID 10001 and a writable 192 MiB temporary volume.

## What the scheduler decides

- **Parts** are the number of results required. **Parallelism** caps how many pods the Job controller targets at once. Six parts at parallelism two means up to two active work items at a time in ordinary operation. Each completion frees a slot. Retries and terminating pods may overlap.
- **Requests** are used to fit a pod on a node. A 500m CPU request equals half a logical CPU. Performance varies across processor generations. The starter makes requests and limits equal. CPU over the limit is throttled. Excess memory may cause OOM termination. The kernel, OS and K3s run in the same VM.
- **Example capacity** on a 2-vCPU server guest is 1.5 CPU after the template reserves 500m. Subtract currently scheduled system pods and the echo service before dividing by the job request. On a 2-vCPU worker, the template reserves 400m, leaving 1.6 CPU before other pods. These figures are configuration budgets. Measure throughput on the real guests.
- For each eligible node calculate `min(floor(freeRequestedCPU / jobCPU), floor(freeRequestedMemory / jobMemory))`, where free means allocatable minus requests already placed. Sum those slots, then cap by Job parallelism and remaining quota. Include storage, taints and placement constraints. `kubectl top` reports actual use. The scheduler uses reservations to decide which pods fit.
- **Pilot quota** is 4 CPU and 8 GiB of requests for the whole namespace, plus limit ceilings and a pod count. With a 50m service and a running 100m nightly check, the CPU budget admits seven 500m jobs' pods before other constraints. A 4-core request cannot fit this namespace alongside the service. The starter quota is conservative. Change it after measuring.
- **Placement** prefers spreading a Job's pods by hostname using `ScheduleAnyway`. Several can still share a node. `--pool worker` uses a hard selector that excludes the server unless you labeled it too. Leave the pool off for a single node. Avoid hard anti-affinity until enough machines stay awake.
- **Retries and timeouts** are capped at two retries across the Job and an active deadline of one hour. Kubernetes can start an index more than once. Use stable input IDs, deterministic output keys and atomic publication. Store important results before the 24-hour cleanup. The SSH path deliberately leaves uncertain failures for review.
- Kubernetes handles placement and desired concurrency. It does not rank your Macs by measured CPU speed or promise FIFO ordering. For a few batches start with bounded parallelism. If unrelated users later compete for capacity, consider Kueue with explicit quotas and admission ordering. Add it only after measuring real queue contention.

### Example tuning sequence

From dragon-warrior-1 as administrator, inspect `sudo k3s kubectl describe node dragon-warrior-3`, `sudo k3s kubectl top nodes`, `sudo k3s kubectl -n maclab describe quota starter` and `sudo k3s kubectl -n maclab get events --sort-by=.metadata.creationTimestamp`. If a Job exists but has zero pods, inspect `describe job` for failed creation or quota errors. If a pod is Pending use `describe pod` for insufficient CPU, wrong labels, unbound storage or image errors.

Start with one CPU-bound item on a worker. Measure repeated runs at 1, 2 and 3 concurrent items for at least several minutes. Label a proven node with `sudo k3s kubectl label node dragon-warrior-3 maclab.pool=fast --overwrite` and submit with `--pool fast`. This replaces its worker label value. Use a second independent label for additional traits such as AVX2 or media capability if needed. Verify CPU features **inside** the VM before depending on them. In threaded programs bound library threads, for example `OMP_NUM_THREADS=1` and `OPENBLAS_NUM_THREADS=1` before importing those libraries.

## Scheduled tasks and services

The example Deployment runs one internal HTTP endpoint. Readiness gates traffic. Liveness restarts an unresponsive process. It returns its node name at `/` and 256 KiB at `/data`. Test from any configured controller with `./lab view`. Keep this diagnostic service private. The tunnel is available only while the command runs.

The example CronJob is **paused**. It runs a DNS and payload check at 02:15 India time when enabled. The ten-minute starting deadline bounds late starts and `Forbid` prevents overlapping scheduled runs of that CronJob. A missed run can be skipped. Design the task to handle duplicate execution. On dragon-warrior-1 test it manually before enabling it.

```sh
name="trial-$(date +%s)"
sudo k3s kubectl -n maclab create job "$name" --from=cronjob/nightly-check
sudo k3s kubectl -n maclab wait --for=condition=complete "job/$name" --timeout=150s
sudo k3s kubectl -n maclab logs "job/$name"
```

To enable the schedule on dragon-warrior-1, run the first line below. The second line pauses subsequent schedules when you want to stop. Changing the template and reapplying it also restores its declared state.

```sh
sudo k3s kubectl -n maclab patch cronjob nightly-check --type=merge -p '{"spec":{"suspend":false}}'
# To pause later
sudo k3s kubectl -n maclab patch cronjob nightly-check --type=merge -p '{"spec":{"suspend":true}}'
```

For an always-on application replace the test handler with your own image, adjust the probes and define durable storage. A single VM outage can interrupt the service. Keep replicas stateless when distributing them across physical machines. Expose only what is necessary over a private path.

## Video without a registry

Start with one short, non-sensitive SDR clip. Check the native tool and its supported presets on each Mac using `ssh dragon-warrior-3 /usr/bin/avconvert --help`. Try one host before adding another.

```sh
./lab video ~/Movies/test.mov --hosts dragon-warrior-3
./lab video ~/Movies/a.mov ~/Movies/b.mov --hosts dragon-warrior-3 dragon-warrior-4
```

The launcher copies each selected input into a unique private working directory under that account, converts it with `Preset1280x720`, and downloads a numbered MP4 to `runs/`. The corresponding .log records the original basename and encoder messages. Files are scheduled independently. One file goes to one machine. Originals are untouched. After normal retrieval the remote staging files are removed. If retrieval fails after conversion, the launcher prints the remote path for recovery. Check for orphaned staging directories after interruptions. Keep enough room for both source and preview on each worker.

If the preset, decoder or container is unavailable on a particular Mac, the Debian guest is a separate FFmpeg path. Install `sudo apt install ffmpeg` inside a guest. Use a dedicated non-admin guest account for media work, give it the submit key and a separate SSH alias such as `media1`. The guest package is used only for this SSH path. Use an explicit PATH or `~/bin/ffmpeg` on macOS if you have a separately verified compatible Intel build.

```sh
./lab video ~/Movies/test.mov --engine ffmpeg --hosts media1
```

The FFmpeg example uses CPU H.264 with two encoding threads and AAC, caps height at 720 and preserves the main video and optional first audio track. These presets are intended for previews. Check orientation, color, audio sync and timestamps, especially with variable frame rates or HDR. It does not perform HDR tone mapping or preserve every track. Native AVFoundation may use hardware depending on the model, codec and OS. No Intel Quick Sync, VideoToolbox, AMD GPU or M5 media engine is assumed accessible inside a Linux VM. Avoid simultaneously saturating macOS and its guest. K3s cannot account for a native SSH job using the same CPU.

### Optional Kubernetes FFmpeg benchmark

This uses a synthetic five-second clip. It requires a builder on the M5 that supports Docker Buildx and a Linux amd64 target. No external registry or push is needed. Build from the small Dockerfile directory alone. Use a unique local tag with each build. The image must be present on **every** eligible node before submitting.

```sh
docker buildx build --platform linux/amd64 -t localhost/maclab-ffmpeg:v1 --load examples/ffmpeg
mkdir -p private
docker save -o private/ffmpeg-v1.tar localhost/maclab-ffmpeg:v1
scp private/ffmpeg-v1.tar lab-admin:ffmpeg-v1.tar
ssh -t lab-admin 'sudo k3s ctr images import ffmpeg-v1.tar'
```

Repeat the copy and import for each worker alias, then verify `sudo k3s ctr images list` on each guest. An image missing locally can produce ImagePullBackOff because the tag points at localhost. The launcher uses `IfNotPresent`. The M5 is arm64 and the guests are amd64. Building for the wrong platform can cause an exec format error. A separate arm64 lab, if ever desired, needs a matching image and a different node selector.

```sh
./lab submit examples/encode.py --parts 3 --parallel 2 --cpu 1000 --memory 768 --image localhost/maclab-ffmpeg:v1
```

This tests encoding and FFprobe frame count inside the pod. It returns frames per second and file size, then removes the scratch clip. Real media needs a data path. Avoid large files in environment variables, ConfigMaps or Job definitions.

## Storage and performance decisions

| Data | Start here | Scaling step |
|---|---|---|
| Single-record results | JSON logs plus `collect` | Durable object per input and an index of results |
| Media files | Upload once per independent file by SCP | Wired NAS with read-only source export and writable output per run |
| Disposable intermediates | Size-bounded `emptyDir` | Dedicated scratch SSD, with eviction monitoring |
| Stateful app data | K3s local-path PVC and separate backup | Shared or replicated storage after testing restore and recovery |

K3s local-path volumes live on one node. Rescheduling does not move the bytes. A NAS is an optional independent storage host. A future NFSv4 setup needs `nfs-common` on each guest, server-side export restrictions, a persistent volume and claim, appropriate UID/GID permissions, and TCP 2049 only from allowed nodes. Restricted pods can mount PVCs. Keep the input read-only, write to a unique temporary name and rename within the same output filesystem. NetworkPolicy changes are needed for pod-initiated object storage traffic. The starter does not deploy a NAS or an object store. Using a share on the M5 makes jobs depend on the M5 staying awake.

For a single long video, start with file-level work or divide analysis into independent time ranges with overlap and stable timestamps. Encoding across arbitrary cuts adds keyframe, audio, color and concatenation issues. Compare end-to-end wall time against the M5 Pro before adding complexity.

| Trial | Input size | Upload s | Queue / pull s | Compute s | Return s | Total s | Valid output |
|---|---:|---:|---:|---:|---:|---:|---|
| M5 local | | | | | | | |
| One native Intel Mac | | | | | | | |
| One guest | | | | | | | |
| Two Macs at once | | | | | | | |

Compare a cold run and three warm runs on identical inputs. Record actual power at the wall if available. Monthly energy in kWh is average watts multiplied by 24 and 30, divided by 1000. The cluster earns its place when it increases batch throughput, frees the main computer or keeps recurring work running unattended.
