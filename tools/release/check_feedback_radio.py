"""Model-gated RTL8821CS experiment. Hardware tests remain necessary on every board."""
import re
import xml.etree.ElementTree as ET

import check_feedback_bt as bt
import check_feedback_radio_kernel as kernel
from feedback_additions import CompiledPolicy
from feedback_android import SDK, run
from feedback_review import regular, require

MODELS = ('rg35xxplus', 'rg35xxh', 'rg35xxsp', 'rg35xxpro', 'rg40xxh', 'rg40xxv',
          'rg34xx', 'rg34xxsp', 'rgcubexx', 'rgsp')
EXCLUDED = {'rg35xx_2025', 'rg28xx'}
SKU = 'roc_rtl8821cs'
BOOT_RC = '/system/etc/init/roc-h700-bluetooth.rc'
FEATURES = bt.FEATURES.replace(bt.SKU, SKU)
MANIFEST = bt.MANIFEST.replace(bt.SKU, SKU)
PINS = {part: {k.replace(bt.SKU, SKU): v for k, v in pins.items() if k != bt.BOOT_RC}
        for part, pins in bt.PINS.items()}
PINS['system'][BOOT_RC] = '4b2dc747a6a09623bffc0aea20ce769e4f7b6af5c32f2255ffe526186a3aa3c5'
PINS['vendor'][bt.HAL_RC] = '2b0efd4447507ac0fd94f73336d88dce90fbb16a740d84c6758ab3cfa6a2066c'
PINS['vendor'][bt.ADAPTER] = '5a83986cdd2c65c875cdb70d72430a81a43bd82d8e28a9e37b654e51c78c04cc'
DIRS = {part: [d.replace(bt.SKU, SKU) for d in dirs] for part, dirs in bt.DIRS.items()}


def gates(boot, service, features, manifest):
    def lines(data):
        return [s.strip() for s in data.decode().splitlines() if s.strip() and not s.strip().startswith('#')]

    require(set(bt.MODEL_PROFILE) == set(MODELS) | EXCLUDED and not EXCLUDED.intersection(MODELS)
            and len(set(MODELS)) == len(MODELS) == 10, 'Revisit model matrix')
    first, second = [], ['service vendor.bluetooth-1-0 /vendor'+bt.HAL, 'class hal', 'disabled', 'oneshot',
                         'capabilities BLOCK_SUSPEND NET_ADMIN SYS_NICE', 'user bluetooth', 'group bluetooth',
                         'writepid /dev/stune/foreground/tasks']
    for name in MODELS:
        selector = ' && property:ro.boot.roc_model='+name
        first.extend(['on early-init'+selector, 'setprop ro.boot.product.hardware.sku '+SKU,
                      'setprop ro.bt.bdaddr_path /sys/class/addr_mgt/addr_bt'])
        second.extend(['on boot'+selector+' && property:ro.boot.product.hardware.sku='+SKU,
                       'chown bluetooth bluetooth /dev/ttyS1', 'chmod 0660 /dev/ttyS1',
                       'start vendor.bluetooth-1-0'])
    require(lines(boot) == first and lines(service) == second, 'Unexpected model gate or UART access')
    bt.check_declarations(features, manifest)


def validate(configs, base_vintf):
    files = [regular(configs[k]) for k in (BOOT_RC, bt.HAL_RC, FEATURES, MANIFEST)]
    bt.check_vintf(files[0], files[1], files[3], base_vintf)
    values = [p.read_bytes() for p in files]
    gates(*values)
    mutants = [(0, b'rg35xxplus', b'rg35xx_2025'), (0, b'rg35xxsp', b'rg28xx'),
               (1, b'disabled', b''), (1, b'oneshot', b''), (1, b'rg35xxsp', b'rgsp'),
               (1, b' && property:ro.boot.product.hardware.sku=roc_rtl8821cs', b''),
               (1, b'0660', b'0666'), (1, b'ttyS1', b'ttyS0'), (1, b'rg35xxplus', b'*'),
               (2, b'bluetooth_le', b'wifi'), (3, b'hwbinder', b'passthrough')]
    for i, old, new in mutants:
        changed = values.copy()
        changed[i] = changed[i].replace(old, new, 1)
        try:
            gates(*changed)
        except (ValueError, AssertionError, RuntimeError):
            continue
        raise ValueError('Accepted unsafe radio configuration '+old.decode())
    return dict(eligible=list(MODELS), excluded=sorted(EXCLUDED), negative_cases=len(mutants),
                init_scripts=2, manifests_merged=True)


