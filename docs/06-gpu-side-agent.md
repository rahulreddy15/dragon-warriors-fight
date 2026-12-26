# 6 · Side GPU Agent (`ronin-1`) — Bare-Metal Debian 13 + RTX 2060 Super

## Naming & power-aware scheduling scheme

The cluster separates **always-on, battery/UPS-backed core nodes** from **grid-powered bare-metal side nodes**:

| Prefix | Hardware | Power | Scheduling contract |
|---|---|---|---|
| `dragon-warrior-<N>` | Intel MacBook Pros (Debian 13 UTM VMs) | Battery + power backup | Control plane, CoreDNS, CNPG Postgres, steady services & batch jobs |
| **`ronin-<N>`** | Desktop PCs (bare-metal Debian 13) | Grid power only (no UPS) | Opportunistic GPU/AI & burst compute — **tainted `maclab.power=grid:NoSchedule`** |

**Why the `ronin-1` taint matters:** because `ronin-1` can drop unexpectedly during a power cut, `k3s/config/gpu-agent.yaml` adds:
- **Labels:** `maclab.pool=gpu`, `maclab.power=grid`, `maclab.gpu=rtx-2060-super`
- **Taint:** `maclab.power=grid:NoSchedule`

Ordinary cluster services and `--pool worker` jobs never land on `ronin-1`, so a sudden power cut never disrupts the Dragon Warriors. Only AI/GPU pods that explicitly tolerate `maclab.power=grid:NoSchedule` and request `nvidia.com/gpu: 1` schedule onto it. When power returns and `ronin-1` boots, `k3s-agent` reconnects automatically.

**Target hardware (`ronin-1`):** Intel Core i7-9700K (8c/8t), 32 GiB RAM, NVIDIA GeForce RTX 2060 Super (8 GB GDDR6 VRAM, Turing TU106).

---

## Step 1 · Create the bootable Debian 13 USB drive (on your M5 Pro)

You already have the verified Debian 13.8.0 amd64 `netinst` ISO cached locally under `private/downloads/debian-13.8.0-amd64-netinst.iso` (Debian 13 includes `non-free-firmware` for most Wi-Fi cards out of the box).

1. Plug a spare **4 GB+ USB flash drive** into your M5 Pro (everything on it will be erased).
2. Run the safe flasher from the repository root:

```sh
./scripts/make-debian-usb.sh
```

The script verifies the ISO's SHA-512 checksum, lists only **external physical** disks (refusing `disk0` and internal volumes), asks you to type `FLASH diskN` to confirm, writes the hybrid ISO to `/dev/rdiskN`, and ejects the stick when done.

---

## Step 2 · Install bare-metal Debian 13 on the PC

