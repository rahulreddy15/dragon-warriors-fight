# 1 · Get useful work from the Macs first

## Inventory without installing anything

On each old Mac, open Terminal locally. This prints the model identifier without printing a serial number.

```sh
sw_vers -productVersion
uname -m
sysctl hw.model machdep.cpu.brand_string hw.physicalcpu hw.logicalcpu hw.memsize kern.hv_support
df -h "$HOME"
command -v avconvert
command -v python3
```

All four [host inventories](../inventory/) are confirmed. The [21 December native tests](../TASKS.md) covered Dragons 2–4, and their free space reflects the test run. Dragon 1's free space reflects its inventory collection. The last column describes the planned K3s role.

| Mac and K3s node | Model identifier | macOS | Physical / logical CPU | HV | Free disk | Link | Role |
|---|---|---|---|---|---|---|---|
| dragon-warrior-1 | MacBookPro16,1 | 26.7.4 | 8 / 16 | Yes | 734 GiB | Wi-Fi | i9 server |
| dragon-warrior-2 | MacBookPro15,1 | 15.8.4 | 8 / 16 | Yes | 408 GiB | Wi-Fi | Optional i9 worker |
| dragon-warrior-3 | MacBookPro11,3 | 11.7.11 | 4 / 8 | Yes | 435 GiB | Wi-Fi | First i7 worker |
| dragon-warrior-4 | MacBookPro11,3 | 11.7.11 | 4 / 8 | Yes | 205 GiB | Wi-Fi | Second i7 worker |

