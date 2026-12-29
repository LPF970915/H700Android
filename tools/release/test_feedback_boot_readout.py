"""Exercise only the passive Android reader against synthetic, local diagnostics."""
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).with_name('feedback_boot_readout.sh')
PROPS = {
    'ro.product.device': 'rgsp', 'ro.build.product': 'roc_os_source64',
    'ro.roc.os.version': '0.0.4-feedback-test1-combo2',
    'ro.boot.roc_model': 'rg35xxsp', 'ro.boot.roc_clamshell': '1',
    'sys.boot_completed': '1', 'sys.usb.configfs': '1', 'sys.usb.config': 'mtp,adb',
    'sys.usb.state': 'mtp,adb',
}
DUMP = """device_manager={
  handler={
    current_functions=[
      MTP
      ADB
    ]
    current_functions_applied=true
    screen_unlocked_functions=MTP
    screen_locked=false
    connected=true
    configured=true
    current_accessory={
      connected=false
      serial=private
    }
  }
}
host_manager={
  connected=false
}
"""
HOME = 'priority=0 preferredOrder=0 match=0x108000\ncom.overdevs.at4k/.MainActivity'
READY = 'Factory HOME resolved\nDefaults complete'
MOUNTS = '/dev/block/private /data ext4 rw,seclabel,nosuid 0 0'
SPACE = 'Filesystem 1K-blocks Used Available Use% Mounted on\n/dev/block/private 51159760 1 2 3% /data'


def event(component, user=0, action='MAIN'):
    return f'[{user},101,88,{component},android.intent.action.{action},NULL,private,0]\n'


AT4K = event('com.overdevs.at4k/.MainActivity')
PROVISION = event('com.android.provision/.DefaultActivity')
RESOLVER = 'android/com.android.internal.app.ResolverActivity'


def fixture(props=None, usb=DUMP, home=HOME, events=PROVISION+AT4K, main=READY,
            mounts=MOUNTS, space=SPACE, rc=0):
    code = SCRIPT.read_bytes()
    assert b'\r' not in code and code.endswith(b'\n')
    code = code.decode('ascii').split('\n', 1)[1].replace('/system/bin/awk', 'awk')
    responses = {
        'getprop': PROPS | (props or {}),
        'cmd': {'package resolve-activity --brief --user 0 -a android.intent.action.MAIN '
                '-c android.intent.category.HOME': home},
        'dumpsys': {'-t 4 usb': usb},
        'logcat': {'-b events -d -t 6000 -v raw am_create_activity:V *:S': events,
                   '-b main -d -t 6000 -v raw RocFirstHome:I ROCProvisioning:I *:S': main},
        'cat': {'/proc/mounts': mounts},
        'df': {'-k /data': space},
    }
    stubs = []
    for name, table in responses.items():
        code = code.replace('/system/bin/'+name, 'mock_'+name)
        stubs.append('mock_'+name+'() { case "$*" in')
        for args, value in table.items():
            stubs.append(shlex.quote(args)+r") printf '%s\n' "+shlex.quote(value)+' ;;')
        stubs.append('*) echo bad >> unexpected; exit 20 ;; esac; }')
    assert '/system/' not in code and '/sys/' not in code
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run(['/bin/sh'], input='\n'.join(stubs+[code]), capture_output=True,
                           text=True, timeout=8, cwd=tmp)
        assert not list(Path(tmp).iterdir()), 'Unexpected command or write by passive fixture'
    assert p.returncode == rc and not p.stderr and 'private' not in p.stdout, p
    if rc:
        assert not p.stdout
        return
    rows = p.stdout.splitlines()
    result = dict(line.split('=', 1) for line in rows)
    assert len(rows) == len(result)
    return result


class BootReadout(unittest.TestCase):
    def test_rc1_identity(self):
        props = {'ro.roc.os.version': '0.0.5-rc1', 'ro.build.display.id': 'ROC_OS_ARM64_ver0.0.5-rc1'}
        self.assertEqual(fixture(props), dict(fixture(), build='0.0.5-rc1'))
        for key in props:
            fixture({**props, key: props[key]+'-debug'}, rc=3)

    def test_expected_combo2(self):
        self.assertEqual(fixture(), dict(
            roc_boot='1', build='combo2', model='rg35xxsp', clamshell='1', boot_complete='1',
            configfs='1', usb_config='mtp,adb', usb_state='mtp,adb', usb_unlocked_mtp='1',
            usb_applied='1', usb_locked='0', usb_connected='1', usb_configured='1', home='at4k',
            log_setup_main='1', log_resolver_main='0', log_at4k_main='1', log_factory_home='resolved',
            log_defaults_complete='seen', data_ext4='rw', data_total_kib='51159760'))

    def test_current_home_does_not_prove_first_launch(self):
        result = fixture({'ro.roc.os.version': '0.0.4-feedback-test1-combo1'},
                         events=PROVISION+event(RESOLVER)+AT4K+event(RESOLVER, 10)+event(RESOLVER, 0, 'VIEW'),
                         usb=DUMP.replace('    screen_unlocked_functions=MTP\n', ''), main='Defaults complete')
        self.assertEqual(result['home'], 'at4k')
        self.assertEqual(result['log_resolver_main'], '1')
        self.assertEqual(result['log_factory_home'], '?')
        self.assertEqual(result['usb_state'], 'mtp,adb')
        self.assertEqual(result['usb_unlocked_mtp'], '0')

    def test_denied_or_rotated(self):
        result = fixture({'sys.usb.state': 'private', 'sys.boot_completed': '2'},
                         usb='', home='', events='', main='', mounts='', space='')
        known = {'roc_boot', 'model', 'build', 'clamshell', 'configfs', 'usb_config'}
        self.assertTrue(all(val == '?' for key, val in result.items() if key not in known))
        self.assertEqual(result['log_resolver_main'], '?')

    def test_ambiguous_or_unsupported(self):
        for usb in (DUMP+DUMP, DUMP.split('current_accessory')[0], DUMP.replace('=MTP', '=private')):
            result = fixture(usb=usb, home=HOME+'\n'+RESOLVER, main='Bundled launcher unavailable',
                             mounts=MOUNTS+'\n'+MOUNTS, space=SPACE+'\n'+SPACE)
            for key in ('usb_configured', 'usb_unlocked_mtp', 'home', 'data_total_kib', 'data_ext4'):
                self.assertEqual(result[key], '?')
            self.assertEqual(result['log_factory_home'], 'warning')

    def test_other_selection_and_locked(self):
        result = fixture({'sys.usb.state': 'adb'}, home=RESOLVER, mounts=MOUNTS.replace(' rw,', ' ro,'),
                         usb=DUMP.replace('=MTP', '=PTP').replace('screen_locked=false', 'screen_locked=true'))
        self.assertEqual((result['usb_locked'], result['usb_unlocked_mtp'], result['usb_state']),
                         ('1', '0', 'adb'))
        self.assertEqual((result['home'], result['data_ext4']), ('resolver', 'ro'))
        self.assertEqual(fixture(home='private/.Activity')['home'], 'other')

    def test_wrong_target(self):
        for key, code in [('ro.boot.roc_model', 2), ('ro.roc.os.version', 3),
                          ('ro.product.device', 4), ('ro.build.product', 4)]:
            fixture({key: 'private'}, rc=code)


if __name__ == '__main__':
    unittest.main()
