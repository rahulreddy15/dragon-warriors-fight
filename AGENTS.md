# Repository directives

## Git workflow

- Push directly to `main` unless there is an explicit reason not to.

## Public-repo hygiene

This repository is public. Never commit:

- `private/` or `runs/`
- real LAN IPs (the `192.168.50.x` values in templates are examples)
- SSH keys, passwords, kubeconfigs or tokens
- VM images or media files

Keep edited node settings under `private/` and local aliases in `~/.ssh/config`. Review inventory JSON before committing it.

## Cluster architecture and node naming

- `dragon-warrior-1` to `dragon-warrior-4` name the battery/UPS-backed physical Macs and their K3s nodes. Keep the same number for both.
- `vm-dragon-warrior-1` to `vm-dragon-warrior-4` are the Debian 13 amd64 guests (Linux hostname and guest SSH alias). The K3s `node-name` has no `vm-` prefix.
- `ronin-<N>` (starting with `ronin-1`) names grid-powered bare-metal Linux side agents (such as GPU desktop PCs without UPS). They carry `maclab.pool=gpu`, `maclab.power=grid`, and taint `maclab.power=grid:NoSchedule` so power cuts never disrupt core cluster services.
- macOS stays on all four Macs. K3s runs inside the Mac guests and bare-metal on `ronin-*` side agents. `dragon-warrior-1` is the server. Dragons 3 and 4 are workers and Dragon 2 is optional.
- The M5 Pro is the primary controller and stays outside the node pool.
- Tooling is macOS/Linux-first. See the [repository layout](README.md#repository-layout).

## Verification

Run all offline checks from the repository root:

```sh
./scripts/test.sh
```
