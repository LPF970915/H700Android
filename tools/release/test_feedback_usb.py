"""Offline checks of the exact Android 10 ConfigFS rules shipped in ROC OS."""
from hashlib import sha256
from itertools import product
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
DEVICE = ROOT / 'android/h700-android10/device/roc/roc_os_release_candidate'
BOARD = DEVICE/'configs/h700-usb-configfs.rc'
CONFIGFS = ROOT/'build-support/public/overlay/system/core/rootdir/init.usb.configfs.rc'
DISPLAY = ROOT/'tools/boot_selector/twelve_model/roc-model-display.rc'
BASE_CONFIGFS = '1384154db54fe5a8b3fb62f9c8e9c6732c379066c941364c25d853ac55aa994b'
BASE_LEGACY = '4dde3aa1f087c79abdc960af50897a60ae794e742c6f1086e1c7a3d252eee2c6'
GADGET = '/config/usb_gadget/g1/'
PROFILES = {'adb': ('0x4ee7', ['ffs.adb']), 'mtp': ('0x4ee1', ['mtp.gs0']),
            'mtp,adb': ('0x4ee2', ['mtp.gs0', 'ffs.adb'])}


def check(value, why):
    if not value:
        raise ValueError(why)


def clean(path):
    data = path.read_bytes()
    check(b'\r' not in data and data.endswith(b'\n'), 'init source requires LF')
    return data.decode()


def check_config(board, config):
    # Android 10 loads the persisted setting before on boot. The platform
    # boot action restores sys.usb.config and defaults to the legacy backend.
    lines = [line.strip() for line in board.splitlines() if line.strip() and not line.startswith('#')]
    check(lines[0] == 'on post-fs-data' and lines[-2:] == ['on boot', 'setprop sys.usb.configfs 1']
          and lines.count('setprop sys.usb.configfs 1') == 1, 'ConfigFS backend order')
    check(not re.search(r'^\s*(?:start adbd|setprop (?:persist\.sys\.usb\.config|sys\.usb\.config) )',
                        board, re.M), 'Boot must not reset the user USB mode')
    for line in ['mkdir '+GADGET+'functions/ffs.adb', 'mkdir '+GADGET+'functions/mtp.gs0',
                 'write '+GADGET+'idVendor 0x18d1', 'write '+GADGET+'os_desc/use 1',
                 'write '+GADGET+'functions/mtp.gs0/os_desc/interface.MTP/compatible_id MTP',
                 'mount functionfs adb /dev/usb-ffs/adb uid=2000,gid=2000',
                 'setprop sys.usb.controller 5100000.udc-controller',
                 'chmod 0660 /dev/mtp_usb', 'chown root mtp /dev/mtp_usb',
                 'setprop service.adb.tcp.port -1', 'setprop persist.adb.tcp.port -1']:
        check(lines.count(line) == 1, 'Missing/repeated USB setup: '+line)
    check('idProduct' not in board, 'PID must be a property of the selected functions')
    blocks = [b.splitlines() for b in re.split(r'\n(?=on )', config) if b.startswith('on ')]
    def commands(mode, ready=False):
        expected = {'sys.usb.config':mode, 'sys.usb.configfs':'1'}
        if ready:
            expected['sys.usb.ffs.ready'] = '1'
        matches = []
        for head, *actions in blocks:
            trigger = dict(re.findall(r'property:([^= ]+)=([^ ]+)', head))
            if expected == trigger:
                matches.append([a.strip() for a in actions if a.strip()])
        check(len(matches) == 1, f'Ambiguous or missing trigger: {mode} {ready}')
        return matches[0]
    bind = 'write '+GADGET+'UDC ${sys.usb.controller}'
    state = 'setprop sys.usb.state ${sys.usb.config}'
    unbind = commands('none')
    check(unbind[0] == 'write '+GADGET+'UDC "none"' and unbind[-1] == state
          and 'stop adbd' in unbind and 'setprop sys.usb.ffs.ready 0' in unbind, 'Teardown order')
    for mode, (pid, functions) in PROFILES.items():
        with_adb = 'adb' in mode
        if with_adb:
            check(commands(mode) == ['start adbd'], 'ADB must wait for FunctionFS')
        switch = commands(mode, with_adb)
        check(switch[-3:] == ['write '+GADGET+'idProduct '+pid, bind, state], 'PID or UDC order')
        check(switch[1:-3] == [f'symlink {GADGET}functions/{fn} {GADGET}configs/b.1/f{i}'
                               for i, fn in enumerate(functions, 1)], 'USB interface order')
    # Run all ordered transitions including reconnect in the same mode.
    cases = 0
    for before, after in product(PROFILES, repeat=2):
        links = {}
        for mode in [before, 'none', after]:
            for action in commands(mode, 'adb' in mode):
                words = action.split()
                if words[0] == 'rm':
                    links.pop(words[1], None)
                if words[0] == 'symlink':
                    check(words[2] not in links, 'Function already linked')
                    links[words[2]] = words[1].split('/')[-1]
                if action == bind:
                    check(list(links.values()) == PROFILES[mode][1], 'Stale interface')
            if mode == 'none':
                check(not links, 'Teardown leaked a function')
        cases += 1
    # Only the three supported functions gain PIDs. Match all other bytes
    # (including unsupported modes and the adb stop action) to the BSP.
    restored = re.sub(r'^    write /config/usb_gadget/g1/idProduct 0x4ee[127]\n', '',
                      config[config.index('on property:'):], flags=re.M)
    check(sha256(restored.encode()).hexdigest() == BASE_CONFIGFS, 'Unexpected stock USB change')
    return cases


