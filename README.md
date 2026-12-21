# Mac cluster

**Start here with no downloads.** [Make both i7 Macs visible over Wi-Fi](docs/00-first-contact.md). Check SSH connectivity before installing any virtualization software. The first i9 is reserved for the K3s control server. If it has not arrived yet, the two i7s can already take direct SSH jobs. The M5 Pro is the primary console. The Windows computer is a secondary console and optional test system.

## Install by machine

| Device | First step on the host | Later on the host | Inside the Debian 13 amd64 VM |
|---|---|---|---|
| M5 Pro | Built-in Terminal, SSH and Bonjour | Python 3.13 or 3.14 universal2 for `./lab`. Optional Buildx for custom images | No VM or K3s needed |
| `dragon-warrior-1` (i9) | Check OS, SSD, cooling and uptime | UTM. Native SSH optional | **K3s server**, SQLite, admin and submit logins |
| `dragon-warrior-2` (optional i9) | Verify hardware and network | UTM or native jobs | K3s agent if available |
| `dragon-warrior-3` (i7) | Remote Login at `dragon-warrior-3.local` | Python 3.14 for native jobs if needed, UTM for the VM | First K3s agent |
| `dragon-warrior-4` (i7) | Remote Login at `dragon-warrior-4.local` | Same as `dragon-warrior-3` | Second K3s agent |
| Windows | Built-in OpenSSH | Python 3.10+ for `lab.cmd`, optional Docker with WSL Ubuntu | No cluster role |

