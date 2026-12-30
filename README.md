# Dragon Warriors Fight

Running a K3s Kubernetes cluster (plus native macOS SSH/video batch jobs) across four older Intel MacBook Pros while keeping macOS installed on all four hosts.

**Current status** · See [TASKS.md](TASKS.md) for the live checklist.

- **4-node wired Gigabit K3s cluster (`v1.37.4+k3s1`, 40 vCPUs · 44 GiB RAM · 1,150 GiB thin SSD) is live** across `dragon-warrior-1` (control-plane) and `dragon-warrior-2` / `dragon-warrior-3` / `dragon-warrior-4` (`worker` pool) on Debian 13 amd64 UTM guests bridged directly to USB Gigabit Ethernet over a managed TP-Link TL-SG2210P switch (`945 Mbps` line-rate VM-to-VM between the two i9 Macs, router DHCP reservations locked).
- Single-server acceptance ([`scripts/check-server.py`](scripts/check-server.py)), restricted `lab-api` submission + token renewal, cross-node VXLAN (`examples/network.py` across all 3 workers), node metrics (`kubectl top nodes` on all 4 nodes), live 4-node [`examples/arena/`](examples/arena/) web app (`NodePort 30080`), and 24-shard / 16-parallel Indexed Jobs (`17,984` primes distributed across all 4 Macs) all passed.
- **Side GPU agent `ronin-1` is live in K3s** (`v1.37.4+k3s1`, taint `maclab.power=grid:NoSchedule`): Debian 13 + NVIDIA open driver `620.70.10` + Container Toolkit `1.20.3`, Xfce/X11 screen lock/blank/sleep disabled, `nvidia.com/gpu: 1` allocatable, and the `nvidia-smi` smoke Job passed. **Ollama** (`examples/gpu/ollama.yaml`, NodePort `30434`) serves `qwen3.5:9b` with max settings: 32K context, `q8_0` KV cache + flash attention, `think: "max"`, single runner, **100% GPU**. **Open WebUI** (`examples/gpu/open-webui/`, NodePort `30435`, open-source plug-and-play UI) and a **promptfoo** evaluation Job (`examples/gpu/qwen-eval/`, **7/8 passed**) run on `ronin-1`.
- **Next milestones:** verify reboot recovery & encrypted off-host SQLite backup, plus worker loss/drain runbook.

## Fleet

| Node | Model | CPU | macOS | RAM | Free SSD | Debian 13 VM role & status |
|---|---|---|---|---:|---:|---|
| [`dragon-warrior-1`](inventory/dragon-warrior-1.json) | MacBookPro16,1 | i9-9880H (8c/16t) | 26.7.5 | 16 GiB | 726 GiB | **K3s server** (SQLite) — **Live, wired 1G** (14 vCPU, 10 GiB, 500 GiB) |
| [`dragon-warrior-2`](inventory/dragon-warrior-2.json) | MacBookPro15,1 | i9-9880H (8c/16t) | 15.8.4 | 16 GiB | 401 GiB | **K3s agent** (`worker`) — **Live, wired 1G** (14 vCPU, 10 GiB, 200 GiB) |
| [`dragon-warrior-3`](inventory/dragon-warrior-3.json) | MacBookPro11,3 | i7-4850HQ (4c/8t) | 11.7.11 | 16 GiB | 424 GiB | **K3s agent** (`worker`) — **Live, wired 1G** (6 vCPU, 12 GiB, 300 GiB) |
| [`dragon-warrior-4`](inventory/dragon-warrior-4.json) | MacBookPro11,3 | i7-4870HQ (4c/8t) | 11.7.11 | 16 GiB | 198 GiB | **K3s agent** (`worker`) — **Live, wired 1G** (6 vCPU, 12 GiB, 150 GiB) |
| `ronin-1` *(side GPU agent)* | Desktop PC (bare-metal) | i7-9700K (8c/8t) + RTX 2060 Super 8 GB | — | 32 GiB | — | **K3s GPU agent** (`pool=gpu`, `power=grid:NoSchedule`) — **Live**, Debian 13 + NVIDIA `620.70.10` + Toolkit `1.20.3`, `nvidia.com/gpu: 1`, Ollama (`qwen3.5:9b`, 32K, max effort) on `NodePort 30434`, Open WebUI on `NodePort 30435` ([Setup guide](docs/06-gpu-side-agent.md)) |

The **M5 Pro** (macOS/Linux controller) stays outside the cluster.

**Naming convention:** `dragon-warrior-<N>` is both the battery/UPS-backed physical Mac alias and the Kubernetes `node-name` (its Debian VM uses `vm-dragon-warrior-<N>`). Grid-powered bare-metal side agents without UPS use **`ronin-<N>`** (tainted `maclab.power=grid:NoSchedule`). See [`config/ssh-config.example`](config/ssh-config.example).

