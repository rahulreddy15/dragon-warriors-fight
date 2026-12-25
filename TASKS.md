# Tasks & Status

Updated 25 December 2026 · [README](README.md) · [K3s install guide](docs/03-k3s.md)

## Where we are

- All four Mac inventories are collected and checked into [`inventory/`](inventory/).
- All four Macs report `kern.hv_support: 1` (Intel hardware virtualization supported) and `sleep 1` on AC power (needs disabling before running VMs).
- Native SSH, Python 3.14.11, CPU and 720p `avconvert` video were verified on Dragons 2, 3 and 4.
- Passwordless SSH and live `./lab ssh` sharding are verified from the **M5 Pro** on `dragon-warrior-3` and `dragon-warrior-4`.
- **Not built yet:** no Debian 13 VM or K3s node is live yet.

### Verified baseline (native runs)

| Node | CPU | macOS | 1-proc tasks/s | 4-proc tasks/s | 720p encode fps | Notes |
|---|---|---|---:|---:|---:|---|
| `dragon-warrior-1` | i9-9880H | 26.7.4 | — | — | — | Planned K3s server, 734 GiB free |
| `dragon-warrior-2` | i9-9880H | 15.8.4 | 9.28 | 35.77 | 77.7 | 410 GiB free, battery `Check Battery` |
| `dragon-warrior-3` | i7-4850HQ | 11.7.11 | 6.83 | 25.38 | 77.9 | 437 GiB free, battery `Check Battery` |
| `dragon-warrior-4` | i7-4870HQ | 11.7.11 | 7.26 | 27.49 | 115.9 | 207 GiB free, battery `Check Battery` |

## Completed

- [x] **M0 · Inventories** — Collected sanitized hardware inventories for all four Macs (`dragon-warrior-1` through `dragon-warrior-4`).
- [x] **M1 · Native worker checks** — Verified SSH, per-user Python 3.14.11, prime-counting CPU shards (17,984) and 720p `avconvert` video on Dragons 2, 3 and 4.
- [x] **M2 · Repo cleanup & M5 Pro readiness** — Reorganized repo for macOS/Linux, passed `./scripts/test.sh`, verified passwordless SSH + `./lab probe` + `./lab ssh` from M5 Pro to Dragons 3 and 4.

## Next: Controller & host prep

- [ ] **P1** Bring `dragon-warrior-1` (and optionally `dragon-warrior-2`) online on local Wi-Fi, configure passwordless SSH from the M5 Pro using [`config/ssh-config.example`](config/ssh-config.example), and confirm `./lab probe dragon-warrior-1 dragon-warrior-2 dragon-warrior-3 dragon-warrior-4`.
- [ ] **P2** Disable automatic AC sleep (`sudo pmset -c sleep 0`, or System Settings → Battery → Options) on participating Macs while plugged in with lids open and clear vents.
- [ ] **P3** Reserve DHCP IPv4 leases on the router for the physical Macs (and later for each Debian VM's virtual MAC address).

## Phase 1: Single K3s server (`dragon-warrior-1`)

Complete this phase before joining any worker agents.

- [x] **S1** Collect and review `dragon-warrior-1` inventory (`MacBookPro16,1`, i9-9880H, 16 GiB RAM, 734 GiB free, macOS 26.7.4 build `25G429`, HV supported).
- [ ] **S2** Install stable [UTM 5.0.9+](https://github.com/utmapp/UTM/releases/tag/v5.0.9-2) on `dragon-warrior-1` and boot Debian 13 amd64 netinst (2 vCPUs, 6 GiB RAM, 64 GiB virtual SSD, 1 virtio bridged NIC, hostname `vm-dragon-warrior-1`, no desktop).
- [ ] **S3** Verify bridged Wi-Fi lease, reserve the VM's DHCP IP, and confirm `ssh lab-admin hostname` returns `vm-dragon-warrior-1` across a guest reboot. Check DNS, time, cgroups v2, no swap, and no overlap with `10.42.0.0/16` or `10.43.0.0/16`.
- [ ] **S4** Prepare Debian packages ([`docs/03-k3s.md`](docs/03-k3s.md#prepare-each-guest)), customize [`k3s/config/server.yaml`](k3s/config/server.yaml) into `private/dragon-warrior-1.yaml`, install K3s server (SQLite) with a dedicated agent secret, record the exact `+k3sN` release, and confirm `dragon-warrior-1` is `Ready`.
- [ ] **S5** Apply [`k3s/manifests/`](k3s/manifests/), create `labsubmit`, install [`k3s/auth/`](k3s/auth/) token renewal timer, and verify `lab-api` SSH alias from the M5 Pro.
- [ ] **S6** Run [`scripts/check-server.py`](scripts/check-server.py) inside Debian (live, without `--offline`). Require all checks passing (API, node, DNS, metrics, RBAC denials, 256 KiB echo, 6 shards = 17,984 primes).
- [ ] **S7** From the M5 Pro, verify `./lab status`, `./lab submit`, `./lab logs`, `./lab collect`, and `./lab view`. Confirm Jobs survive disconnecting the controller.
- [ ] **S8** Reboot Debian and perform a controlled Mac restart; verify IP stability, Job persistence, and token renewal. Take an encrypted off-host backup of `/var/lib/rancher/k3s/server/db/` + matching `token`.

## Phase 2: Worker rollout (`dragon-warrior-3`, `dragon-warrior-4`, optional `dragon-warrior-2`)

Use the exact same K3s release as the server and the dedicated agent token.

- [ ] **W1** Install [UTM 4.7.5 build 118](https://github.com/utmapp/UTM/releases/tag/v4.7.5) on Big Sur (`dragon-warrior-3`), create Debian 13 guest `vm-dragon-warrior-3` (2 vCPUs, 6 GiB RAM, 64 GiB SSD), verify bridged IP and TCP 6443 reachability to Dragon 1.
- [ ] **W2** Join `dragon-warrior-3` using [`k3s/config/agent.yaml`](k3s/config/agent.yaml). Verify `Ready`, metrics, `--pool worker` Job placement, and the [cross-node network test](docs/02-network.md#cross-node-test) (`examples/network.py`).
- [ ] **W3** Repeat W1–W2 for `dragon-warrior-4` (`vm-dragon-warrior-4`). Confirm shards distribute across both i7 agents and reconnect after restart.
- [ ] **W4** Decide whether `dragon-warrior-2` stays native-only or joins as a third K3s agent (`vm-dragon-warrior-2`).
- [ ] **W5** Measure guest-to-guest throughput (`iperf3`), latency, and MTU (`docs/02-network.md`). Wire Dragon 1 via Ethernet only if Wi-Fi bridging or throughput becomes a bottleneck.

## Phase 3: Real workloads & operations

- [ ] **O1** Tune pod CPU/memory requests and `maclab` ResourceQuota from observed `kubectl top` usage.
- [ ] **O2** Test worker loss / recovery and document routine health checks, cordon/drain, and upgrades.
- [ ] **O3** Deploy one useful recurring CronJob and one useful private service.
- [ ] **O4** Compare native `avconvert` vs Debian/container `ffmpeg` (`examples/encode.py`) on real clips before committing to a media workflow.
