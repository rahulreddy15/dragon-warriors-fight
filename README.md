# Mac cluster

**[Project tasks and verified results](TASKS.md)** · 21 December 2026

Dragons 2, 3 and 4 passed the native Python, CPU and video tests from Windows over Wi-Fi. To repeat them, run [Start-dragon-2.cmd](#run-the-tests-on-dragon-2) and [Start-i7.cmd](#run-the-i7-benchmark-without-a-terminal). Each accepts battery or AC power.

**Next for Kubernetes** is the [Mac inventory](#collect-the-mac-inventory) on the Sequoia i9, `dragon-warrior-1`. Complete the [single-server test](#test-the-i9-before-adding-workers) before joining workers. M5 Pro setup and Wi-Fi measurements can proceed independently.

## Install by machine

| Device | Current state or first step | Next on the host | Planned Debian 13 amd64 VM role |
|---|---|---|---|
| M5 Pro | Built-in Terminal, SSH and Bonjour | Python 3.13 or 3.14 universal2 for `./lab`. Optional Buildx for custom images | No VM or K3s needed |
| `dragon-warrior-1` (i9) | Inventory macOS 15 Sequoia, SSD, cooling and uptime | Current stable UTM. Native SSH optional | **K3s server**, SQLite, admin and submit logins |
| `dragon-warrior-2` (i9) | SSH, Python 3.14.11 and native video verified | Keep native jobs available. Compare a Sequoia UTM guest later | Optional K3s agent |
| `dragon-warrior-3` (i7) | SSH, Python 3.14.11 and native video verified | Trial the Big Sur UTM build after the server passes | First K3s agent |
| `dragon-warrior-4` (i7) | SSH, Python 3.14.11 and native video verified | Repeat the Dragon 3 setup with unique guest settings | Second K3s agent |
| Windows | Secondary controller. OpenSSH and Python benchmarks passed | Verify all three `lab.cmd` aliases. Optional Docker with WSL Ubuntu | No cluster role |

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
| B · K3s in a Linux VM | A single Debian VM runs the service and six shards | Hypervisor, bridge, DHCP, thermal throttling | Keep A for this machine. Test shared networking inside one VM |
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
- Inputs, credentials, VM disk images, workload results and real addresses stay out of source control. Keep hostname changes in `~/.ssh/config` and edited node settings under `private/`. Launch the cluster only after replacing the example addresses and interface names.
- The M5 Pro can issue jobs without local `kubectl`. The SSH endpoint uses the client embedded in K3s. On Windows use `.\lab.cmd` with the same arguments, separate keys and aliases. The Windows wrapper accepts a `LAB_PYTHON` path, then checks the existing local Python 3.12.3 installation, the Python launcher and PATH. No PATH or global interpreter settings are changed.
- The benchmark launchers can install per-user Python and transfer test files to the selected Macs. The Dragon 2 launcher offers SSH key setup. Cluster installation and publication to GitHub are separate, explicit steps.

## Optional isolated Docker test

This is independent of discovering the Macs and deploying K3s. In Ubuntu 22.04.5 under WSL, open the project at `/mnt/c/Users/<user>/OneDrive/Desktop/dragon-warriors-fight`. Run `python3 tests/docker_smoke.py --plan` to inspect the intended image. Run `python3 tests/docker_smoke.py` with an available Docker Linux engine to execute the same generated worker command. It pulls the official Python image if missing, runs two temporary, network-isolated containers and checks the combined result. To test video after building the image in the [workloads guide](docs/04-workloads.md), use `python3 tests/docker_smoke.py --video`. No cluster or administrative kubeconfig is used.

## Collect the Mac inventory

Start on the **physical i9** in Terminal. The standalone [collector](mac-inventory.sh) uses built-in macOS commands. No sudo, Git, Python, Node, Remote Login or VM is needed for this step. If you already have the checkout, skip the download and run the last two commands from its root.

~~~sh
mkdir -p ~/dragon-inventory
cd ~/dragon-inventory
curl -fL https://raw.githubusercontent.com/rahulreddy15/dragon-warriors-fight/de059ee85a21b650f0de3b6ab7b47d8efee3a111/mac-inventory.sh -o mac-inventory.sh
shasum -a 256 mac-inventory.sh
~~~

The SHA-256 of that version is `666603074a5dcd4561c62ddb1ab813659ff1d06ad271401a6f20f67931caf4db`. Check it before running the downloaded script.

~~~sh
sh mac-inventory.sh dragon-warrior-1
cat inventory/dragon-warrior-1.json
~~~

Use `dragon-warrior-3` on the first i7, `dragon-warrior-4` on the second i7 and `dragon-warrior-2` only on the optional second i9. The argument labels the report. It leaves the hostname and all system settings alone. It replaces the previous report for that node on success. With `--stdout` the script only prints JSON. Later, when an SSH alias already works, the M5 can run `ssh dragon-warrior-3 'sh -s -- dragon-warrior-3 --stdout' < mac-inventory.sh`.

**This repository is public.** Review the JSON locally. It reveals the collection time, system build, model, installed tool indicators, capacity, link type, battery and sleep details. The collector selects fields and omits serial numbers, UUIDs, host and user names, Wi-Fi names, addresses and raw command output. It never sends the report. Keep anything sensitive under `private/` and avoid uploading a full System Information report. To share a reviewed file without installing Git on each Mac, copy it to the M5 checkout under `inventory/` or use GitHub's file upload page. From an authenticated clone on main, stage one report at a time.

~~~sh
git pull --ff-only
git add -- inventory/dragon-warrior-1.json
git diff --cached -- inventory/dragon-warrior-1.json
git commit -m "Record dragon-warrior-1 hardware" -- inventory/dragon-warrior-1.json
git push origin main
~~~

Read `review` first. Missing optional fields can be null or empty. App detection checks the standard system and user Applications folders. Command presence does not prove that an engine is running. The route check looks for non-default IPv4 routes on macOS overlapping the default pod and service ranges. Recheck the guest and any VPN separately. The 80 GiB free-space prompt budgets 64 GiB of possible VM disk growth plus host headroom. Neither that heuristic nor an empty review list proves the VM can start. Battery recalls and hardware safety checks remain local.

## Test the i9 before adding workers

1. Check that the report shows Intel x86_64, an i9, an available hypervisor and sufficient SSD space. Confirm the actual macOS 15 build. Keep the Mac awake and ventilated with the lid open if applicable. Either power source works for a trial. Verify continuous uptime before relying on scheduled jobs. Leave FileVault enabled.
2. Use [stable UTM for Sequoia](https://github.com/utmapp/UTM/releases/tag/v5.0.9-2) and [Debian 13 amd64 netinst](https://www.debian.org/releases/stable/debian-installer/). Follow [the VM steps](docs/01-macs.md) with Virtualize, QEMU, x86_64 and hardware acceleration. Start at 2 vCPUs, 6144 MiB of RAM, 64 GiB of virtual SSD, one virtio NIC, no guest desktop. Name Debian `vm-dragon-warrior-1` and keep the Kubernetes name `dragon-warrior-1`. Do not install the Big Sur build on Sequoia.
3. Try bridged Wi-Fi first. Confirm a separate lease for the guest, reserve the guest address and verify SSH from the M5. If that fails, use Ethernet on the i9 or test one guest on Shared Network with [ProxyJump](docs/02-network.md#alternate-routes-when-bridging-fails). Keep inbound Internet forwarding off. Settle on a stable guest IP and interface before installing K3s. The jump option carries SSH only.
4. On the M5 create separate admin and submit keys using [the key steps](docs/01-macs.md). The admin public key belongs in the guest operator account. The second public key is for labsubmit. Merge the relevant [aliases](ssh-config.example) and verify the guest host key. Follow [the Debian and server instructions](docs/03-k3s.md) through the login and renewal steps. Stop before joining an agent. Keep the nightly schedule suspended.
5. From the M5 project directory, copy the three files below to the existing guest workspace. Run the acceptance test as operator. It uses sudo for server checks and runs both Jobs with the restricted submit credentials. Review the scripts before running them.

~~~sh
scp check-i9.py jobs.py examples/shards.py lab-admin:maclab/
ssh -t lab-admin 'cd ~/maclab && python3 check-i9.py'
~~~

The live test expects one enabled, running K3s server with a Ready, schedulable Linux amd64 control plane, no reported pressure, [healthy API endpoints](https://kubernetes.io/docs/reference/using-api/health-checks/), ready DNS and echo deployments and available node metrics. If metrics have just started, wait a minute and retry. It checks that the submit login can create Jobs while requests to read secrets and create pods directly are denied. It [runs a copy of the CronJob](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_create/kubectl_create_job/) once, checks the 256 KiB service response and verifies six indexed CPU shards on the i9 with a total of 17,984 primes. Each invocation creates two short-lived Jobs when successful. Existing TTL rules retire them. The paused schedule stays paused. The manual copy tests the template. It does not prove a timer fired.

6. On the M5 run `ssh lab-api hostname`, `python3 lab.py status` and `python3 lab.py view`. Open the loopback URL, expect `dragon-warrior-1`, then close the tunnel. Use [the scheduling guide](docs/04-workloads.md) to observe one intentionally enabled scheduled run without a connected M5, then suspend it again. Keep schedules off until testing is complete.
7. After finishing Jobs, reboot Debian. Repeat the check, verify the same address and confirm earlier Job records survive. Repeat after a controlled host restart and record whether local unlock, macOS login and VM startup are needed. Verify access beyond the first credential refresh and take an [off-host backup](docs/03-k3s.md#recovery-and-ongoing-care). A single server has downtime during maintenance. Cross-node VXLAN, placement and sustained throughput still need a second node.

### Fallbacks worth keeping

| Situation | Alternative and limits |
|---|---|
| Require startup before interactive macOS login | [UTM headless mode](https://docs.getutm.app/advanced/headless/) still needs UTM open. [VirtualBox 7.2](https://docs.oracle.com/en/virtualization/virtualbox/7.2/user/installation.html) supports Intel Sequoia and documents a [launchd service](https://docs.oracle.com/en/virtualization/virtualbox/7.2/user/AdvancedTopics.html). Trial a fresh guest and test a cold boot. [FileVault](https://support.apple.com/en-us/102316) can still require an unlock. |
| Considering other desktop hypervisors | [Parallels compatibility](https://kb.parallels.com/en/114381) includes Sequoia. Versions 20 onward [removed the Mac-start option](https://kb.parallels.com/en/123298). [Fusion is free](https://blogs.vmware.com/cloud-foundation/2024/11/11/vmware-fusion-and-workstation-are-now-free-for-all-users/). Verify the exact installer and host version first. A licensing announcement does not establish legacy download access. |
| Big Sur i7 has trouble with UTM 4.7.5 | The [VirtualBox 7.1 manual](https://docs.oracle.com/en/virtualization/virtualbox/7.1/user/Introduction.html) lists Intel Big Sur. Oracle's [7.1.18 archive](https://download.virtualbox.org/virtualbox/7.1.18/) has the Intel OSX disk image and checksums. Treat old builds as compatibility trials on a trusted network. Direct SSH stays available. |

For offline development run `node mac-inventory.test.cjs` for synthetic macOS fixtures, `python3 check-i9.py --offline` for the generated CPU command and `python3 -m unittest discover -s tests -v` for the launcher. None of these offline checks boots a VM or contacts Kubernetes.

## Run the i7 benchmark without a terminal

On the Windows controller, double-click **Start-i7.cmd** in the checked-out folder. Keep it beside `i7_bench.py` and `i7_cpu.py`. It begins immediately, uses only the existing SSH aliases `dragon-warrior-3` and `dragon-warrior-4`, and opens a local HTML report. It never requests a password. No Kubernetes, Docker or administrator rights are needed. On a Mac controller with Python 3.10+ and FFmpeg, the same runner is available as `python3 i7_bench.py`.

- **Before starting**, keep both i7s awake and ventilated. Check battery condition before sustained use. The runner checks macOS and the processor. It records the power source and accepts both battery and AC power. It uses [caffeinate](https://manp.gs/mac/8/caffeinate) for the CPU and video commands. These temporary assertions do not change sleep settings.
- **Python** comes from the [Astral standalone release](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215). The controller requests [release metadata](https://docs.github.com/en/rest/releases/releases) and [asset digests](https://docs.github.com/en/rest/releases/assets). It selects only a standard [Intel Mac install-only archive](https://gregoryszorc.com/docs/python-build-standalone/main/running.html) for CPython 3.14. SHA-256 is checked before transfer and again on the Mac. The program tests the runtime before placing it at `~/.local/share/dragon-warriors/cpython-3.14-20261215` and reuses it on subsequent runs. No shell startup files or system Python are changed. The lab SSH runner will find this interpreter. A normal Terminal session may still have a different default Python.
- **CPU** runs the same verified prime-counting workload with one and four processes. It warms up both modes, alternates their order and reports median throughput across three samples. The four workers use a [process pool](https://docs.python.org/3/library/concurrent.futures.html). The test measures this workload under current power and thermal conditions.
- **Video** uses the pinned [imageio-ffmpeg Windows wheel](https://pypi.org/project/imageio-ffmpeg/0.6.0/) to generate an eight-second 1080p30 [test pattern](https://ffmpeg.org/ffmpeg-filters.html). The controller verifies the wheel before using its bundled executable. Both hosts receive the same clip. Each Mac uses [avconvert](https://keith.github.io/xcode-man-pages/avconvert.1.html) to generate a 720p MOV. The [Mac timer](https://manp.gs/mac/1/time) excludes network transfers and local validation. The controller decodes every output frame and checks dimensions and count. These measurements do not identify the encoder hardware or predict results for all real footage.
- **Files** stay on the controller under `runs/i7-<timestamp>-<id>/`. Open `report.html` for the comparison, `results.json` for raw timings, or the MOV files for playback. The Git-ignored `private/i7-cache/` holds downloaded archives. The runner removes its temporary session directory on each Mac after testing. No results are automatically sent to GitHub.

An unreachable Mac does not prevent the other from running. A Python failure leaves the video path available. If a download fails, check the controller's access to GitHub, the GitHub release asset service, PyPI and files.pythonhosted.org. For host-key errors, verify the Mac fingerprint before correcting the alias. Avoid bypassing SSH host-key checks. For offline developer tests use `python -m unittest test_i7_bench` and `python -m unittest discover -s tests`.

## Run the tests on Dragon 2

Double-click **Start-dragon-2.cmd** on Windows or run `& .\Start-dragon-2.cmd` from the repository in PowerShell. This selects only the second i9, leaving the control-plane Mac and both i7s alone.

- If the SSH alias is missing, enter the Mac's private IPv4 address. An existing address in `private/dragon-warrior-2.json` takes priority. The initial account defaults to `dragon-warrior-2`. You can enter a different short name during first contact.
- When key setup is offered, compare the Ed25519 fingerprint with the Mac's own fingerprint using [the first-contact instructions](docs/00-first-contact.md). Accept only a match. OpenSSH may request the Mac password interactively. The launcher checks for the inventoried MacBookPro15,1 and i9-9880H, appends the controller's public key if absent and verifies noninteractive login. The private key stays on the controller. This does not edit your SSH config.
- After the hardware check, the Mac counts primes below 200,000 with built-in awk. Expect 17,984. The same Python runtime, one- and four-process workloads, transfer measurements and 720p video validation used on the i7s follow. Four processes keep the test comparable across machines. They do not measure all eight physical i9 cores.
- Results go to `runs/dragon-warrior-2-<timestamp>-<id>/`. The HTML report opens automatically on Windows. Check `results.json` for the Mac's model, RAM, cores, free disk, virtualization capability, power source and timings. If the login or download fails, the report includes the problem. An SSH failure stops the run before software downloads.

For an already configured SSH alias, the noninteractive runner is `python3 i7_bench.py --dragon-2`. Use `--setup-ssh` only for interactive first contact. The original **Start-i7.cmd** still selects only dragons 3 and 4.