PREFERRED = 'preferred-apps/at4k-home.xml'
HOME_XML = DEVICE.parent/'rgsp/configs/at4k-home.xml'
GRANTS = 'permissions/privapp-permissions-roc-setup.xml'


def check_defaults(home, grants, manifest):
    root = ET.fromstring(home)
    check(root.tag == 'preferred-activities' and len(root) == 1, 'Expected one HOME preference')
    item = root[0]
    check(item.tag == 'item' and item.attrib == {'name': 'com.overdevs.at4k/.MainActivity'}
          and len(item) == 1 and item[0].tag == 'filter', 'Wrong default HOME')
    check([(e.tag, e.attrib) for e in item[0]] == [
        ('action', {'name': 'android.intent.action.MAIN'}),
        ('cat', {'name': 'android.intent.category.HOME'}),
        ('cat', {'name': 'android.intent.category.DEFAULT'})], 'Wrong HOME filter')
    app = ET.fromstring(manifest)
    pkg = 'com.roc.os.provisioning'
    acl = ET.fromstring(grants)
    check(app.get('package') == pkg and acl.tag == 'permissions' and len(acl) == 1 and
          acl[0].tag == 'privapp-permissions' and acl[0].attrib == {'package': pkg}, 'Setup identity')
    allowed = {'android.permission.' + s for s in
               ('CHANGE_COMPONENT_ENABLED_STATE', 'MANAGE_USB', 'WRITE_SECURE_SETTINGS')}
    requested = {p.get('{http://schemas.android.com/apk/res/android}name')
                 for p in app.findall('uses-permission')}
    check(len(acl[0]) == len(allowed) and
          {p.get('name') for p in acl[0].findall('permission')} == allowed <= requested,
          'Setup USB permission or privilege scope')


def run_default_tests():
    home = HOME_XML.read_bytes()
    grants = (DEVICE/'configs'/Path(GRANTS).name).read_bytes()
    manifest = (DEVICE/'Provisioning/AndroidManifest.xml').read_bytes()
    check_defaults(home, grants, manifest)
    for base in (DEVICE, ROOT/'build-support/public/overlay/device/roc/roc_os_release_candidate'):
        product = (base/'roc_os_release_candidate.mk').read_text()
        inherited = (base.parent/'rgsp/h700_rgsp.mk').read_text()
        rule = f'device/roc/rgsp/configs/at4k-home.xml:$(TARGET_COPY_OUT_SYSTEM)/etc/{PREFERRED}'
        check(inherited.count(rule) == 1 and (product+inherited).count('/etc/preferred-apps/') == 1,
              'Expected only the inherited AT4K HOME rule')
        rule = f'device/roc/roc_os_release_candidate/configs/{Path(GRANTS).name}:system/etc/{GRANTS}'
        check(product.count(rule) == 1 and product.count(':system/etc/'+GRANTS) == 1, 'Missing '+GRANTS)
    failures = [(home.replace(b'at4k', b'other'), grants, manifest),
                (home.replace(b'HOME', b'LAUNCHER'), grants, manifest),
                (home, grants.replace(b'MANAGE_USB', b'MANAGE_USERS'), manifest),
                (home, grants, manifest.replace(b'MANAGE_USB', b'MANAGE_USERS'))]
    for args in failures:
        try:
            check_defaults(*args)
        except ValueError:
            continue
        raise ValueError('Unexpected HOME or USB rule accepted')
    return dict(rejected=len(failures), preferred_home='com.overdevs.at4k/.MainActivity',
                unlocked_usb='mtp', physical_verified=False)


def run_usb_tests():
    board, config = clean(BOARD), clean(CONFIGFS)
    count = check_config(board, config)
    reject = [(board+'    start adbd\n',config),
              (board.replace('on boot\n', '    setprop persist.sys.usb.config mtp,adb\non boot\n'),config),
              (board,config.replace('0x4ee1','0x4ee2')),
              (board,config.replace('sys.usb.ffs.ready=1 && property:', '', 1)),
              (board,config.replace('rm '+GADGET+'configs/b.1/f2', '# no f2'))]
    for b, c in reject:
        try:
            check_config(b, c)
        except ValueError:
            continue
        raise ValueError('Expected USB fault was accepted')
    check((DEVICE/'configs/roc-model-display.rc').read_bytes() == DISPLAY.read_bytes(),
          'Staged orientation rule differs from the selector')
    for device in (DEVICE, ROOT/'build-support/public/overlay/device/roc/roc_os_release_candidate'):
        mk = (device/'release_properties.mk').read_text()
        check('ro.secure=1 ro.adb.secure=1 ro.debuggable=0 persist.sys.usb.config=mtp,adb '
              'service.adb.tcp.port=-1 persist.adb.tcp.port=-1' in mk, 'Initial USB property set')
        product = (device/'roc_os_release_candidate.mk').read_text()
        for name in (DISPLAY.name, BOARD.name):
            rule = f'device/roc/roc_os_release_candidate/configs/{name}:system/etc/init/{name}'
            check(product.count(rule) == 1, f'Check copy rule for {name}')
    check('ro.boot.roc_model=rg28xx' in clean(DISPLAY) and
          'primary_display_orientation ORIENTATION_90' in clean(DISPLAY), 'Missing portrait mode')
    return dict(profiles=len(PROFILES), transitions=count, rejected=len(reject), physical_verified=False)


class UsbTest(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(run_default_tests()['rejected'], 4)

    def test_android10(self):
        self.assertEqual(run_usb_tests()['transitions'], 9)


if __name__ == '__main__':
    unittest.main()
