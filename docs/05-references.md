# 5 · Compatibility and primary sources

Checked 21 December 2026. Recheck the OS floor and release notes when installing. See the [host inventories](../inventory/) and [verified native measurements](../TASKS.md#verified-native-results) for Dragons 2–4. Dragon 1's inventory, wired networking and guest throughput remain open. The [JSONL source index](../references.jsonl) includes a summary and five key points per entry.

## Software choices

| Where | Software | Compatibility and source |
|---|---|---|
| M5 Pro | Terminal, ssh, scp, Python 3 | [Apple Terminal](https://support.apple.com/guide/terminal/connect-to-servers-trml1018/mac) and [Python macOS installers](https://www.python.org/downloads/macos/). The client needs Python 3.10+. Use a current patched native build |
| Optional local Kubernetes client | `kubectl` for darwin/arm64 | [macOS install and version matching](https://kubernetes.io/docs/tasks/tools/install-kubectl-macos/). Keep within one minor version of the API. The included launcher uses SSH and the server's bundled client instead |
| Windows console | OpenSSH and Python | [Windows kubectl compatibility](https://kubernetes.io/docs/tasks/tools/install-kubectl-windows/). Existing local kubectl 1.30.2 is unnecessary for this workflow |
| macOS Big Sur | Remote Login, optional Python, native media utility | [Apple Remote Login](https://support.apple.com/guide/mac-help/allow-a-remote-computer-to-access-your-mac-mchlp1066/mac), [Python 3.14 universal2](https://docs.python.org/3.14/using/mac.html) and [avconvert manual](https://keith.github.io/xcode-man-pages/avconvert.1.html). Confirm presets locally. Third-party Python wheels can have newer OS floors |
| macOS 11.3–11.x on Intel | UTM 4.7.5 build 118 | [UTM install compatibility](https://docs.getutm.app/installation/macos/), [v4 minimum OS](https://github.com/utmapp/UTM/discussions/4753), [release and build warning](https://github.com/utmapp/UTM/releases/tag/v4.7.5), [architecture](https://docs.getutm.app/settings-qemu/system/), [networking](https://docs.getutm.app/settings-qemu/devices/network/network/) and [scripting](https://docs.getutm.app/scripting/scripting/) |
| Intel guest | Debian 13 amd64 netinst | [Stable installation media](https://www.debian.org/releases/stable/debian-installer/), [release lifecycle](https://www.debian.org/releases/), [FFmpeg packages](https://packages.debian.org/search?arch=amd64&keywords=ffmpeg&suite=trixie). Debian lists full support to August 2028 and LTS to June 2030, with LTS coverage limits |
| Debian guest | K3s stable x86_64 | [Requirements and ports](https://docs.k3s.io/installation/requirements), [architecture](https://docs.k3s.io/architecture), [bundled tools](https://docs.k3s.io/cli). Baselines before workloads are two cores and 2 GB for a server, one core and 512 MB for an agent |
| Batch pod | Python 3.13 slim trixie | [Official image tags and platform list](https://hub.docker.com/_/python/tags?name=3.13-slim). Tags move. Pin a tested image digest for repeatable production use |
| Optional builds on the M5 | Docker Buildx | [Multi-platform images](https://docs.docker.com/build/building/multi-platform/). [Docker Desktop for Mac](https://docs.docker.com/desktop/setup/install/mac-install/) supports a moving window of current and previous two macOS versions, which excludes Big Sur |

## Mac-specific checks

- [Apple Hypervisor support](https://developer.apple.com/documentation/Hypervisor) explains the runtime check using `kern.hv_support`. [2018 MacBook Pro announcement](https://www.apple.com/newsroom/2018/07/apple-updates-macbook-pro-with-faster-performance-and-new-features-for-pros/) and [T2 models](https://support.apple.com/en-us/103265) help identify later hardware.
- [Apple security releases](https://support.apple.com/en-us/100100), [power settings](https://support.apple.com/guide/mac-help/set-sleep-and-wake-settings-mchle41a6ccd/mac) and [15-inch MacBook Pro battery recall](https://support.apple.com/en-asia/15-inch-macbook-pro-battery-recall) cover important host limitations.
- [Intel startup keys](https://support.apple.com/en-us/102603), [Debian community Apple notes](https://wiki.debian.org/InstallingDebianOn/Apple) and [Broadcom wireless drivers](https://wiki.debian.org/wl) inform the external-boot branch. Reports vary by hardware and Debian version.

## Installation, scheduling and operations

| Topic | Documentation |
|---|---|
| Installation | [Quick start](https://docs.k3s.io/quick-start), [installer variables](https://docs.k3s.io/reference/env-variables), [configuration](https://docs.k3s.io/installation/configuration), [server flags](https://docs.k3s.io/cli/server), [agent flags](https://docs.k3s.io/cli/agent), [Linux swap](https://kubernetes.io/docs/reference/node/swap-behavior/) |
| Credentials | [K3s tokens](https://docs.k3s.io/cli/token), [admin kubeconfig](https://docs.k3s.io/cluster-access), [short-lived service credentials](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_create/kubectl_create_token/), [RBAC risks](https://kubernetes.io/docs/concepts/security/rbac-good-practices/) |
| Networking | [Flannel backends](https://docs.k3s.io/networking/basic-network-options), [bundled services](https://docs.k3s.io/networking/networking-services), [network policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/), [optional Tailscale integration](https://docs.k3s.io/networking/distributed-multicloud), [MTU and relay diagnostics](https://tailscale.com/docs/reference/troubleshooting/network-configuration/tcp-connection-two-devices) |
| Scheduling | [Indexed Jobs](https://kubernetes.io/docs/concepts/workloads/controllers/job/), [CronJob semantics](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/), [requests and limits](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/), [spread constraints](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/), [Kueue admission](https://kueue.sigs.k8s.io/docs/concepts/admission/) |
| Operations | [Storage](https://docs.k3s.io/add-ons/storage), [image import](https://docs.k3s.io/add-ons/import-images), [backup and recovery](https://docs.k3s.io/datastore/backup-restore), [upgrade sequence](https://docs.k3s.io/upgrades/manual), [restricted pods](https://kubernetes.io/docs/concepts/security/pod-security-standards/) |