1. Plug the USB drive into the PC and power on. Press your motherboard's boot-menu key (**F8 / F11 / F12 / Del** depending on board) and pick the **UEFI** entry for the USB stick.
2. **Recommended BIOS checks (while you're there):**
   - **Secure Boot → Disabled** (important so NVIDIA DKMS kernel modules load cleanly without manual MOK signing).
   - **Optional — Restore on AC Power Loss:** set to **Power Off** if you prefer manual startup after power cuts, or **Power On** if you want `ronin-1` to rejoin automatically when grid power stabilizes.
3. Choose **Install** (text installer) or **Graphical install**:
   - **Network:** select your Wi-Fi interface (or plug in Ethernet for the fastest install) and connect to the same home `192.168.x.x` Wi-Fi SSID as the Dragon Warriors.
   - **Hostname:** `ronin-1` (domain name blank).
   - **Root password:** leave **blank** so Debian automatically gives your user `sudo` access.
   - **User account:** full name `Operator`, short username **`operator`**, strong temporary password (you will disable password reliance once your M5 Pro key is enrolled).
   - **Disk partitioning:** pick the target SSD for Debian carefully (do not overwrite any disk you want to keep). Use **Guided – use entire disk** (ext4 handles sudden power cuts cleanly with journaling).
   - **Software selection:** check **ONLY**:
     - `[x] SSH server`
     - `[x] standard system utilities`
     - **Uncheck** Debian desktop environment / GNOME / print server — headless keeps all 32 GiB RAM and 8 GB VRAM free for AI workloads.
4. Finish installation, unplug the USB stick, and reboot into Debian.

---

## Step 3 · Bootstrap `ronin-1` and connect from your M5 Pro

Log in locally on `ronin-1`'s console as `operator` and run ONE command (use `wget` if `curl` is not installed yet on a fresh minimal Debian):

```sh
wget -qO- https://raw.githubusercontent.com/rahulreddy15/dragon-warriors-fight/main/scripts/ronin-bootstrap.sh | sudo bash
# or, if curl is installed:
curl -fsSL https://raw.githubusercontent.com/rahulreddy15/dragon-warriors-fight/main/scripts/ronin-bootstrap.sh | sudo bash
```

*(If Wi-Fi didn't auto-connect after install, run `sudo nmtui` → **Activate a connection**, select your home Wi-Fi SSID, enter the passphrase, then run the `curl` line above.)*

`ronin-bootstrap.sh` installs K3s prerequisites, enables `ssh`, configures passwordless `sudo` for `operator`, disables swap, disables desktop sleep/suspend, caps `journald` at 200 MiB (power-cut hygiene), and prints:
- `ronin-1`'s **IPv4 address** and **MAC address** (save the MAC for your router's DHCP reservation batch!)
- Detected **RTX 2060 Super** PCI device
- `ronin-1`'s **SSH ED25519 fingerprint**

Now switch back to your **M5 Pro** (you won't need the PC's keyboard/monitor again!):

```sh
./scripts/enroll-ronin.sh <RONIN_1_IP> ronin-1
```

Confirm the ED25519 fingerprint matches `ronin-1`'s screen, enter `operator`'s password once, and the script installs `~/.ssh/maclab_admin_ed25519.pub`, adds `Host ronin-1` to `~/.ssh/config`, and verifies `./lab probe ronin-1`.

---

## Step 4 · Install NVIDIA RTX 2060 Super drivers & Container Toolkit (from M5 Pro)

Run the driver & container toolkit installer over SSH:

```sh
ssh ronin-1 'sudo bash -s' < scripts/ronin-gpu-setup.sh
```

This enables Debian 13's `contrib non-free non-free-firmware` repositories, installs `linux-headers-amd64`, `firmware-misc-nonfree`, `nvidia-open-kernel-dkms` + `nvidia-driver` (headless, `--no-install-recommends` — NVIDIA's recommended open kernel module for Turing RTX 2060 Super), and installs the official **`nvidia-container-toolkit`** (which provides `/usr/bin/nvidia-container-runtime` for K3s's embedded `containerd`).

Reboot `ronin-1` to load the NVIDIA kernel module and verify the GPU:

```sh
ssh ronin-1 'sudo reboot'
# Wait ~30 seconds, then verify:
ssh ronin-1 'nvidia-smi'
```

You should see **`NVIDIA GeForce RTX 2060 SUPER`** with **`8192MiB`** memory.

---

## Step 5 · Join `ronin-1` to the K3s cluster & enable GPU scheduling

From your **M5 Pro**, run:

```sh
./scripts/join-ronin.sh ronin-1
```

This automatically:
1. Checks `nvidia-smi`, `/usr/bin/nvidia-container-runtime`, and TCP 6443 reachability to `dragon-warrior-1`.
2. Matches the server's exact K3s `+k3sN` release and generates `private/ronin-1.yaml` from [`k3s/config/gpu-agent.yaml`](../k3s/config/gpu-agent.yaml) (with `maclab.pool=gpu`, `maclab.power=grid`, and taint `maclab.power=grid:NoSchedule`).
3. Pipes the dedicated agent token privately from `dragon-warrior-1` to `ronin-1` (never printed or committed).
4. Installs `k3s-agent` and verifies K3s auto-detected the `nvidia` containerd runtime.
5. Applies [`k3s/gpu/nvidia-device-plugin.yaml`](../k3s/gpu/nvidia-device-plugin.yaml) (pinned strictly to `maclab.pool=gpu` so it never runs on the Macs) and waits until `ronin-1` advertises `nvidia.com/gpu: 1`.

Verify from your M5 Pro:

```sh
kubectl get nodes -o custom-columns="NAME:.metadata.name,READY:.status.conditions[?(@.type=='Ready')].status,CPU:.status.capacity.cpu,MEM:.status.capacity.memory,GPU:.status.capacity.nvidia\.com/gpu"
```

---

## Step 6 · Run GPU-accelerated AI workloads on the RTX 2060 Super

### 1. 10-second `nvidia-smi` Kubernetes smoke test

```sh
kubectl apply -f examples/gpu/nvidia-smi-job.yaml
kubectl -n dragon-ai wait --for=condition=complete job/gpu-smoke-test --timeout=180s
kubectl -n dragon-ai logs job/gpu-smoke-test
```

### 2. Local LLM server (**Ollama** on `NodePort 30434`)

With 8 GB VRAM on the RTX 2060 Super, quantized 3B–7B models (`qwen2.5-coder:7b`, `llama3.2:3b`, `gemma2:2b`, `nomic-embed-text`) run completely in GPU VRAM at 50–100+ tokens/sec:

```sh
kubectl apply -f examples/gpu/ollama.yaml
kubectl -n dragon-ai rollout status deployment/ollama --timeout=300s

# Pull and chat with a small model right from your M5 Pro over Wi-Fi:
curl http://<RONIN_1_IP>:30434/api/pull -d '{"name": "llama3.2:3b"}'
curl http://<RONIN_1_IP>:30434/api/generate -d '{"model": "llama3.2:3b", "prompt": "Explain Kubernetes taints in two sentences.", "stream": false}'
```

*(If you have the `ollama` CLI installed on your M5 Pro, just run `OLLAMA_HOST=http://<RONIN_1_IP>:30434 ollama run qwen2.5-coder:7b`!)*

### Tear down GPU workloads cleanly anytime

```sh
kubectl delete -f examples/gpu/ollama.yaml
kubectl delete -f examples/gpu/nvidia-smi-job.yaml
```

### What happens during a power cut?

1. `ronin-1` loses power → K3s marks `ronin-1` `NotReady` after ~40 seconds.
2. Core services on `dragon-warrior-1/3/4` (API server, CoreDNS, Arena, CNPG, steady jobs) keep running unaffected because they don't tolerate `maclab.power=grid:NoSchedule`.
3. When power returns and `ronin-1` boots, `k3s-agent` reconnects automatically, `nvidia-device-plugin` re-advertises `nvidia.com/gpu: 1`, and `ollama` resumes with its models still cached on its local SSD PVC.
4. Add `ronin-1`'s MAC address to `private/dhcp-reservations.txt` so you can reserve its IP on your router along with the Dragon Warriors!
