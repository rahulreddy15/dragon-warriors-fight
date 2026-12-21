#!/bin/sh
# Run on the physical Mac. Uses only macOS tools and reports selected fields.
# sh mac-inventory.sh dragon-warrior-1 [--stdout]
set -eu
umask 077
PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PATH

usage() {
    echo "Usage: sh mac-inventory.sh dragon-warrior-<positive integer> [--stdout]" >&2
    exit 2
}
[ "$#" -eq 1 ] || { [ "$#" -eq 2 ] && [ "$2" = --stdout ]; } || usage
node=$1
case "$node" in
    dragon-warrior-[1-9]*) ;;
    *) usage ;;
esac
case "${node#dragon-warrior-}" in *[!0-9]*) usage ;; esac
[ "${#node}" -le 63 ] || usage
if [ "$(/usr/bin/uname -s)" != Darwin ]; then
    echo "Run this on macOS, outside the Linux guest." >&2
    exit 1
fi

# The quoted heredoc keeps shell expansion out of the collector.
collect() {
    /usr/bin/osascript -l JavaScript - "$node" <<'JXA'
function run(argv) {
    var app = Application.currentApplication()
    app.includeStandardAdditions = true
    function read(command) {
        try {
            var env = 'export PATH=/usr/bin:/bin:/usr/sbin:/sbin LANG=C LC_ALL=C SYSTEM_VERSION_COMPAT=0; '
            return app.doShellScript(env + command).replace(/\r\n?/g, '\n').trim()
        } catch (e) {
            // Never copy command failures, system logs or raw profiles into reports.
            return ''
        }
    }
    return JSON.stringify(inventory(argv[0], read), null, 2)
}

function inventory(node, read) {
    if (!/^dragon-warrior-[1-9][0-9]*$/.test(node) || node.length > 63)
        throw Error('Invalid node name')
    function num(v) {
        return /^\d+$/.test(String(v)) ? Number(v) : null
    }
    function flag(v) {
        return v === '1' ? true : v === '0' ? false : null
    }
    function match(s, pattern) {
        var m = pattern.exec(s || '')
        return m ? m[1] : null
    }
    function version(v) {
        return match(v, /^(\d+(?:\.\d+){0,5}(?:[a-zA-Z]\d*)?)$/)
    }
    function label(v) {
        // Used only for hardware product descriptions, never for host or volume names.
        return match(v, /^([A-Za-z0-9][A-Za-z0-9 ().+@_,\/-]{0,110})$/)
    }
    function sys(k) { return read('/usr/sbin/sysctl -n ' + k) }
    function profile(types) {
        try {
            return JSON.parse(read('/usr/sbin/system_profiler -json -timeout 25 ' + types)) || {}
        } catch (e) { return {} }
    }
    function array(x) { return Array.isArray(x) ? x : [] }
    function descendants(obj, field) {
        var found = []
        if (obj && typeof obj === 'object') {
            if (Object.prototype.hasOwnProperty.call(obj, field)) found.push(obj[field])
            Object.keys(obj).forEach(function (k) {
                if (typeof obj[k] === 'object') found = found.concat(descendants(obj[k], field))
            })
        }
        return found
    }
    var macOS = version(read('/usr/bin/sw_vers -productVersion'))
    var model = match(sys('hw.model'), /^([A-Za-z]+[0-9]+,[0-9]+)$/)
    var memory = num(sys('hw.memsize'))
    var cores = num(sys('hw.physicalcpu'))
    var kernelArch = match(read('/usr/bin/uname -m'), /^(arm64|x86_64)$/)
    var arch = sys('hw.optional.arm64') === '1' ? 'arm64' : kernelArch
    if (!macOS || !model || !memory || !cores || !arch)
        throw Error('Missing macOS version, model, memory, core count or architecture. No report saved.')
    var hw = profile('SPHardwareDataType SPDisplaysDataType SPMemoryDataType SPPowerDataType')
    var hardware = array(hw.SPHardwareDataType)[0] || {}
    var t2 = profile('SPiBridgeDataType')
    var cpuFlags = (sys('machdep.cpu.features') + ' ' + sys('machdep.cpu.leaf7_features')).split(/\s+/)
    var brand = label(sys('machdep.cpu.brand_string')) || label(hardware.chip_type)
    var hv = flag(sys('kern.hv_support'))
    var graphics = array(hw.SPDisplaysDataType).map(function (g) {
        return {
            model: label(g.sppci_model || g._name),
            vram: label(g.spdisplays_vram || g.spdisplays_vram_shared),
            metal: label(g.spdisplays_metal || g.spdisplays_metal_version)
        }
    })
    var modules = []
    array(hw.SPMemoryDataType).forEach(function (bank) {
        array(bank._items).forEach(function (m) {
            if (m.dimm_size) modules.push({
                size: label(m.dimm_size), type: label(m.dimm_type), speed: label(m.dimm_speed)
            })
        })
    })
    // Only disk capacity, technology and protocol. Never save disk IDs or paths.
    var disk = read('/usr/sbin/diskutil info /')
    var df = read('/bin/df -kP "$HOME"').split('\n').pop()
    var sizes = /\s+(\d+)\s+\d+\s+(\d+)\s+\d+%/.exec(df)
    var free = sizes ? Math.floor(Number(sizes[2]) / 1048576) : null
    var batt = read('/usr/bin/pmset -g batt')
    var settings = read('/usr/bin/pmset -g custom')
    var ac = (settings.split(/AC Power:/)[1] || '').split(/(?:Battery|UPS) Power:/)[0]
    var power = hw.SPPowerDataType || []
    var sleep = num(match(ac, /^\s*sleep\s+(\d+)/m))
    var route = match(read('/sbin/route -n get default'), /interface:\s+((?:en|bridge|utun|ppp|lo|ipsec|vlan|bond)\d+)\s*$/m)
    var ports = []
    var portType = 'other'
    read('/usr/sbin/networksetup -listallhardwareports').split('\n').forEach(function (line) {
        if (/^Hardware Port:/.test(line)) {
            portType = /Wi-Fi|AirPort/i.test(line) ? 'wifi' : /Ethernet|LAN/i.test(line) ? 'ethernet' :
                /Thunderbolt/i.test(line) ? 'thunderbolt' : 'other'
        }
        var dev = match(line, /^Device:\s*((?:en|bridge|bond|vlan)\d+)\s*$/)
        if (!dev) return
        var info = read('/sbin/ifconfig ' + dev)
        ports.push({
            device: dev, type: portType, default_ipv4: dev === route,
            status: match(info, /status:\s*(active|inactive)\b/),
            mtu: num(match(info, /\bmtu (\d+)/)),
            ipv4_configured: info ? /\binet \d+\./.test(info) : null,
            ipv4_link_local: info ? /\binet 169\.254\./.test(info) : null,
            link: match(info, /\b(\d+base[A-Za-z0-9-]+)/)
        })
    })
    // Darwin netstat abbreviates prefixes, e.g. "10/8" and "10.42/16".
    var routes = read('/usr/sbin/netstat -rn -f inet')
    function conflict(second) {
        if (!/^Destination\s+/m.test(routes)) return null
        return routes.split('\n').some(function (line) {
            var parts = line.trim().split(/\s+/)[0].split('/')
            var octets = parts[0].split('.')
            if (!octets.every(function (o) { return num(o) !== null && Number(o) <= 255 })) return false
            var bits = parts.length === 2 ? num(parts[1]) : octets.length * 8
            if (!bits || bits > 32) return false
            var first16 = Number(octets[0]) * 256 + Number(octets[1] || 0)
            var shift = 16 - Math.min(16, bits)
            return (first16 >> shift) === ((10 * 256 + second) >> shift)
        })
    }
    function appInfo(name) {
        var file = '"/Applications/' + name + '.app/Contents/Info.plist"'
        var home = '"$HOME/Applications/' + name + '.app/Contents/Info.plist"'
        var choose = 'f=' + file + '; [ -f "$f" ] || f=' + home + '; '
        if (read(choose + '[ -f "$f" ] && echo yes') !== 'yes') return null
        function prop(key) {
            return version(read(choose + '/usr/libexec/PlistBuddy -c "Print :' + key + '" "$f"'))
        }
        return {version: prop('CFBundleShortVersionString'), build: prop('CFBundleVersion')}
    }
    function tool(name) {
        return read('PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin; command -v ' +
                    name + ' >/dev/null && echo yes') === 'yes'
    }
    var review = []
    if (arch !== 'x86_64') review.push('choose_native_guest_architecture')
    if (hv !== true) review.push('verify_hypervisor_support')
    if (memory < 12 * 1073741824) review.push('review_guest_memory')
    if (cores < 2) review.push('review_cpu_budget')
    if (free === null || free < 80) review.push('review_space_for_64_gib_guest_and_updates')
    if (sleep !== 0) review.push('check_ac_sleep')
    if (!route || !ports.some(function (p) {return p.default_ipv4 && p.ipv4_configured && !p.ipv4_link_local}))
        review.push('verify_lan_interface_or_vpn')
    if (conflict(42) !== false || conflict(43) !== false) review.push('review_k3s_network_ranges')
    if (!graphics.length) review.push('verify_gpu_locally')
    return {
        schema_version: 1, node: node, collected_utc: new Date().toISOString(),
        os: {macos: macOS, build: match(read('/usr/bin/sw_vers -buildVersion'), /^(\d+[A-Z]\d+[a-z]?)$/),
             darwin: version(read('/usr/bin/uname -r')), architecture: arch,
             rosetta_process: flag(sys('sysctl.proc_translated'))},
        hardware: {model: model, family: label(hardware.machine_name),
                   t2: Array.isArray(t2.SPiBridgeDataType) ?
                       /Apple T2/i.test(JSON.stringify(t2.SPiBridgeDataType)) : null,
                   cpu: {model: brand, physical_cores: cores, logical_cpus: num(sys('hw.logicalcpu')),
                         reported_hz: num(sys('hw.cpufrequency')), l2_bytes: num(sys('hw.l2cachesize')),
                         l3_bytes: num(sys('hw.l3cachesize')),
                         features: ['VMX','AVX1.0','AVX2','AVX512F','AES','FMA','SSE4.2'].filter(
                             function (x) {return cpuFlags.indexOf(x) >= 0})},
                   hypervisor_supported: hv, ram_bytes: memory, ram_gib: memory / 1073741824,
                   memory_modules: modules, gpus: graphics},
        storage: {home_total_gib: sizes ? Math.floor(Number(sizes[1]) / 1048576) : null,
                  home_free_gib: free, boot_ssd: match(disk, /Solid State:\s*(Yes|No)/),
                  boot_filesystem: match(disk, /File System Personality:\s*([A-Za-z0-9 +_-]+)/),
                  boot_protocol: match(disk, /Protocol:\s*([A-Za-z0-9 +_-]+)/)},
        power: {source: match(batt, /'(AC Power|Battery Power|UPS Power)'/),
                battery_percent: num(match(batt, /(\d+)%/)),
                battery_cycles: num(descendants(power, 'sppower_battery_cycle_count')[0]),
                battery_condition: label(descendants(power, 'sppower_battery_health')[0]),
                ac_sleep_minutes: sleep, ac_display_sleep_minutes: num(match(ac, /^\s*displaysleep\s+(\d+)/m)),
                ac_auto_restart: flag(match(ac, /^\s*autorestart\s+([01])/m))},
        network: {default_ipv4_device: route, ports: ports,
                  route_overlaps_10_42_16: conflict(42), route_overlaps_10_43_16: conflict(43)},
        software: {utm: appInfo('UTM'), virtualbox: appInfo('VirtualBox'),
                   fusion: appInfo('VMware Fusion'), parallels: appInfo('Parallels Desktop'),
                   developer_directory_configured: read('/usr/bin/xcode-select -p >/dev/null && echo yes') === 'yes',
                   third_party_python3: read('[ -x /usr/local/bin/python3 ] || [ -x /opt/homebrew/bin/python3 ] && echo yes') === 'yes',
                   avconvert: tool('avconvert'), ffmpeg: tool('ffmpeg'), ssh_client: tool('ssh'),
                   docker_cli: tool('docker'), kubectl: tool('kubectl')},
        review: review
    }
}
JXA
}

if [ "$#" -eq 2 ]; then
    collect
    exit
fi
[ ! -L inventory ] || { echo 'Expected a real inventory directory.' >&2; exit 1; }
mkdir -p inventory
dest="inventory/$node.json"
[ ! -d "$dest" ] && [ ! -L "$dest" ] || { echo "Refusing non-file destination." >&2; exit 1; }
tmp=$(/usr/bin/mktemp "inventory/.$node.XXXXXXXX")
trap 'rm -f "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
collect > "$tmp"
[ -s "$tmp" ] || { echo "Empty inventory." >&2; exit 1; }
mv -f "$tmp" "$dest"
echo "Saved $dest. Review it before sharing."
