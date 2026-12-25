# 2 · Network design and failure isolation

## Start on your existing home Wi-Fi

Use the [two-i7 checklist](00-first-contact.md) to test native SSH first. Keep the M5 on the trusted home SSID. Guest networks, client isolation and filtered local multicast can block discovery even while Internet access works. No switch is required for this first stage.

**Run two tests in parallel.** Both i7s can run direct SSH scripts. Separately boot one Debian guest and try UTM Bridged on Wi-Fi. If it gets an independent LAN lease, confirm the M5 and another host can reach its TCP 22. Repeat with a second guest. Test guest-to-guest communication in both directions and again after host sleep and wake. UTM explicitly warns that Wi-Fi bridging can require extra configuration. If bridging fails, retain native SSH on the affected Macs and use Shared Network to test the i9 server independently. Never assume two NAT guests behind different Macs can route to each other.

**Measure before buying hardware.** While both guests are awake, run `ping -c 100 OTHER_GUEST_IP` from each guest, then the iperf3 tests below. Compare an idle trial with a busy household trial and an actual video transfer. Look for repeated packet loss, stalls, failed SSH sessions, missing leases or Kubernetes Ready/NotReady changes. Time the input plus output copy. If copying takes more time than the compute saved, stage files closer to workers or change the link. A 10 GB input at 100 Mb/s takes at least 800 seconds, about 13 minutes 20 seconds. Several simultaneous Wi-Fi transfers share airtime. Start with one transfer at a time. CPU-heavy small inputs are excellent first tests.

### Ethernet upgrade if it helps

Use the existing router's spare LAN sockets first. If there are too few, connect **one LAN port** on the router to one port on an unmanaged gigabit switch. Connect Ethernet on each Intel Mac to its own switch port. No second router, DHCP server or WAN port is required. The router continues providing DHCP and routing. The switch forwards local Ethernet traffic. Keep the M5 (and optional secondary controller) on Wi-Fi. A five-port switch fits four Intel Macs and one router link exactly. Eight ports leave room for a NAS or a wired controller. Verify the physical ports and macOS-compatible Ethernet adapters before buying anything.

If only one cable is practical, wire the i9 server first. When the traffic is dominated by video, prioritize the source storage and its busiest worker next. Wi-Fi on the controller can still limit uploads. On each wired Mac change the UTM bridge to Ethernet explicitly, inspect the new guest lease and preserve or update the DHCP reservation and config before starting K3s. Keep untrusted clients on a separate network. Do not run two cables from the same switch back to the router.