**Starting VM sizing:** 2 vCPUs, 6 GiB RAM, 64 GiB virtual SSD, 1 virtio NIC (bridged), no guest desktop. Use [UTM 5.0.9+](https://github.com/utmapp/UTM/releases/tag/v5.0.9-2) on Dragons 1 & 2, and [UTM 4.7.5 build 118](https://github.com/utmapp/UTM/releases/tag/v4.7.5) on Big Sur (Dragons 3 & 4).

## Repository layout

```text
├── lab                          # Executable CLI (macOS / Linux)
├── dragonlab/                   # Zero-dependency Python package (cli.py, jobs.py)
├── config/ssh-config.example    # ~/.ssh/config template for physical hosts & VMs
├── k3s/
│   ├── config/                  # K3s daemon config templates (server.yaml, agent.yaml, gpu-agent.yaml)
│   ├── manifests/               # Kustomize manifests (namespaces, RBAC, quota, policies, echo, cron)
│   ├── auth/                    # Submit token renewal (renew.py + systemd) & guest RBAC
│   └── gpu/                     # NVIDIA RuntimeClass & device plugin DaemonSet (gpu pool only)
├── scripts/
│   ├── check-server.py          # Single-server K3s acceptance check (runs in Debian VM or --offline)
│   ├── make-guest-kubeconfig.sh # Generates a shareable, namespace-limited Wi-Fi guest kubeconfig
│   ├── make-debian-usb.sh       # Safely flashes Debian 13 netinst ISO to USB from macOS
│   ├── ronin-bootstrap.sh       # First-boot Debian setup on bare-metal side agents
│   ├── enroll-ronin.sh          # Enrolls M5 Pro SSH key & config for a ronin side agent
│   ├── ronin-gpu-setup.sh       # Installs NVIDIA open drivers & Container Toolkit on Debian 13
│   ├── join-ronin.sh            # Joins a ronin GPU agent into K3s & enables NVIDIA device plugin
│   └── test.sh                  # Runs all offline checks
├── examples/                    # Sample workloads (shards.py, network.py, encode.py, arena/, cnpg/, gpu/)
├── inventory/                   # Sanitized hardware inventories for all 4 Macs
├── docs/                        # Step-by-step guides (00 through 06)
└── tests/                       # Unit & manifest consistency tests
```

## Quickstart (macOS / Linux controller)

Requires Python 3.10+, OpenSSH and SCP. No third-party Python packages are required (PyYAML enables extra manifest assertions in tests).

```sh
# Offline checks (zero network / cluster access)
./scripts/test.sh
./lab local examples/shards.py --parts 6 --parallel 2
./lab render examples/shards.py --parts 6 --parallel 2

# Native SSH lane (physical Macs)
./lab probe dragon-warrior-3 dragon-warrior-4
./lab ssh examples/shards.py --parts 6 --hosts dragon-warrior-3 dragon-warrior-4
./lab video ~/Movies/sample.mov --hosts dragon-warrior-3

# K3s cluster lane (after Dragon 1 server is up)
./lab status
./lab submit examples/shards.py --parts 12 --parallel 3 --cpu 500 --memory 512 --pool worker
./lab logs <job-name>
./lab collect <job-name>
./lab view

# Multi-node live web demo (1 pod per Dragon Warrior, NodePort 30080)
kubectl apply -k examples/arena

# Shareable Wi-Fi guest kubeconfig (limited to namespace `maclab`, no Secrets)
./scripts/make-guest-kubeconfig.sh 168h private/dragon-warriors-guest.kubeconfig
```

`examples/shards.py` counts primes below 200,000 across disjoint shards; summing `primes` across all shards yields **17,984**.

## Single-server acceptance check

Once Debian 13 and K3s are installed on `dragon-warrior-1` (following [`docs/03-k3s.md`](docs/03-k3s.md)), run the acceptance check inside the server VM before joining workers:

```sh
scp scripts/check-server.py dragonlab/jobs.py examples/shards.py lab-admin:maclab/
ssh -t lab-admin 'cd ~/maclab && python3 check-server.py'
```

It verifies API health, a single Ready schedulable `linux/amd64` control plane, CoreDNS, metrics, `labsubmit` RBAC boundaries (Jobs allowed; Secrets and direct Pods denied), a 256 KiB echo transfer via the paused CronJob template, and six indexed shards totaling 17,984 primes.

## Guides

1. [First contact over Wi-Fi SSH](docs/00-first-contact.md)
2. [Mac setup, native SSH & UTM VMs](docs/01-macs.md)
3. [Network design, DHCP & cross-node tests](docs/02-network.md)
4. [K3s installation, limited submit auth & recovery](docs/03-k3s.md)
5. [Workloads, scheduling, video & storage](docs/04-workloads.md)
6. [Compatibility & primary sources](docs/05-references.md)
7. [Side GPU agent (`ronin-1`: Debian 13 + RTX 2060 Super)](docs/06-gpu-side-agent.md)

## Hygiene

This repository is public. Never commit `private/`, `runs/`, real LAN IPs, SSH keys, passwords, kubeconfigs, tokens, VM images or media files. Keep edited node configs in `private/` and local SSH aliases in `~/.ssh/config`.
