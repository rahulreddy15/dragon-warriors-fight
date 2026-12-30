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
   - **Network:** plug in wired Ethernet (`eno1` is the onboard Intel Gigabit port) so the machine gets a wired LAN lease from the same router as the Dragon Warriors (the actual build runs wired only, no Wi-Fi).
   - **Hostname:** `ronin-1` (domain name blank).
   - **Root password:** leave **blank** so Debian automatically gives your user `sudo` access.
   - **User account:** full name `Ronin One Operator`, short username **`ronin-1-operator`**, strong temporary password (you will disable password reliance once your M5 Pro key is enrolled).
   - **Disk partitioning:** pick the target SSD for Debian carefully (do not overwrite any disk you want to keep). Use **Guided – use entire disk** (ext4 handles sudden power cuts cleanly with journaling).
   - **Software selection:** check:
     - `[x] SSH server`
     - `[x] standard system utilities`
     - `[x] Xfce` desktop environment (this build has a local Xfce desktop on X11/LightDM; keep **no Wayland/GNOME** — X11 avoids the NVIDIA GSP regression on recent 620.x drivers). A local desktop is optional; a headless install works too, and the never-sleep settings in Step 4.5 are simply skipped when Xfce/LightDM are absent.
4. Finish installation, unplug the USB stick, and reboot into Debian.

---

## Step 3 · Bootstrap `ronin-1` and connect from your M5 Pro

Log in locally on `ronin-1`'s console as `ronin-1-operator` and run ONE command (use `wget` if `curl` is not installed yet on a fresh minimal Debian):

```sh
wget -qO- https://raw.githubusercontent.com/rahulreddy15/dragon-warriors-fight/main/scripts/ronin-bootstrap.sh | sudo bash
# or, if curl is installed:
curl -fsSL https://raw.githubusercontent.com/rahulreddy15/dragon-warriors-fight/main/scripts/ronin-bootstrap.sh | sudo bash
```

*(If the wired link is not up, check `ip -br link` / `nmcli device status`; this build uses wired `eno1`.)*

`ronin-bootstrap.sh` installs K3s prerequisites, enables `ssh`, configures passwordless `sudo` for `SUDO_USER` (defaults to `operator` if run as another user), disables swap, masks `sleep.target`/`suspend.target`/`hibernate.target`/`hybrid-sleep.target`, caps `journald` at 200 MiB (power-cut hygiene), and prints:
- `ronin-1`'s **IPv4 address** and **MAC address** (save the MAC for your router's DHCP reservation batch!)
- Detected **RTX 2060 Super** PCI device
- `ronin-1`'s **SSH ED25519 fingerprint**

Now switch back to your **M5 Pro** (you won't need the PC's keyboard/monitor again!):

```sh
./scripts/enroll-ronin.sh <RONIN_1_IP> ronin-1 ronin-1-operator
```

Confirm the ED25519 fingerprint matches `ronin-1`'s screen, enter `ronin-1-operator`'s password once, and the script installs `~/.ssh/maclab_admin_ed25519.pub`, adds `Host ronin-1` to `~/.ssh/config`, and verifies `./lab probe ronin-1`.

---

## Step 4 · Install NVIDIA RTX 2060 Super drivers & Container Toolkit (from M5 Pro)

Run the driver & container toolkit installer over SSH:

```sh
ssh ronin-1 'sudo bash -s' < scripts/ronin-gpu-setup.sh
```

This adds NVIDIA's official **Debian 13 CUDA repository** with `cuda-keyring` (`https://developer.download.nvidia.com/compute/cuda/repos/debian13/x86_64`), installs `linux-image-amd64`, `linux-headers-amd64`, `nvidia-open` + `nvidia-persistenced` (verified **620.70.10**, open kernel modules for Turing RTX 2060 Super; `nvidia-driver-cuda` already provides `nvidia-smi`, so the standalone `nvidia-smi` package is intentionally not installed because it conflicts with it), and installs the official **`nvidia-container-toolkit`** (verified **1.20.3**, providing `/usr/bin/nvidia-container-runtime` for K3s's embedded `containerd`).

Reboot `ronin-1` to load the NVIDIA kernel module and verify the GPU:

```sh
ssh ronin-1 'sudo reboot'
# Wait ~30 seconds, then verify:
ssh ronin-1 'nvidia-smi'
```

