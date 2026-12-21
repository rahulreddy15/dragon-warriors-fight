// Developer-only fixtures. No Node installation is required on the Macs.
const fs = require('node:fs')
const vm = require('node:vm')
const test = require('node:test')
const assert = require('node:assert/strict')
const shell = fs.readFileSync(__dirname + '/mac-inventory.sh', 'utf8').replace(/\r\n/g, '\n')
const js = shell.split("<<'JXA'\n")[1].split('\nJXA\n')[0]
const app = {}
const context = {Application: {currentApplication: () => app}}
vm.runInNewContext(js, context)

function fixture(overrides = {}, node = 'dragon-warrior-1') {
    const profile = {
        SPHardwareDataType: [{machine_name: 'MacBook Pro', serial_number: 'NEVER-SAVE', platform_UUID: 'PRIVATE-UUID'}],
        SPDisplaysDataType: [{sppci_model: 'Intel UHD Graphics 630', spdisplays_vram_shared: '1536 MB',
                              spdisplays_ndrvs: [{_name: 'Private display', serial: 'NEVER-SAVE'}]},
                             {sppci_model: 'AMD Radeon Pro 5500M', spdisplays_vram: '4 GB'}],
        SPMemoryDataType: [{_items: [{dimm_size: '8 GB', dimm_speed: '2667 MHz', dimm_serial: 'NEVER-SAVE'}]}],
        SPPowerDataType: [{sppower_battery_health_info: {sppower_battery_cycle_count: 209, sppower_battery_health: 'Normal'}}]
    }
    const base = {
        'sw_vers -productVersion': '15.6.1', 'sw_vers -buildVersion': '24G90',
        'uname -m': 'x86_64', 'uname -r': '24.6.0', 'sysctl -n hw.model': 'MacBookPro16,1',
        'sysctl -n hw.memsize': '17179869184', 'sysctl -n hw.physicalcpu': '8',
        'sysctl -n hw.logicalcpu': '16', 'sysctl -n kern.hv_support': '1',
        'sysctl -n machdep.cpu.brand_string': 'Intel(R) Core(TM) i9-9880H CPU @ 2.30GHz',
        'sysctl -n machdep.cpu.features': 'VMX AES', 'sysctl -n machdep.cpu.leaf7_features': 'AVX2 FMA',
        'SPHardwareDataType SPDisplaysDataType SPMemoryDataType SPPowerDataType': JSON.stringify(profile),
        'SPiBridgeDataType': '{"SPiBridgeDataType":[{"ibridge_model_name":"Apple T2 Security Chip"}]}',
        'df -kP "$HOME"': '/dev/disk1s2 524288000 104857600 419430400 20% /Users/PrivatePerson',
        'diskutil info /': 'Volume Name: SecretDisk\rSolid State: Yes\rProtocol: PCI-Express',
        'pmset -g custom': 'Battery Power:\r sleep 5\rAC Power:\r sleep 0\r displaysleep 10',
        'pmset -g batt': "Now drawing from 'AC Power'\r -InternalBattery-0 id=9876543 91%",
        'route -n get default': 'gateway: 192.168.1.1\rinterface: en0',
        'networksetup -listallhardwareports': 'Hardware Port: Wi-Fi\rDevice: en0\rEthernet Address: 00:11:22:33:44:55',
        'ifconfig en0': 'en0: flags=XYZ mtu 1500\rinet 192.168.1.50\rstatus: active',
        'netstat -rn -f inet': 'Destination Gateway Flags Netif\rdefault 192.168.1.1 UGSc en0\r192.168.1 link#8 U en0'
    }
    const all = {...base, ...overrides}
    app.doShellScript = command => {
        assert.ok(!command.includes('sudo '))
        if (command.includes('UTM.app/')) return command.includes('ShortVersion') ? '5.0.9' :
            command.includes('BundleVersion') ? '120' : 'yes'
        for (const k of Object.keys(all)) if (command.endsWith('/' + k) || command.endsWith(' ' + k)) return all[k]
        throw Error('not available /Users/PrivatePerson')
    }
    return JSON.parse(context.run([node]))
}
test('Sequoia i9 reports the resources and separates private metadata', () => {
    const r = fixture()
    assert.equal(r.os.macos, '15.6.1')
    assert.equal(r.hardware.cpu.physical_cores, 8)
    assert.match(r.hardware.cpu.model, /i9/)
    assert.equal(r.hardware.ram_gib, 16)
    assert.equal(r.hardware.t2, true)
    assert.equal(r.hardware.memory_modules[0].speed, '2667 MHz')
    assert.equal(r.hardware.gpus.length, 2)
    assert.equal(r.storage.home_free_gib, 400)
    assert.equal(r.power.battery_cycles, 209)
    assert.equal(r.power.ac_sleep_minutes, 0)
    assert.equal(r.network.ports[0].type, 'wifi')
    assert.equal(r.software.utm.version, '5.0.9')
    assert.deepEqual(r.review, [])
    assert.doesNotMatch(JSON.stringify(r), /NEVER-SAVE|PRIVATE-UUID|Private|SecretDisk|192\.168|00:11:22|9876543|\/Users\//)
})
test('Big Sur, unavailable optional data and low disk', () => {
    const r = fixture({'sw_vers -productVersion': '11.7.10', 'sysctl -n hw.model': 'MacBookPro11,3',
        'SPHardwareDataType SPDisplaysDataType SPMemoryDataType SPPowerDataType': 'invalid',
        'df -kP "$HOME"': 'disk 104857600 94371840 10485760 90% /', 'sysctl -n kern.hv_support': '0',
        'pmset -g custom': 'AC Power:\r sleep 15'}, 'dragon-warrior-3')
    assert.equal(r.os.macos, '11.7.10')
    assert.equal(r.hardware.hypervisor_supported, false)
    assert.equal(r.power.battery_cycles, null)
    assert.equal(r.storage.home_free_gib, 10)
    assert.ok(r.review.includes('check_ac_sleep') && r.review.includes('verify_hypervisor_support'))
    assert.ok(r.review.some(reason => reason.includes('space')))
})
test('IPv4 overlaps include VPN supernets and specific routes', () => {
    for (const [route, a, b] of [['10/8',true,true],['10.42/16',true,false],['10.43.6.7',false,true],
        ['10.44/16',false,false],['10.42/15',true,true],['default',false,false]]) {
        const n = fixture({'netstat -rn -f inet':'Destination Gateway Flags Netif\r' + route + ' link#3 U en0'}).network
        assert.deepEqual([n.route_overlaps_10_42_16, n.route_overlaps_10_43_16], [a,b])
    }
    assert.equal(fixture({'netstat -rn -f inet':''}).network.route_overlaps_10_43_16, null)
})
test('missing essentials and invalid names fail closed', () => {
    for (const id of ['dragon-warrior-0','dragon-warrior-04','host','dragon-warrior-1/../../x'])
        assert.throws(() => fixture({}, id), /Invalid node/)
    assert.throws(() => fixture({'sysctl -n hw.model': ''}), /Missing macOS/)
})
test('reports Apple silicon correctly even through Rosetta', () => {
    const r = fixture({'sysctl -n hw.optional.arm64':'1','sysctl -n sysctl.proc_translated':'1'})
    assert.equal(r.os.architecture, 'arm64')
    assert.equal(r.os.rosetta_process, true)
    assert.ok(r.review.includes('choose_native_guest_architecture'))
})