- For an Intel machine, expect `x86_64` and `kern.hv_support: 1`. Zero or an unavailable check means investigate the actual model before attempting virtualization. If hardware acceleration is unavailable, keep the SSH route. CPU emulation is a poor compute worker.
- Apple offered Core i9 MacBook Pros in 2018. A reported i9 warrants identifying the machine, particularly before assuming older firmware or attempting external boot. Check Apple's [T2 list](https://support.apple.com/en-us/103265). A T2 Mac can still use the VM path.
- Check Software Update for the latest compatible macOS for each model. Apple lists Big Sur 11.7.11 in February 2026 with no published CVE entries. One update does not establish regular security coverage. Limit legacy hosts to the trusted home lab and trusted files.
- For a 15-inch Retina MacBook Pro from mid-2015, check the [Apple battery recall](https://support.apple.com/15-inch-macbook-pro-battery-recall) privately before sustained use. Stop using an affected unit and follow Apple's guidance. Keep cooling vents clear. Avoid a laptop with a damaged or swollen battery.
- Keep the lid open and the Mac awake on battery or AC. For a short attended trial run `caffeinate -i -t 3600` in another Terminal window. Before unattended work, review sleep settings and test lid behavior, power return and an actual host reboot. A booted FileVault Mac may need local unlock and a UTM session before its VM returns.
- Check the first i9 for uptime, stable Wi-Fi, SSD space and cooling before making it the server. Benchmark CPU speed after this decision. A VM with a 64 GiB virtual disk may grow toward that size. Keep extra host free space for updates and snapshots.

## A · Native SSH workers

This lane works even when every VM is off. Skip Remote Login on the macOS hosts entirely if you only want Linux VMs. Linux SSH runs inside each guest in that case.

1. On each participating old Mac, create a standard local account such as `batch`. In Big Sur use System Preferences → Sharing → Remote Login → Only these users and add that account. Leave full disk access off. Restrict SSH to the management devices with a trusted LAN or firewall.
2. Generate a key on the M5 Pro. Choose a passphrase. If the named file already exists, keep it and inspect its public half before reuse. Create the admin key only when setting up Debian.

```sh
mkdir -p ~/.ssh
chmod 700 ~/.ssh
ssh-keygen -t ed25519 -f ~/.ssh/maclab_ed25519 -C m5-batch
ssh-add ~/.ssh/maclab_ed25519
cat ~/.ssh/maclab_ed25519.pub
```

3. While signed in locally as the worker account, append that one **public** key line to `~/.ssh/authorized_keys`. Use `mkdir -p ~/.ssh && chmod 700 ~/.ssh` first, then `chmod 600 ~/.ssh/authorized_keys`. Keep existing keys intact. Never copy a private key to a worker.
4. Inspect the host key locally on the target with `sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` as an administrator. Merge the chosen blocks from [config/ssh-config.example](../config/ssh-config.example) into `~/.ssh/config` on the M5. Set `chmod 600 ~/.ssh/config`. Run `ssh dragon-warrior-3 hostname` interactively and compare the fingerprint before accepting. Repeat for each alias and each controller. The launcher requires known host keys and non-interactive login.
5. Run `./lab probe dragon-warrior-3`. The probe needs no Python on the old Mac. Dragons 2–4 already have Python 3.14.11 under `~/.local/share/dragon-warriors/cpython-3.14-20261215` in the benchmark accounts. Set the SSH alias `User` to the same account so the launcher can find the per-user interpreter. For a new account, install a compatible [universal2 installer](https://www.python.org/downloads/macos/) or pass `--python /path/to/python3` (an absolute path on the target Mac) to `./lab ssh`.

```sh
./lab ssh examples/shards.py --parts 2 --hosts dragon-warrior-3
./lab ssh examples/shards.py --parts 12 --hosts dragon-warrior-3 dragon-warrior-4
```

The launcher queues one item per alias and gives the next item to whichever host finishes first. It retires a failing alias for this run and records failed or unassigned indexes in `runs/<run>/run.json`. It does not replay a possibly completed item. A controller disconnect can interrupt this lane. Keep the M5 awake for SSH or video runs. This is the fastest route for Mac-only frameworks such as VideoToolbox.

## B · A Linux guest on each Intel Mac

1. On macOS 11.3 through 11.x use [UTM 4.7.5](https://github.com/utmapp/UTM/releases/tag/v4.7.5), **build 118**, from the official release. Get `UTM.dmg`. Verify the installed build in About or run `defaults read /Applications/UTM.app/Contents/Info CFBundleVersion`. An earlier build had a startup issue. On 11.0–11.2 update macOS first or stay on lane A. For macOS 12 or newer, choose a current stable UTM build compatible with that host. UTM 4.7.5 is a legacy option. Do not disable Gatekeeper to install it.
2. Obtain [Debian 13 stable netinst for amd64](https://www.debian.org/releases/stable/debian-installer/) from Debian and [verify the ISO](https://www.debian.org/CD/verify). Use the Intel image on old Macs even when downloading it on the M5 Pro.
3. In UTM create a **virtualized** Linux guest using the QEMU backend with hardware acceleration, matching `x86_64` architecture and a virtio disk/NIC. Leave CPU model at its supported default initially. Avoid exposing shared directories or clipboard data that the jobs do not need.

| 16 GB host | Starting vCPU | Guest RAM | Virtual disk | Reason |
|---|---:|---:|---:|---|
| First i9 server | 2 | 6 GiB | 64 GiB | Enough for the API, SQLite and modest jobs |
| Two physical cores | 2 | 6 GiB | 40–64 GiB | Leave headroom for macOS |
| Dragons 2–4 as workers | 2 | 6 GiB | 64 GiB | Measure the pilot first. Trial 3 or 4 vCPUs and 8 GiB only with host headroom |

4. First test **Bridged** with the Wi-Fi interface. If it fails, use Shared Network to test one VM or try a wired bridge. See [networking](02-network.md) before installation. A new guest needs a unique NIC address, hostname, SSH host keys and machine identity. Install guests independently until cloning is deliberately handled.
5. Install only into the VM's virtual disk. Set the Debian hostname to `vm-dragon-warrior-N` using the number from the inventory above. For example, the first i9 guest is `vm-dragon-warrior-1` and registers with K3s as `dragon-warrior-1`. Create `operator`, leave the root password blank if using Debian's sudo setup, select SSH server and standard system utilities and deselect desktop environments. Eject the ISO, reboot and confirm `uname -m` reports `x86_64`.
6. Generate the separate M5 key with `ssh-keygen -t ed25519 -f ~/.ssh/maclab_admin_ed25519 -C m5-admin`. Add its public key to each guest's `operator` account. Check fingerprints in each guest console. Use `ssh-add ~/.ssh/maclab_admin_ed25519` and test `ssh lab-admin hostname`. Continue with [installation](03-k3s.md).

A guest runs on the host's power and login lifecycle. Test `/Applications/UTM.app/Contents/MacOS/utmctl list` and `utmctl start` using the full binary path and the correct VM identifier in the logged-in session. Test a full reboot before relying on scheduled work. Keep FileVault enabled. For the i9 server, plan for local unlock and VM startup after a host reboot.

## C · External Linux as a separate experiment

Only use this branch if willing to reboot that Mac out of macOS. Back up first. On a verified Intel model, hold Option at startup and try a Debian live USB. Test Ethernet, thermals, display, disk detection and a restart. Broadcom Wi-Fi support varies by chipset. Wired Ethernet simplifies diagnosis. For a permanent external installation, identify the destination SSD by size, model and serial locally. Put its OS and EFI partition on the external drive. If the installer would touch the internal drive, stop and keep the VM. On T2 models check model-specific Linux and boot requirements before changing anything. The same K3s guest instructions apply to a proven Linux host. Never run a duplicated node identity alongside its original VM.
