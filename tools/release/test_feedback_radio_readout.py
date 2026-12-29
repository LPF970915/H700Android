"""Run the passive reader against local fixtures, never select a real device."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).with_name('feedback_radio_readout.sh')
LABELS = {
    'ro.product.device': 'rgsp', 'ro.build.product': 'roc_os_source64',
    'ro.roc.os.version': '0.0.4-feedback-test1-combo1',
    'ro.boot.roc_model': 'rg35xxsp', 'ro.boot.product.hardware.sku': 'roc_rtl8821cs',
    'sys.boot_completed': '1', 'init.svc.vendor.bluetooth-1-0': 'running',
    'ro.boot.roc_clamshell': '1',
}
FEATURES = 'feature:android.hardware.bluetooth\nfeature:android.hardware.bluetooth_le\n'


def fixture(overrides=None, features=FEATURES, dump='', nodes=None, error=0, processes=''):
    raw = SCRIPT.read_bytes()
    assert b'\r' not in raw
    src = raw.decode('ascii')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for i, (name, kind, state) in enumerate(nodes or []):
            node = root / ('rfkill'+str(3 + i*4))
            node.mkdir()
            for key, val in [('type', kind), ('name', name), ('state', state)]:
                (node / key).write_bytes((val+'\n').encode())
        stub = ['fake_prop() {', 'case "$1" in']
        for k, v in (LABELS | (overrides or {})).items():
            stub.append(f"    {k}) printf '%s\\n' {shlex.quote(v)} ;;")
        stub.extend(['    *) return 1 ;;', 'esac', '}',
                     'fake_ps() { [ "$*" = "-A -o ARGS" ] || exit 22; printf "%s" ' +
                     shlex.quote(processes)+'; }',
                     'fake_cmd() { [ "$*" = "package list features" ] || exit 20; printf "%s" ' +
                     shlex.quote(features)+'; }',
                     'fake_dump() { [ "$*" = "-t 5 bluetooth_manager" ] || exit 21; printf "%s" '+
                     shlex.quote(dump)+'; }'])
        src = src.replace('/system/bin/getprop', 'fake_prop').replace('/system/bin/cmd', 'fake_cmd')
        src = src.replace('/system/bin/dumpsys', 'fake_dump').replace('/sys/class/rfkill/', './')
        src = src.replace('/system/bin/ps', 'fake_ps')
        for name in ('head', 'grep', 'cat'):
            src = src.replace('/system/bin/'+name, name)
        assert '/system/' not in src.split('\n', 1)[1] and '/sys/' not in src
        shell = os.environ.get('TEST_SHELL', '/bin/sh' if os.name != 'nt' else
                               r'C:\Program Files\Git\bin\bash.exe')
        before = {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
        result = subprocess.run([shell], input='\n'.join(stub+[src]), capture_output=True,
                                text=True, timeout=5, cwd=root)
        assert before == {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
        assert result.returncode == error and not result.stderr, result
        if error:
            assert not result.stdout
            return
        assert 'private' not in result.stdout and '01:02:' not in result.stdout
        lines = result.stdout.splitlines()
        result = dict(row.split('=', 1) for row in lines)
        assert len(result) == len(lines)
        return result


class RadioReadout(unittest.TestCase):
    def test_sp(self):
        result = fixture(nodes=[('private', 'wlan', '0'), ('sunxi-bt', 'bluetooth', '1')],
                         dump='  state: ON\n name: private\n  01:02:03:04:05:06\n'
                              '  Profile: HidHostService\nProfile: A2dpService\nProfile: GattService\n')
        self.assertEqual(result, dict(roc_radio='1', model='rg35xxsp', expected='1', boot_complete='1',
                                     clamshell='1', sku='1', hal='running', hal_process='?',
                                     bluetooth='1', bluetooth_le='1',
                                     sunxi_bt='unique', rfkill_state='1', adapter='ON',
                                     A2dpService='observed', HidHostService='observed', GattService='observed'))

    def test_denied_or_ambiguous(self):
        result = fixture({'sys.boot_completed': 'private', 'init.svc.vendor.bluetooth-1-0': 'private'},
                         features='private', dump='state: ON private\n', nodes=[('sunxi-bt', 'bluetooth', '1')]*2)
        self.assertEqual(result['sunxi_bt'], 'multiple')
        for key in ('adapter', 'rfkill_state', 'bluetooth', 'bluetooth_le', 'hal', 'boot_complete'):
            self.assertEqual(result[key], '?')

    def test_process_when_service_property_is_hidden(self):
        proc = 'android.hardware.bluetooth@1.0-service'
        hidden = {'init.svc.vendor.bluetooth-1-0': ''}
        for lines, expected in (
                (proc+'\n', 'observed'),
                ('/vendor/bin/hw/'+proc+' private\n', 'observed'),
                (proc+'\n'+proc+'\n', 'multiple'),
                ('ARGS\nsh -c '+proc+'\n'+proc+'-test\nprivate\n', '?')):
            result = fixture(hidden, processes=lines)
            self.assertEqual(result['hal'], '?')
            self.assertEqual(result['hal_process'], expected)

    def test_rc1_identity(self):
        props = {'ro.roc.os.version': '0.0.5-rc1', 'ro.build.display.id': 'ROC_OS_ARM64_ver0.0.5-rc1'}
        self.assertEqual(fixture(props), fixture())
        for key in props:
            fixture({**props, key: props[key]+'-debug'}, error=3)

    def test_combo2(self):
        for version in ('combo1', 'combo2'):
            result = fixture({'ro.roc.os.version': '0.0.4-feedback-test1-'+version})
            self.assertEqual((result['model'], result['expected']), ('rg35xxsp', '1'))
        for suffix in ('combo', 'combo3', 'combo2-debug', 'combo2\nprivate'):
            fixture({'ro.roc.os.version': '0.0.4-feedback-test1-'+suffix}, error=3)

    def test_wrong_target(self):
        for key, code in [('ro.boot.roc_model', 2), ('ro.roc.os.version', 3),
                          ('ro.product.device', 4), ('ro.build.product', 4)]:
            fixture({key: 'private'}, error=code)

    def test_exclusions(self):
        for model in ('rg28xx', 'rg35xx_2025'):
            result = fixture({'ro.boot.roc_model': model, 'ro.boot.product.hardware.sku': ''},
                             features='feature:android.hardware.wifi\n', dump='state: OFF\n')
            self.assertEqual(result['adapter'], 'OFF')
            self.assertEqual(result['sunxi_bt'], 'unobserved')
            for key in ('bluetooth', 'bluetooth_le', 'expected', 'sku'):
                self.assertEqual(result[key], '0')

    def test_partial_boot(self):
        result = fixture({'ro.boot.roc_clamshell': '', 'sys.boot_completed': '0'},
                         dump='state: BLE_TURNING_ON\n  private state: ON\n')
        self.assertEqual(result['boot_complete'], '0')
        self.assertEqual(result['clamshell'], '?')
        self.assertEqual(result['adapter'], 'BLE_TURNING_ON')
        self.assertEqual(result['A2dpService'], '?')


if __name__ == '__main__':
    unittest.main()
