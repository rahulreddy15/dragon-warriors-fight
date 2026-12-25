# First contact · two i7 Macs on Wi-Fi

**Install nothing for this step.** The two i7s need macOS Remote Login. The M5 Pro uses Terminal, SSH and Bonjour, which are already included. No Docker, UTM, Kubernetes, Tailscale, Homebrew or Python is needed to check visibility. The i9s can be off.

## On each i7

1. Connect to the same trusted home network as the M5 Pro. Avoid the guest SSID. Keep the lid open and the Mac awake on battery or AC. On a mid-2015 15-inch Retina MacBook Pro, check [Apple's recall](https://support.apple.com/en-asia/15-inch-macbook-pro-battery-recall) before sustained use.
2. In Big Sur open **Apple menu → System Preferences → Sharing**. Unlock if required. Set Computer Name to `dragon-warrior-3` on the first machine and `dragon-warrior-4` on the second. Click **Edit** under Computer Name if needed and confirm the local hostname shown ends in `dragon-warrior-3.local` or `dragon-warrior-4.local`. Enter only the short name before the suffix. On later systems use **System Settings → General → Sharing** for the local hostname.
3. For the first login you can use an existing account. Run `whoami` in Terminal on that i7 to get its short username. The actual local user may be `dragon-warrior-N` or `batch`, so use what `whoami` reports. For regular jobs create a **Standard** user called `batch` under System Preferences → Users & Groups. Give it a unique strong password.
4. Back under **Sharing**, select **Remote Login** and **Only these users**. Click **+** and allow the chosen account. Leave full disk access unchecked. File Sharing, Screen Sharing, Remote Management and router forwarding are unnecessary. Remote Login enables TCP 22. If corporate or device management restricts it, use an approved network or account.
5. Record the actual IPv4 address under System Preferences → Network → Wi-Fi → Advanced → TCP/IP. Leave DHCP enabled. The checks below use the network name first and the address as a fallback.
6. In Terminal on each i7, check the name and display the public SSH server key fingerprint. Use an admin account for the sudo command if needed.

```sh
scutil --get LocalHostName
sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

Keep the two fingerprints separate. For a short attended trial run `caffeinate -i -t 3600` in another Terminal on each i7 and keep the lid open.

## On the M5 Pro

Open **Terminal**. If prompted, allow local network access. Test the two names individually.

```sh
nc -vz -G 5 dragon-warrior-3.local 22
nc -vz -G 5 dragon-warrior-4.local 22
```

Look for `succeeded` on both. This verifies name resolution and TCP reachability. A successful login also verifies that the account is allowed. Substitute the exact account names, such as `dragon-warrior-N`, if you are not using `batch`.

```sh
ssh -o HostKeyAlgorithms=ssh-ed25519 batch@dragon-warrior-3.local 'scutil --get LocalHostName; sw_vers -productVersion; sysctl hw.model machdep.cpu.brand_string hw.physicalcpu hw.memsize kern.hv_support'
ssh -o HostKeyAlgorithms=ssh-ed25519 batch@dragon-warrior-4.local 'scutil --get LocalHostName; sw_vers -productVersion; sysctl hw.model machdep.cpu.brand_string hw.physicalcpu hw.memsize kern.hv_support'
```

Match each SHA256 fingerprint to the value on the corresponding i7 before typing `yes`. Enter the **remote account's** password when prompted. No characters appear while typing. Each command should show the expected machine name, macOS version, CPU, memory and virtualization capability, then return to the M5 prompt. These commands omit serial numbers. Finder's Network view can be empty even when SSH works.

| Symptom | Next check |
|---|---|
| Name unknown | Use the actual address, for example `nc -vz -G 5 192.168.50.31 22`. If the IP works, check the displayed local hostname or use a DHCP reservation and an SSH alias. Bonjour uses local multicast |
| Timeout by IP too | Check wake state, Wi-Fi membership, guest/client isolation, firewall permission for Remote Login and any VPN blocking local traffic. On the M5 check Privacy & Security → Local Network if Terminal is listed. Keep the firewall enabled |
| Connection refused | Confirm the IP belongs to the correct machine and Remote Login is enabled |
| Permission denied | Confirm the short username, remote password and Only these users list |
| Fingerprint mismatch | Stop. Inspect the host key locally. A recycled IP or duplicate name could point to another machine |

## Optional key setup after both logins succeed

On the M5 run `mkdir -p ~/.ssh && chmod 700 ~/.ssh`. If `~/.ssh/maclab_ed25519` does not exist, create a new passphrase-protected key. Keep the private key on the M5.

```sh
ssh-keygen -t ed25519 -f ~/.ssh/maclab_ed25519 -C m5-batch
ssh-add ~/.ssh/maclab_ed25519
```

Append the public key to each verified account once. Skip key creation if you already have that file.

```sh
cat ~/.ssh/maclab_ed25519.pub | ssh batch@dragon-warrior-3.local 'umask 077; mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys'
cat ~/.ssh/maclab_ed25519.pub | ssh batch@dragon-warrior-4.local 'umask 077; mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys'
```

Merge the `dragon-warrior-3`, `dragon-warrior-4` and matching shared identity blocks from [config/ssh-config.example](../config/ssh-config.example) into `~/.ssh/config`. The template uses `User batch`. Change it to the `whoami` result, such as `dragon-warrior-N`, if that differs. Test `ssh -o BatchMode=yes dragon-warrior-3 hostname` and repeat for `dragon-warrior-4`. After installing Python on the M5, `./lab probe dragon-warrior-3 dragon-warrior-4` gets both reports together. This probe does not need Python on either i7.

[Apple local hostname help](https://support.apple.com/guide/mac-help/mchlp2322/mac) · [Apple Remote Login](https://support.apple.com/guide/mac-help/mchlp1066/mac) · [Local network privacy](https://support.apple.com/guide/mac-help/mchla4f49138/mac) · [Mac nc manual](https://manp.gs/mac/1/nc)