LAYOUT = bt.Layout(BOOT_RC, PINS, DIRS, {
    BOOT_RC: bt.CONFIG/'roc-h700-bluetooth.rc', bt.HAL_RC: bt.CONFIG/'roc-h700-service.rc',
    FEATURES: bt.PLUS.configs[bt.FEATURES], MANIFEST: bt.PLUS.configs[bt.MANIFEST]}, validate, 'radio')


def check_profiles(system, vendor):
    apk = system/bt.APK
    profiles = ['a2dp', 'avrcp_target', 'gatt', 'hid_host']
    res = run(SDK/'bin/aapt', 'dump', '--values', 'resources', apk, capture=True)
    for name in profiles:
        require(re.search(r'(?m)^\s*resource \S+ com\.android\.bluetooth:bool/profile_supported_'+name+
                          r': t=0x12 d=0xffffffff\b', res), 'Disabled radio profile '+name)
    info = run(SDK/'bin/aapt', 'dump', 'xmltree', apk, 'AndroidManifest.xml', capture=True)
    for item in ('BLUETOOTH_STACK', 'BLUETOOTH_PRIVILEGED', 'HidHostService', 'A2dpService', 'GattService'):
        require(item in info, 'Missing Bluetooth manifest entry '+item)
    platform = ET.parse(system/'system/etc/permissions/platform.xml')
    require(platform.find(".//permission[@name='android.permission.BLUETOOTH_STACK']/group[@gid='uhid']")
            is not None and re.search(rb'(?m)^/dev/uhid\s+0660\s+uhid\s+uhid\s*$',
                                      (system/'ueventd.rc').read_bytes()), 'UHID access missing')
    for path in ('libbluetooth.so', 'hw/audio.a2dp.default.so'):
        data = (system/'system/lib64'/path).read_bytes()
        require(all(s in data for s in (b'.a2dp_ctrl', b'.a2dp_data')), 'A2DP socket mismatch')
        if path == 'libbluetooth.so':
            require(b'Using legacy HAL' in data, 'Missing software A2DP fallback')
    require((vendor/'ueventd.rc').read_bytes().splitlines().count(kernel.RF_RULE.rstrip()) == 1,
            'Wrong rfkill permission rule')
    return profiles


def extra_access(system, vendor):
    context = (system/'system/etc/selinux/plat_property_contexts').read_text().splitlines()
    for prop, label in [('ro.boot.product.hardware.sku', 'exported_default_prop'),
                        ('ro.bt.bdaddr_path', 'exported_bluetooth_prop')]:
        require(any(row.split() == [prop, 'u:object_r:'+label+':s0', 'exact', 'string'] for row in context),
                'Unexpected property context '+prop)
    db = CompiledPolicy(vendor/bt.POLICY[1:])
    hal = 'hal_bluetooth_default'
    queries = [('init', 'exported_default_prop', 'property_service', 'set'),
               ('vendor_init', 'exported_default_prop', 'file', 'read open map getattr'),
               ('system_server', 'exported_default_prop', 'file', 'read open map getattr'),
               ('hwservicemanager', 'exported_default_prop', 'file', 'read open map getattr'),
               (hal, hal, 'capability', 'net_admin sys_nice'), (hal, hal, 'capability2', 'block_suspend'),
               (hal, 'sysfs', 'dir', 'open read search getattr'), (hal, 'sysfs', 'lnk_file', 'read getattr'),
               ('bluetooth', 'uhid_device', 'chr_file', 'read write open ioctl getattr'),
               ('bluetooth', 'bluetooth_data_file', 'dir', 'read write open search add_name remove_name'),
               ('bluetooth', 'bluetooth_data_file', 'file', 'read write open create getattr'),
               ('ueventd', 'sysfs', 'file', 'setattr'), ('ueventd', 'sysfs_bluetooth_writable', 'file', 'setattr')]
    for q in queries:
        require(not db.missing(*q), 'Missing radio access '+str(q))
    return len(queries)


def prepare(work, system, vendor):
    return bt.prepare(work, system, vendor, LAYOUT)


def audit(system, vendor):
    report = bt.audit(system, vendor, LAYOUT)
    report.update(kernel=kernel.inspect(system.parent/'prefix.raw'), profiles=check_profiles(system, vendor),
                  additional_policy_checks=extra_access(system, vendor))
    return report
