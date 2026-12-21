# Dragon Warriors task list

Updated 21 December 2026 · [Setup guide](README.md) · [Native results](#verified-native-results) · [Control plane](#single-server-acceptance) · [Worker rollout](#worker-rollout)

**Three Macs can run native jobs from Windows over Wi-Fi.** No Debian guest or live K3s node has been verified. Keep macOS on all four hosts. Dragon 1 remains the planned server. The M5 Pro will be the primary controller and Windows the secondary controller.

## What to do next

| Start independently | First action | Evidence to collect |
|---|---|---|
| Dragon 1 | Run `sh mac-inventory.sh dragon-warrior-1` from the checkout in macOS Terminal. [Download instructions](README.md#collect-the-mac-inventory) | Review the model, macOS build, hypervisor, space and network before choosing the VM settings |
| M5 Pro | Run the [local checks](README.md#start-on-the-m5-pro), then configure SSH for Dragons 2–4 | Six local shards total 17,984 primes and all three remote logins work without prompts |
| Windows and the three working Macs | Measure one transfer at a time, then repeat concurrently with the same files | Separate SSH startup, upload, compute, download and full elapsed time. Compare medians before buying networking hardware |

Check a box only when the stated outcome is observed. Record the date and a run ID or a short result with each change. Keep addresses, keys, tokens, raw logs, media and VM images outside Git. Conditional alternatives are listed separately.

## Verified native results

The two source runs are `dragon-warrior-2-20261221-223240-2fe0` and `i7-20261221-223556-d3e2`. Each controller run folder under `runs/` contains `report.html`, `results.json`, the input and the returned clips. The earlier failed attempts are superseded.

| Mac | CPU | macOS | Physical / logical cores | RAM | Free at test | Power |
|---|---|---|---:|---:|---:|---|
| [dragon-warrior-2](inventory/dragon-warrior-2.json) | i9-9880H | 15.8.4 | 8 / 16 | 16 GiB | 408 GiB | Battery |
| [dragon-warrior-3](inventory/dragon-warrior-3.json) | i7-4850HQ | 11.7.11 | 4 / 8 | 16 GiB | 435 GiB | AC |
| [dragon-warrior-4](inventory/dragon-warrior-4.json) | i7-4870HQ | 11.7.11 | 4 / 8 | 16 GiB | 205 GiB | AC |

| Dragon | 1 process, tasks/s | 4 processes, tasks/s | Speedup | Encode fps | Upload s | Encode s | Return s | Sum s | Transfer share |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2 | 9.276 | 35.765 | 3.86× | 77.7 | 1.765 | 3.090 | 2.201 | 7.056 | 56.2% |
| 3 | 6.833 | 25.381 | 3.71× | 77.9 | 6.261 | 3.080 | 9.450 | 18.791 | 83.6% |
| 4 | 7.261 | 27.487 | 3.79× | 115.9 | 3.311 | 2.070 | 7.568 | 12.949 | 84.0% |

Dragon 2 led the four-process CPU test. Dragon 4 converted this clip fastest. The i7s shared a concurrent run and the i9 ran alone. Transfers include SSH setup. The sum covers just the three timed stages and excludes controller preparation and validation. These differences leave Wi-Fi contention, sustained performance and encoder hardware unproven.

### Completed work

- [x] **V1** Collect the three [inventories](inventory/) and match model, OS, CPU, cores, RAM and virtualization support to both reports. All three hosts report hypervisor support.
- [x] **V2** Verify key-based SSH from Windows, per-user Python 3.14.11, CPU work and macOS `avconvert` on all three Macs. Both battery and AC are accepted. [Dragon 2 launcher](Start-dragon-2.cmd) · [i7 launcher](Start-i7.cmd)
- [x] **V3** Match the two HTML tables against the JSON records. All error maps are empty. Recompute throughput and speedup from three samples per mode with four tasks per sample and 17,984 primes per task.
- [x] **V4** Match input SHA-256 across both runs. Independently decode all three returned H.264 clips at 1280×720, 30 fps and 240 frames each. The shared source is 8 seconds of 1080p30 video.
- [x] **V5** Verify the local tooling. All 13 benchmark tests, 11 launcher tests and 5 inventory fixtures passed. `python check-i9.py --offline` returned 17,984 primes across six shards. The CPU and video Docker plans rendered.
- [x] **V6** Check [references.jsonl](references.jsonl) for 154 distinct source URLs and IDs, each with a nonempty summary and five nonempty key points. Recheck release compatibility before installing.

## Parallel work on the current Macs

### Controllers and native jobs

- [ ] **C1** On the M5 Pro, check out the project, verify SSH, SCP and Python 3.10+, run local shards, render a Job and run the launcher tests. Keep the M5 outside the node pool.
- [ ] **C2** Configure the M5's own keys and [SSH aliases](ssh-config.example) with actual account names. Verify host fingerprints and run `./lab probe dragon-warrior-2 dragon-warrior-3 dragon-warrior-4`. Check all three identities.
- [ ] **C3** Check the same three aliases with `lab.cmd probe` on Windows. The Dragon 2 launcher can use a private address override that the general launcher does not read. Confirm a fresh checkout works from the Desktop.
- [ ] **C4** From the M5, run `./lab ssh examples/shards.py --parts 6 --hosts dragon-warrior-2 dragon-warrior-3 dragon-warrior-4`. Confirm six unique indexes, a total of 17,984 and work on all three hosts. Interrupt one test worker and check how missing results are reported.
- [ ] **C5** Give routine use a single launcher for the verified hosts. Show per-host progress, failed shards and local output paths. Retest with one host asleep and preserve completed work.

### Wi-Fi and performance

- [ ] **N1** Confirm stable physical host leases and SSH aliases after sleep and wake. Keep host and guest addresses separate. Record the actual mappings privately.
- [ ] **N2** On one controller, time five empty SSH calls per Mac. Repeat a fixed large file transfer in both directions three times per Mac alone and three times concurrently. Verify file hashes and record median throughput, stalls and retries.
- [ ] **N3** Repeat the same video test solo and concurrently, including Dragon 2. Compare normal uploads with a pre-staged input. Record full wall time and valid outputs per minute separately from encoder fps.
- [ ] **N4** Compare Wi-Fi with a wired router port if transfer delays persist or a VM bridge fails. Wire Dragon 1 first for reliability. Add a switch only if wired links help and router ports run out. [Network tests and alternatives](docs/02-network.md)
- [ ] **N5** Test sustained CPU work at 1, 2 and 4 processes on each Mac and 8 on Dragon 2. Record steady throughput, slowdown and failed runs. Check sleep behavior and the battery condition flagged in all three inventories before unattended use.
- [ ] **N6** Compare a representative video on the M5 and the three Intel Macs using [native media jobs](docs/04-workloads.md#video-without-a-registry). Check audio sync, timestamps, orientation, size and quality. Decide where offloading saves time or frees the controller.

## Single-server acceptance

Complete this section on **dragon-warrior-1** before joining any agents. [Installation guide](docs/03-k3s.md) · [Live test instructions](README.md#test-the-i9-before-adding-workers)

- [ ] **S1** Collect and review Dragon 1's inventory. Confirm the actual i9, Sequoia build, hypervisor support, free SSD space, uptime and cooling. Do not copy Dragon 2's measurements.
- [ ] **S2** Install a compatible stable UTM on Dragon 1. Boot Debian 13 amd64 in hardware-accelerated x86_64 virtualization. Start with 2 vCPUs, 6 GiB RAM, 64 GiB virtual disk and a single virtio NIC. Verify the guest hostname `vm-dragon-warrior-1`.
- [ ] **S3** Test bridged Wi-Fi, reserve the guest lease and verify SSH from the M5 after a guest reboot. Check the guest interface, routes, DNS, clock, cgroups, disk, swap and overlap with pod and service networks. Record any fallback used.
- [ ] **S4** Install the [guest packages](docs/03-k3s.md#prepare-each-guest). Configure [server settings](k3s/server.yaml) privately for the reserved address and interface. Install K3s with SQLite, record the exact release and verify a single Ready node named `dragon-warrior-1`.
- [ ] **S5** Apply the namespace, permissions, quotas, policies, echo service and paused schedule. Configure separate admin and submit access, token renewal and the M5 aliases `lab-admin` and `lab-api`.
- [ ] **S6** Run [check-i9.py](check-i9.py) **inside Debian without the offline flag**. Require a healthy API, one schedulable amd64 server, no pressure, DNS, metrics, a 256 KiB service check and six shards totaling 17,984. Confirm submit access allows Jobs and denies reading Secrets and direct Pod creation.
- [ ] **S7** From the M5, verify status, submission, logs, collection and the loopback service tunnel. Close the controller connection during a Job and retrieve the result after reconnecting. Test Windows with a separate submit key.
- [ ] **S8** Observe one actual 02:15 Asia/Kolkata CronJob run while the controllers are disconnected. Check completion and logs, then suspend it again. The manual copy in S6 tests only the template.
- [ ] **S9** Repeat the live check after a Debian reboot and a controlled Mac restart. Record any FileVault unlock, login or VM startup required. Check the same address, retained Job records and submission after the first credential renewal.
- [ ] **S10** Make an encrypted off-host backup of the database, matching token, settings, manifests and release identifier. Rehearse recovery in isolation and verify a test Job. Back up application data separately.

## Worker rollout

Use a distinct Debian guest per participating Mac. Start each at 2 vCPUs and 6 GiB RAM. Use the same K3s release as the server, the dedicated agent token and the [agent configuration](k3s/agent.yaml). Keep native SSH available.

- [ ] **W1** After S1–S10, trial UTM 4.7.5 build 118 on Big Sur for Dragon 3. Verify `vm-dragon-warrior-3` has a unique lease, SSH, bidirectional guest connectivity and a working path to the API.
- [ ] **W2** Join `dragon-warrior-3` as the first agent. Verify Ready, metrics, the worker label and a successful `--pool worker` Job. Run [the cross-node check](docs/02-network.md#cross-node-test) and require different node names plus 256 KiB delivered.
- [ ] **W3** Repeat W1–W2 for `dragon-warrior-4` with its own identifiers. Confirm each i7 receives a test shard and reconnects after restart.
- [ ] **W4** Compare the Sequoia i9 as a native-only worker versus a guest using the same CPU input. If the guest helps, repeat the join and network checks for `dragon-warrior-2`. Record the choice either way.
- [ ] **W5** Test guest-to-guest latency, loss, MTU, forward and reverse throughput and service access under load. Verify allowed traffic works and disallowed traffic fails. Keep cluster ports off the public Internet.

## Workloads and operations

- [ ] **O1** Compare [indexed Python Jobs](docs/04-workloads.md#what-the-scheduler-decides) at several concurrency levels. Inspect placement, actual usage, pending pods and throttling. Set requests, limits and quotas from guest measurements. Avoid simultaneous heavy host and guest jobs on the same Mac.
- [ ] **O2** Test worker loss with disposable inputs. Verify bounded retries, unique outputs by shard index, collection before cleanup and recovery after a worker returns. Document single-server downtime separately.
- [ ] **O3** Replace the test schedule with one useful recurring task after the timing trial. Verify missed-run handling, overlap rules and a visible failure log. Keep only intended schedules enabled.
- [ ] **O4** Deploy one useful private service with health checks. Test restart, restricted access, controller disconnect and any persistent data restore.
- [ ] **O5** Compare native video with Debian FFmpeg on identical inputs. For container tests, build Linux amd64 images on the M5 and verify the same image is available on every eligible node. Check output and total time.
- [ ] **O6** Decide whether per-file copies, staged local inputs or shared storage win on measured workloads. Test permissions, atomic publication, interrupted transfers, cleanup and restore before using irreplaceable files.
- [ ] **O7** Document a routine health check for node readiness, disk space, failed Jobs, backups and credential renewal. Test drain, upgrade, rollback and rejoin one worker at a time. Recheck software versions and maintain the JSONL sources as the lab changes.

## Alternatives if a path stalls

| Trigger | Independent path | Test before switching |
|---|---|---|
| Dragon 1 is unavailable | Continue native jobs on 2–4. Optionally run [Docker smoke tests](tests/docker_smoke.py) in Ubuntu 22.04.5 under WSL | Execute both CPU and video containers if Docker and the image are available. Only the plans were verified here |
| Wi-Fi bridging fails | Try an Ethernet bridge or use Shared Network with SSH ProxyJump for the one-VM trial | Verify distinct, routable peer addresses and cross-node traffic before joining workers |
| UTM fails or cold startup is unreliable | Keep the host native. Compare [other hypervisors](README.md#fallbacks-worth-keeping) on a fresh guest | Verify acceleration, network and reboot behavior on the exact macOS build |
| A VM costs too much performance | Keep native video and move small CPU jobs to K3s. External Linux on a spare SSD is an optional later experiment | Compare end-to-end results and recovery. Leave the internal macOS installation intact |