You should see **`NVIDIA GeForce RTX 2060 SUPER`** with **`8192MiB`** memory (`NVIDIA-SMI 620.70.10`, CUDA UMD 13.5). The Xorg session on `ronin-1` uses the NVIDIA display driver (`Disp.A: On`), so the local desktop is driven by the RTX 2060 Super.

---

## Step 4.5 · Keep the desktop from sleeping, blanking, or locking (optional, Xfce/LightDM)

`ronin-bootstrap.sh` already masks `sleep.target`, `suspend.target`, `hibernate.target`, and `hybrid-sleep.target`. When Xfce + LightDM are installed, also disable lock/blanking/DPMS in the desktop session (the configuration live on `ronin-1`):

```sh
ssh ronin-1 'sudo bash -s' <<'EOF'
set -euo pipefail
U="ronin-1-operator"
UID_N="$(id -u "$U")"
XENV=(env DISPLAY=:0 XDG_RUNTIME_DIR="/run/user/$UID_N")

# 1. Disable light-locker now and on future logins
sudo -u "$U" "${XENV[@]}" pkill -x light-locker 2>/dev/null || true
sudo -u "$U" mkdir -p "/home/$U/.config/autostart"
sudo tee "/home/$U/.config/autostart/light-locker.desktop" >/dev/null <<'DESKTOP'
[Desktop Entry]
Type=Application
Hidden=true
DESKTOP
sudo chown -R "$U:$U" "/home/$U/.config/autostart"

# 2. Xfce power manager + session: never blank, sleep, or lock
x() { sudo -u "$U" "${XENV[@]}" xfconf-query "$@"; }
setp() { # channel property type value
  if x -c "$1" -p "$2" >/dev/null 2>&1; then
    x -c "$1" -p "$2" -s "$4"
  else
    x -c "$1" -p "$2" -n -t "$3" -s "$4"
  fi
}
setp xfce4-power-manager /xfce4-power-manager/dpms-enabled bool false
setp xfce4-power-manager /xfce4-power-manager/blank-on-ac int 0
setp xfce4-power-manager /xfce4-power-manager/dpms-on-ac-sleep int 0
setp xfce4-power-manager /xfce4-power-manager/dpms-on-ac-off int 0
setp xfce4-power-manager /xfce4-power-manager/inactivity-on-ac int 0
setp xfce4-session /shutdown/LockScreen bool false
sudo -u "$U" "${XENV[@]}" xset s off -dpms s noblank 2>/dev/null || true

# 3. Xorg never blanks (system-wide, applies to LightDM and sessions)
sudo mkdir -p /etc/X11/xorg.conf.d
sudo tee /etc/X11/xorg.conf.d/10-no-blank.conf >/dev/null <<'XORG'
Section "ServerFlags"
    Option "BlankTime" "0"
    Option "StandbyTime" "0"
    Option "SuspendTime" "0"
    Option "OffTime" "0"
EndSection
XORG

# 4. LightDM: Xorg with screensaver off + DPMS disabled, auto-login after reboot
sudo mkdir -p /etc/lightdm/lightdm.conf.d
sudo tee /etc/lightdm/lightdm.conf.d/50-maclab-no-blank.conf >/dev/null <<LIGHTDM
[Seat:*]
autologin-user=$U
autologin-user-timeout=0
xserver-command=X -s 0 -dpms
LIGHTDM
EOF
```

Verify with:

```sh
ssh ronin-1 'pgrep -af light-locker || echo "light-locker: not running"'
ssh ronin-1 'sudo -u ronin-1-operator env DISPLAY=:0 XDG_RUNTIME_DIR=/run/user/1000 xset q | grep -A1 "Screen Saver"'
```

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

[`examples/gpu/ollama.yaml`](../examples/gpu/ollama.yaml) is tuned for `qwen3.5:9b` Q4_K_M (~5.6 GB), the largest context that stays **100% in 8 GB VRAM** with flash attention and an `q8_0` KV cache: **32768 tokens**. It keeps one runner/model loaded (`OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_KEEP_ALIVE=-1`) and sets `OLLAMA_CONTEXT_LENGTH=32768`; larger contexts (40960+) spill layers to CPU. Use API `think: "max"` (or `reasoning_effort: "max"` on the OpenAI-compatible endpoint) for maximum reasoning effort.

