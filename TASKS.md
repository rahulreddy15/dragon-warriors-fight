# Tasks & Status

Updated 30 December 2026 · [README](README.md) · [K3s install guide](docs/03-k3s.md)

## Where we are

- **4-node wired Gigabit K3s cluster (`v1.37.4+k3s1`, 40 vCPUs · 44 GiB RAM · 1,150 GiB thin SSD)** is live over pure Layer-2 USB Gigabit Ethernet on a managed TP-Link JetStream TL-SG2210P switch (Wi-Fi off on all four Macs, router DHCP reservations locked):
  - `dragon-warrior-1` (control-plane, 14 vCPU, 10 GiB RAM, 500 GiB SSD) — `Ready`
  - `dragon-warrior-2` (`maclab.pool=worker`, 14 vCPU, 10 GiB RAM, 200 GiB SSD) — `Ready`
  - `dragon-warrior-3` (`maclab.pool=worker`, 6 vCPU, 12 GiB RAM, 300 GiB SSD) — `Ready`
  - `dragon-warrior-4` (`maclab.pool=worker`, 6 vCPU, 12 GiB RAM, 150 GiB SSD) — `Ready`
- All four Macs are tuned as dedicated cluster hosts (AC `sleep 0`, `disksleep 0`, `powernap 0`, `standby 0`, `autopoweroff 0`, `womp 1`, UTM App Nap disabled), with verified Python 3.14.11 and passwordless SSH from the M5 Pro.
- Verified end-to-end: line-rate `945 Mbps` VM-to-VM Gigabit `iperf3` between `dragon-warrior-1` and `dragon-warrior-2`, live [`scripts/check-server.py`](scripts/check-server.py), restricted `lab-api` submission + systemd token renewal, `kubectl top nodes` metrics across all 4 nodes, cross-node VXLAN (`examples/network.py` across all 3 workers), live 4-node [`examples/arena/`](examples/arena/) web app (`NodePort 30080`), shareable Wi-Fi guest kubeconfig (`./scripts/make-guest-kubeconfig.sh`), and a 24-shard / 16-parallel Indexed Job across all 4 Macs (`17,984` primes).
- **`ronin-1`** (side GPU agent: i7-9700K, 32 GiB RAM, RTX 2060 Super 8 GB) is **live as a K3s GPU agent** (`v1.37.4+k3s1`, labels `maclab.pool=gpu` / `maclab.power=grid` / `maclab.gpu=rtx-2060-super`, taint `maclab.power=grid:NoSchedule`): Debian 13 Xfce desktop on X11/LightDM, **NVIDIA open driver `620.70.10`** (official Debian 13 CUDA repo) + **Container Toolkit `1.20.3`**, screen lock/blank/sleep disabled (`light-locker` off, Xorg `-s 0 -dpms`, LightDM autologin, sleep targets masked). Node is `Ready`, advertises **`nvidia.com/gpu: 1`**, and passed `examples/gpu/nvidia-smi-job.yaml` (`NVIDIA-SMI 620.70.10`, RTX 2060 Super, 8192 MiB).
- **Ollama on `ronin-1`:** `examples/gpu/ollama.yaml` is live (`NodePort 30434`, `qwen3.5:9b`), tuned for **max settings**: **32768 context** (largest that stays 100% GPU on 8 GB), `OLLAMA_KV_CACHE_TYPE=q8_0`, flash attention, `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_KEEP_ALIVE=-1`, `think: "max"`. Verified loaded at 32768 context / 100% GPU (~6.2 GB VRAM). `ronin-1`'s router DHCP reservation was added by the operator.
- **Open WebUI on `ronin-1`:** `examples/gpu/open-webui/` (upstream `v0.14.3-slim`, `NodePort 30435`, 5 GiB local-path PVC) is the plug-and-play LAN chat UI/API front end for `qwen3.5:9b`, with `DEFAULT_MODELS=qwen3.5:9b`, `DEFAULT_MODEL_PARAMS` (`num_ctx=32768`, `think=max`, `keep_alive=-1`), no auth on trusted LAN, and background LLM tasks disabled for single-runner performance.
- **Prompt eval on `ronin-1`:** `examples/gpu/qwen-eval/` runs open-source **promptfoo 0.128.0** as a Kubernetes Job (Node 24 image) against `qwen3.5:9b` with `think: max`, `num_ctx: 32768`: **7/8 assertions passed** (87.5%, 7,260 tokens, 2m10s, Job `Complete`); the one failure is the promptfoo pirate `ahoy` test.
- **Remaining:** reboot/recovery rehearsal + encrypted off-host SQLite backup, worker loss/drain runbook.