[UTM bridge and shared modes](https://docs.getutm.app/settings-qemu/devices/network/network/) / [Cisco switching and routing](https://www.cisco.com/site/us/en/learn/topics/small-business/network-switch-vs-router.html) / [Wireless airtime](https://documentation.meraki.com/Wireless/Design_and_Configure/Architecture_and_Best_Practices/Wireless_Throughput_Calculations_and_Limitations) / [iperf3](https://software.es.net/iperf/invoking.html)

## Address plan

These addresses are examples. Adapt them to your router. Each UTM bridged guest gets a lease distinct from its physical Mac. Reserve the IP against the **guest's** virtual MAC address. A reservation against the physical Mac will not stabilize the VM.

| Purpose | Example | Used by |
|---|---|---|
| Router and resolver | 192.168.50.1/24 | Guests obtain gateway and DNS by DHCP |
| M5 Pro (and optional secondary controller) | .10 / .11 | Consoles, separate SSH keys |
| Physical Mac SSH names | .31 / .32 / .33 / .34 | `dragon-warrior-3`, `dragon-warrior-4`, `dragon-warrior-1`, optional `dragon-warrior-2` respectively |
| K3s server `dragon-warrior-1` | .41 | `vm-dragon-warrior-1` and `lab-admin` use the operator account. `lab-api` uses the submit account |
| K3s agents | .42 / .43 / .44 | `vm-dragon-warrior-3`, `vm-dragon-warrior-4` and optional `vm-dragon-warrior-2` respectively |
| Pod range | 10.42.0.0/16 | Internal overlay addresses |
| Service range | 10.43.0.0/16 | Virtual service IPs, including 10.43.0.10 for DNS |

Check the actual subnet, VPN routes, Docker networks and work VPN ranges before installing. On a Mac use `netstat -rn -f inet` and `route -n get 192.168.50.41`. In each Linux guest use `ip -br -4 addr`, `ip -4 route` and `ip route get 192.168.50.41` from a worker. Check for broad routes such as 10.0.0.0/8. Pick disjoint private ranges if necessary. Change `cluster-cidr`, `service-cidr` and `cluster-dns` together before first boot. Keep the DNS address inside the service range. Use numeric addresses or your router's local DNS, avoiding reliance on multicast .local across networks.

## Follow one request

1. The M5 client sends a Job as JSON through SSH to the server. The server calls its own API on loopback over TLS with a restricted credential. The client can disconnect after the API accepts the Job. The same applies to any secondary controller.
2. The Job controller creates pods. The scheduler picks eligible nodes, considering requested CPU, memory, storage, labels and spread. The selected node's kubelet tells containerd to pull an image. Its host network needs DNS and HTTPS access to the registry even if the pod has no general internet egress.
3. From a pod, `echo.maclab.svc.cluster.local` resolves via CoreDNS to a virtual ClusterIP. Service routing picks a ready endpoint. With a remote endpoint, Flannel wraps the packet inside UDP between the two guest IPs. A node can be Ready while that UDP path is broken.
4. The echo response goes back over the pod network. The M5 only sees a loopback URL when `./lab view` runs. The SSH tunnel carries traffic to the server's local `kubectl port-forward`. This diagnostic path can work even when cross-node service traffic is broken, so verify both.

## Traffic policy for the starter

Allow established replies. Limit by exact sources and destinations. A host firewall may also need forwarding rules for pod bridges, the chosen CNI interface and service routing. A consumer router's WAN firewall cannot isolate clients on the same switch. Check guest firewall rules, macOS firewall prompts, VLAN rules and any router ACLs separately. Keep the router's inbound forwarding table empty for the cluster.

| Source → destination | Protocol and port | When to allow |
|---|---|---|
| Authorized console → each selected guest or native Mac | TCP 22 | SSH, SCP, administrative access and the service tunnel |
| All Linux nodes → K3s server | TCP 6443 | Registration and API. No console access needed with this launcher |
| Linux nodes ↔ Linux nodes | UDP 8472 | Default VXLAN, only trusted peers. No encryption in this overlay |
| Linux nodes ↔ Linux nodes | TCP 10250 | Kubelet metrics with the included metrics server |
| Linux nodes ↔ Linux nodes | UDP 51820 for IPv4 | Only with `wireguard-native` in place of VXLAN. IPv6 mode also uses 51821 |
| Each guest → trusted infrastructure | DNS UDP/TCP 53, NTP UDP 123, HTTPS TCP 443 | Names, clocks, installs, registries. Debian mirrors configured with HTTP also need TCP 80 |
| Test peer → temporary iperf3 listener | TCP 5201 | Only while measuring, remove any temporary rule afterwards |

No internet-facing API, overlay port, dashboard or kubelet. No need for 2379–2380 with the SQLite server. There is no NFS, NodePort, public ingress or load balancer in this pilot. Block UDP 8472 from untrusted sources because it can admit traffic into the cluster. On a network where you need encrypted pod transit, choose `wireguard-native` on the server before installing and verify kernel WireGuard support on **every** guest with `sudo modprobe wireguard`. Do not mix backends on different servers. The alternative `host-gw` requires direct layer-2 connectivity between nodes. Measure before changing a working network.

The included policies restrict pod traffic in `maclab` to CoreDNS and the echo service, including return traffic. Host traffic, traffic between a pod and its own node, SSH, storage mounts and image pulls have different controls. DNS remains an allowed channel. Use trusted workloads. Policy support depends on keeping K3s's policy controller enabled. Confirm `sudo k3s kubectl -n kube-system get pods -l k8s-app=kube-dns` returns CoreDNS before relying on this rule.

## Prove each layer

| Check | Expected outcome | If it fails |
|---|---|---|
| Guest `ip -br -4 addr` and `ip route` | A unique LAN IP and route via the chosen guest NIC | Check UTM bridge, DHCP pool and guest MAC. Match `flannel-iface` to the real guest NIC |
| M5 `ssh vm-dragon-warrior-1 hostname` and `ssh vm-dragon-warrior-3 hostname` | `vm-dragon-warrior-1` and `vm-dragon-warrior-3` | Verify keys, routes, SSH service, isolation and firewall |
| Guest `getent hosts registry-1.docker.io` and `timedatectl` | Name resolves and clock is synchronized | Repair guest DNS or time before debugging TLS |
| Worker `nc -vz -w 4 192.168.50.41 6443` after server install | Connection succeeds | Check the server IP, `systemctl status k3s` and allowed sources |
| Server `sudo k3s kubectl get nodes -o wide` | Distinct Ready nodes with guest IPs | Look for duplicated clones, bad token, stale NIC, swap or wrong version |
| Server `sudo k3s kubectl top nodes` | Metrics after startup | Wait for collection, check 10250 and metrics-server logs |
| M5 `./lab view` | Browser at 127.0.0.1:18080 prints a node name | Check Deployment readiness, RBAC and local port conflicts |
| Different-node `examples/network.py` | Reports different node names and 256 KiB received | Check overlay port, MTU, DNS, policies and Service endpoints |

### Throughput and MTU

Run `iperf3 -s -1` on the server guest and `iperf3 -c 192.168.50.41 -t 10` on a worker. Restart the one-shot listener and repeat with `-R`. Test concurrent transfers later. These are guest-to-guest tests. Also time an actual source upload from the M5 and result download. A decimal 10 GB file takes at least 80 seconds at 1 Gb/s and about 100 seconds at 800 Mb/s, before output and processing. Two simultaneous transfers can saturate a single uplink.

For a 1500-byte IPv4 LAN, try `ping -c 3 -M do -s 1472 192.168.50.41` from the worker. This probes an ICMP path with 28 bytes of IP and ICMP header overhead. ICMP may be filtered. Compare `ip link show` on the guest NIC, `flannel.1` and `cni0`. VXLAN over ordinary IPv4 consumes about 50 extra bytes, so a pod MTU around 1450 is typical on a 1500-byte underlay. Do not force this value across a VPN. If tiny calls succeed and the 256 KiB check stalls, inspect path MTU and forwarding before blaming the application. A UDP port probe alone cannot validate the overlay.

### Cross-node test

Run the service on the first VM before adding a worker. On the server check `sudo k3s kubectl -n maclab get pods -l app=echo -o wide`. Pick a **different** Ready node. If echo runs on `dragon-warrior-1`, use `--pool worker` to test from `dragon-warrior-3` or another worker. If echo moved onto a worker, label the server with `sudo k3s kubectl label node dragon-warrior-1 maclab.pool=testpeer` and use `--pool testpeer`. Choose a pool that excludes the echo node.

```sh
./lab submit examples/network.py --pool worker
./lab status
./lab logs py-0123456789ab
```

Use the returned name. A same-node run deliberately fails. For a timeout compare `sudo k3s kubectl -n maclab get endpointslices` with `sudo k3s kubectl -n maclab get networkpolicy` and examine `sudo journalctl -u k3s-agent -n 80` on the worker. Keep logs and addresses private.

## Alternate routes when bridging fails

| Situation | Low-risk next experiment |
|---|---|
| Wi-Fi bridge never gets a lease | Switch UTM's bridge explicitly to Ethernet. Keep native SSH jobs on Wi-Fi if necessary |
| Only one host is available or DHCP is blocked | UTM Shared Network works for an isolated one-node pilot from the Mac host. Run `sudo k3s kubectl` in the VM console. For M5 access via the host use the ProxyJump example below |
| Different guests behind separate NATs have identical IPs | Do not join by those addresses. Give each a routable bridge, or test a private VPN inside each guest separately |
| No inbound reachability between hosts | Optional Tailscale in Debian guests, with the M5 as a client. Test node-to-node connectivity first, and keep working SSH access until the proof passes |
| A guest cannot run reliably | Use that Mac as a native SSH worker, leaving the working K3s cluster alone |

With shared networking first verify the **physical Mac** can SSH to its guest. If yes, add `ProxyJump dragon-warrior-1` to the M5's `Host vm-dragon-warrior-1 lab-admin` and `Host lab-api` blocks, replacing their HostName with that guest's actual address. Use the current guest IP and NIC in the single-server configuration. The jump needs Remote Login on the host and TCP forwarding permission. It carries SSH only. Forwarding 6443 over SSH alone will not carry cross-node VXLAN or provide unique peer addresses.

[Tailscale's Debian 13 packages](https://pkgs.tailscale.com/stable/#debian-trixie) are an optional third-party route. Use an account only if acceptable. Install inside the current Linux guests to avoid an old native Big Sur VPN dependency. Establish a private ACL for just the nodes and consoles. Use `tailscale ip -4`, `tailscale ping` and `tailscale status` and compare direct versus relayed paths. The default tailnet may be broader than desired. A simple use is single-VM access over SSH by tailnet address. Multinode [K3s Tailscale integration](https://docs.k3s.io/networking/distributed-multicloud) is documented as experimental and needs route approval, authentication and separate MTU testing. Treat it as a fresh pilot with its own configuration. Keep the working configuration intact until it passes. Do not blindly layer multiple encrypted overlays or expose any WAN ports.