```sh
kubectl apply -f examples/gpu/ollama.yaml
kubectl -n dragon-ai rollout status deployment/ollama --timeout=300s

# Pull and chat with qwen3.5:9b right from your M5 Pro over Wi-Fi:
curl http://<RONIN_1_IP>:30434/api/pull -d '{"name": "qwen3.5:9b"}'
curl http://<RONIN_1_IP>:30434/api/generate -d '{"model": "qwen3.5:9b", "prompt": "Explain Kubernetes taints in two sentences.", "think": "max", "stream": false}'
```

*(If you have the `ollama` CLI installed on your M5 Pro, run `OLLAMA_HOST=http://<RONIN_1_IP>:30434 ollama run qwen3.5:9b`.)* The OpenAI-compatible API is at `http://<RONIN_1_IP>:30434/v1` (no authentication; trusted LAN only).

### 3. Plug-and-play LAN chat UI (**Open WebUI** on `NodePort 30435`)

[`examples/gpu/open-webui/`](../examples/gpu/open-webui/) deploys the upstream open-source **Open WebUI** (`ghcr.io/open-webui/open-webui:v0.14.3-slim`) on `ronin-1` next to Ollama, with a 5 GiB local-path PVC for chat history:

- Connects to the in-cluster Ollama Service (`ollama.dragon-ai.svc.cluster.local:11434`).
- Preselects `qwen3.5:9b` and passes `num_ctx: 32768`, `think: "max"`, `keep_alive: -1` by default (`DEFAULT_MODEL_PARAMS`).
- Runs with `WEBUI_AUTH=false` on the trusted LAN (no signup/login), `OFFLINE_MODE=true` (no telemetry/update checks), and disables background title/tag/follow-up/autocomplete LLM calls so the single GPU runner serves the active chat only.

```sh
kubectl apply -k examples/gpu/open-webui
kubectl -n dragon-ai rollout status deployment/open-webui --timeout=300s
```

Open `http://<RONIN_1_IP>:30435` in a browser. It shares the same Ollama API (`NodePort 30434`) and model profile; no custom UI code is maintained in this repo.

### 4. Open-source prompt evaluation (**promptfoo** Job)

[`examples/gpu/qwen-eval/`](../examples/gpu/qwen-eval/) runs an 8-test suite derived from promptfoo's own examples (translation, JSON, summarization, arithmetic, instruction following, code) against `qwen3.5:9b` with `think: max` and `num_ctx: 32768`. It executes in a Kubernetes Job on `ronin-1` using Node 24 and `npx promptfoo@0.128.0` (in an isolated pod, so local Node 22 is not a constraint). Failed assertions are reported in the logs without failing the Job; real errors still fail it.

```sh
kubectl -n dragon-ai delete job qwen-prompt-eval --ignore-not-found
kubectl apply -k examples/gpu/qwen-eval
kubectl -n dragon-ai wait --for=condition=complete job/qwen-prompt-eval --timeout=900s
kubectl -n dragon-ai logs job/qwen-prompt-eval
```

Live result: **7/8 assertions passed** (87.5%; 7,260 tokens, 2m10s, Job `Complete`). The single failure is the promptfoo "pirate rephrase" test expecting the word `ahoy`. Open WebUI is verified at `http://<RONIN_1_IP>:30435` (`/health` returns `{"status":true}`); its single-user mode auto-signs in on first browser visit, lists `qwen3.5:9b`, and forwarding a chat through Open WebUI kept Ollama at 32768 context / 100% GPU (`ollama ps`).

### Tear down GPU workloads cleanly anytime

```sh
kubectl delete -k examples/gpu/qwen-eval
kubectl delete -k examples/gpu/open-webui
kubectl delete -f examples/gpu/ollama.yaml
kubectl delete -f examples/gpu/nvidia-smi-job.yaml
```

### What happens during a power cut?

1. `ronin-1` loses power → K3s marks `ronin-1` `NotReady` after ~40 seconds.
2. Core services on `dragon-warrior-1/3/4` (API server, CoreDNS, Arena, CNPG, steady jobs) keep running unaffected because they don't tolerate `maclab.power=grid:NoSchedule`.
3. When power returns and `ronin-1` boots, `k3s-agent` reconnects automatically, `nvidia-device-plugin` re-advertises `nvidia.com/gpu: 1`, and `ollama` resumes with its models still cached on its local SSD PVC.
4. `ronin-1`'s wired MAC address is recorded in `private/dhcp-reservations.txt` for the router DHCP reservation alongside the Dragon Warriors, and LightDM auto-logs into Xfce after boot so the display never sits at a login prompt.