## Completed

- [x] **M0 · Inventories** — Collected sanitized hardware inventories for all four Macs ([`inventory/`](inventory/)).
- [x] **M1 · Native worker checks** — Verified SSH, per-user Python 3.14.11, and prime-counting shards (17,984) on Dragons 1, 2, 3 and 4 (plus 720p `avconvert` on 2–4).
- [x] **M2 · Repo cleanup & M5 Pro readiness** — Reorganized repo for macOS/Linux, passed `./scripts/test.sh`, verified passwordless SSH + `./lab probe` + `./lab ssh` from the M5 Pro.

## Phase 1: Single K3s server (`dragon-warrior-1`)

- [x] **S1** Collect and review `dragon-warrior-1` inventory (`MacBookPro16,1`, i9-9880H, 16 GiB RAM, 736 GiB free, macOS 26.7.5, HV supported).
- [x] **S2** Verify stable [UTM 5.0.9](https://github.com/utmapp/UTM/releases/tag/v5.0.9-2) on `dragon-warrior-1` and boot Debian 13 amd64 (`vm-dragon-warrior-1`, 4 vCPUs, 8 GiB RAM, 64 GiB virtual SSD, bridged `en0`, headless `cloud-init`).
- [x] **S3** Verify bridged Wi-Fi lease, SSH from M5 Pro (`lab-admin`), DNS, NTP clock, `cgroup2fs`, zero swap, and zero overlap with `10.42.0.0/16` or `10.43.0.0/16`.
- [x] **S4** Install K3s server (`v1.37.4+k3s1`, SQLite) with private config from [`k3s/config/server.yaml`](k3s/config/server.yaml) and dedicated agent secret; confirm `dragon-warrior-1` is `Ready`.
- [x] **S5** Apply [`k3s/manifests/`](k3s/manifests/), create `labsubmit`, enable [`k3s/auth/`](k3s/auth/) renewal timer, and verify `lab-api` from the M5 Pro.
- [x] **S6** Pass live [`scripts/check-server.py`](scripts/check-server.py) inside Debian (API, node, CoreDNS, metrics, RBAC denials, 256 KiB echo, 6 shards = 17,984 primes).
- [x] **S7** Verify `./lab status`, `./lab submit`, `./lab logs`, and `./lab collect` from the M5 Pro.
- [ ] **S8** Test guest reboot + controlled Mac restart, verify token renewal, and take an encrypted off-host backup of `/var/lib/rancher/k3s/server/db/` + matching `token`.

## Phase 2: Worker rollout

- [x] **W1** Install [UTM 4.7.5 build 118](https://github.com/utmapp/UTM/releases/tag/v4.7.5) on Big Sur (`dragon-warrior-3`), boot Debian 13 `vm-dragon-warrior-3` (4 vCPUs, 8 GiB RAM, 64 GiB SSD), verify bridged Wi-Fi, 1500-byte MTU, and TCP 6443 to Dragon 1.
- [x] **W2** Join `dragon-warrior-3` (`v1.37.4+k3s1`) using [`k3s/config/agent.yaml`](k3s/config/agent.yaml). Verify `Ready`, metrics, `--pool worker` placement, and [cross-node VXLAN test](docs/02-network.md#cross-node-test) (`examples/network.py`).
- [x] **W3** Repeat W1–W2 for `dragon-warrior-4` (`vm-dragon-warrior-4`, 2 vCPUs, 6 GiB RAM, 64 GiB SSD). Confirm 12-shard `--pool worker` Job distributes across both i7 agents and returns 17,984 primes.
- [x] **W4** Brought `dragon-warrior-2` online on wired USB-C Gigabit Ethernet (`vm-dragon-warrior-2`, 14 vCPUs, 10 GiB RAM, 200 GiB SSD) and joined it into K3s `v1.37.4+k3s1` (`maclab.pool=worker`).
- [x] **W5** Migrated all four Dragon Warriors onto the managed TP-Link JetStream TL-SG2210P Gigabit switch (Wi-Fi off, pure L2 USB Ethernet bridges), locked router DHCP reservations (`private/dhcp-reservations.txt`), and verified `945 Mbps` line-rate VM-to-VM `iperf3` plus cross-node VXLAN across all 4 nodes.

## Phase 3: Real workloads & operations

- [x] **O1** Scaled all 4 VMs to dedicated-host allocations (40 vCPUs · 44 GiB RAM · 1,150 GiB thin SSD across DW1–DW4), disabled UTM App Nap & AC powernap/standby, and raised `maclab` ResourceQuota to 20 CPU / 24 GiB requests (60 pods).
- [ ] **O2** Test worker loss / recovery and document routine health checks, cordon/drain, and upgrades.
- [x] **O3** Deployed live 4-node private web service ([`examples/arena/`](examples/arena/), `NodePort 30080`) with health probes and 1 pod per Mac. *(Recurring CronJob still optional.)*
- [ ] **O4** Compare native `avconvert` vs Debian/container `ffmpeg` (`examples/encode.py`) on real clips before committing to a media workflow.

## Phase 4: Side GPU agent (`ronin-1` — i7-9700K, 32 GiB RAM, RTX 2060 Super)

See [`docs/06-gpu-side-agent.md`](docs/06-gpu-side-agent.md). Tainted `maclab.power=grid:NoSchedule` so grid power cuts never affect core workloads on the Dragon Warriors.

- [x] **G1** Install Debian 13 amd64 on `ronin-1` (217 GiB SSD, Secure Boot disabled, user `ronin-1-operator`, wired `eno1` Gigabit Ethernet, SSH server + Xfce desktop on X11/LightDM).
- [x] **G2** Run `scripts/ronin-bootstrap.sh` on `ronin-1`, enroll SSH from M5 Pro (`./scripts/enroll-ronin.sh <IP> ronin-1 ronin-1-operator`) with verified ED25519 fingerprint, and verify `./lab probe ronin-1`.
- [x] **G3** Install NVIDIA open driver + Container Toolkit from NVIDIA's official Debian 13 CUDA repo (`ssh ronin-1 'sudo bash -s' < scripts/ronin-gpu-setup.sh` — `nvidia-open` 620.70.10 + Container Toolkit 1.20.3), reboot, verify `nvidia-smi` shows RTX 2060 Super (8192 MiB), and disable screen lock/blank/sleep (`light-locker` off, Xfce power-manager/DPMS off, LightDM autologin, Xorg `-s 0 -dpms`, sleep targets masked).
- [x] **G4** Join `ronin-1` into K3s (`./scripts/join-ronin.sh ronin-1`), verify `nvidia.com/gpu: 1` allocatable and labels/taint (`maclab.pool=gpu`, `maclab.power=grid`, `maclab.power=grid:NoSchedule`), and pass `examples/gpu/nvidia-smi-job.yaml` on the RTX 2060 Super.
- [x] **G5** Add `ronin-1`'s wired MAC address to `private/dhcp-reservations.txt` for the batched router DHCP reservation pass (W5).
- [x] **G6** Deploy `examples/gpu/ollama.yaml` on `ronin-1`, pull `llama3.2:3b` (~2.0 GB), and verify GPU inference via NodePort `30434` (`100% GPU`, 2.5 GiB VRAM, ~130 tok/s). *(Superseded by G7: `qwen3.5:9b` is now pinned with max settings.)*
- [x] **G7** Tune `examples/gpu/ollama.yaml` for `qwen3.5:9b` Q4_K_M at max settings (32768 context = largest 100% GPU context, `q8_0` KV cache, flash attention, single runner/loaded model, keep alive), pull `qwen3.5:9b`, and verify `100% GPU` at 32768 context (~6.2 GB VRAM, ~55 tok/s).
- [x] **G8** Deploy plug-and-play open-source **Open WebUI** (`examples/gpu/open-webui/`, `NodePort 30435`, 5 GiB PVC) on `ronin-1` wired to in-cluster Ollama with `qwen3.5:9b` default, 32K context, `think: max`; verified LAN `/health`, single-user auto-signin, model list, and a chat completion through Open WebUI with Ollama at 32768 context / 100% GPU. Deploy open-source **promptfoo** evaluation Job (`examples/gpu/qwen-eval/`, 8 tests) with `think: max` and 32K context (7/8 passed, 7,260 tokens, 2m10s).