For Big Sur 11.3 or later in the 11.x series use [UTM 4.7.5 build 118](https://github.com/utmapp/UTM/releases/tag/v4.7.5). Use a compatible stable UTM on newer hosts. Inside Debian use OpenSSH server, CA certificates, curl, OpenSSL, Python 3, iptables and the [guest setup commands](docs/03-k3s.md). K3s supplies containerd, Flannel, DNS and kubectl. FFmpeg is optional on media workers. No Docker Desktop on the old hosts is required. During the pilot give the i9 server guest 2 vCPUs, 6 GiB RAM and a 64 GiB virtual SSD. Give each worker 2 vCPUs and 6 GiB first. Adjust after measuring.

## Start on the M5 Pro

Copy the folder or extract the supplied archive to `~/dragon-warriors-fight`. The controller needs SSH, SCP and Python 3.10 or later. A current [Python.org macOS universal2 installer](https://www.python.org/downloads/macos/) works on Apple Silicon. Use a supported 3.13 or newer patch release on a fresh controller. No Python packages, Docker, cluster credentials or admin access are needed for these three local checks.

```sh
cd ~/dragon-warriors-fight
chmod +x lab
python3 --version
./lab local examples/shards.py --parts 6 --parallel 2
./lab render examples/shards.py --parts 6 --parallel 2
python3 -m unittest discover -s tests -v
```

The first run produces six JSON log files and a run summary under `runs/`. Add the six `primes` values once per index for a total of **17,984**. Rendering prints a Kubernetes Job without accessing the network. The optional YAML consistency test skips if PyYAML is absent. Use `python3 lab.py` wherever `./lab` appears if the executable bit was lost during transfer.

## Node names

Use `dragon-warrior-<number>` for every K3s node, with a unique positive integer. Keep the same number for the physical Mac and its K3s node. Reserve 2 for the second i9 even if it joins later. The next new machine is `dragon-warrior-5`. The M5 Pro and Windows are consoles outside this numbering scheme.

For example, `ssh dragon-warrior-3` connects to macOS. Use `ssh vm-dragon-warrior-3` to reach the Debian guest at its reserved address. The guest uses the `vm-` prefix for its Linux hostname to avoid a duplicate LAN name. Its K3s `node-name` is exactly `dragon-warrior-3`. See [SSH aliases](ssh-config.example) and the [address plan](docs/02-network.md).

## Pick a first experiment

| Track | First success | What can go wrong | Independent next move |
|---|---|---|---|
| A · Native SSH | A script runs on one Mac, then on two at once | Remote Login, keys, sleep, missing Python | Use the VM console to try B without enabling SSH on macOS |
| B · K3s on macOS | A single Debian VM runs the service and six shards | Hypervisor, bridge, DHCP, thermal throttling | Keep A for this machine. Test shared networking inside one VM |
| C · Native Linux | A spare external SSD boots Linux and sees Ethernet | Firmware, boot policy, drivers | Return to macOS. Join only proven Linux nodes |
| D · Mixed | K3s processes CPU jobs while macOS handles a video preview | CPU, storage and network contention | Limit each host to one heavy workload at first |

1. [Identify the Macs and enable direct work](docs/01-macs.md). Inspect the exact macOS build and hypervisor support before choosing software.
2. [Choose a network and diagnose failures](docs/02-network.md). Test the current Wi-Fi before considering Ethernet or a VPN.
3. [Build a one-VM cluster, then add workers](docs/03-k3s.md). Includes the separate login for routine submissions, credentials, failure recovery and backup.
4. [Schedule and measure real work](docs/04-workloads.md). Covers CPU jobs, timed runs, services, video, storage and the M5 Pro image workflow.
5. [Compatibility and source notes](docs/05-references.md). Primary links for downloads, supported systems and design decisions.

## Daily commands after setup

Run commands on the M5 Pro from this folder. Substitute only the SSH aliases you have actually set up.

```sh
./lab probe dragon-warrior-3 dragon-warrior-4
./lab ssh examples/shards.py --parts 6 --hosts dragon-warrior-3 dragon-warrior-4
./lab submit examples/shards.py --parts 12 --parallel 3 --cpu 500 --memory 512 --pool worker
./lab status
./lab logs py-0123456789ab
./lab collect py-0123456789ab
./lab view
```

The worker pool requires at least one joined agent. Omit `--pool worker` only for an intentional server-side test. Use the actual Job name printed during submission for `logs` and `collect`. The collector expects one JSON result with an index per shard and saves an ordered results file. `view` forwards the internal demo to [localhost](http://127.0.0.1:18080/) until Ctrl+C. SSH and video transfers keep the controller involved. Kubernetes runs Jobs, CronJobs and services independently. The K3s server host and needed storage must stay awake.

## Boundaries

- Administer only trusted machines on a private network. Remote jobs execute code. The starter isolates ordinary work but offers no guarantee against malicious tenants.
- Inputs, credentials, VM disk images, results and real addresses stay out of source control. Keep hostname changes in `~/.ssh/config` and edited node settings under `private/`. Launch the cluster only after replacing the example addresses and interface names.
- The M5 Pro can issue jobs without local `kubectl`. The SSH endpoint uses the client embedded in K3s. On Windows use `.\lab.cmd` with the same arguments, separate keys and aliases. The Windows wrapper accepts a `LAB_PYTHON` path, then checks the existing local Python 3.12.3 installation, the Python launcher and PATH. No PATH or global interpreter settings are changed.
- No part of this folder automatically installs software, opens router ports, repartitions a disk, creates a repository or uploads files. The steps under installation are explicit commands for the chosen machines.

## Optional isolated Docker test

This is independent of discovering the Macs and deploying K3s. In Ubuntu 22.04.5 under WSL, open the project at `/mnt/c/Users/rahul/OneDrive/Desktop/dragon-warriors-fight`. Run `python3 tests/docker_smoke.py --plan` to inspect the intended image. Run `python3 tests/docker_smoke.py` with an available Docker Linux engine to execute the same generated worker command. It pulls the official Python image if missing, runs two temporary, network-isolated containers and checks the combined result. To test video after building the image in the [workloads guide](docs/04-workloads.md), use `python3 tests/docker_smoke.py --video`. No cluster or administrative kubeconfig is used.
