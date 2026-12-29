"""Only local POSIX shell fixtures. Never select or connect a device."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).with_name('feedback_display_readout.sh')


def run_case(model='rg28xx', *, props=None, files=None, wm='', error=False):
    raw = SCRIPT.read_bytes()
    assert b'\r' not in raw
    src = raw.decode('ascii')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, text in (files or {}).items():
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(text.encode('utf-8'))  # Android sysfs always uses LF.
        stub = ['fixture_prop() {', 'case "$1" in']
        for key, value in {'ro.boot.roc_model': model, **(props or {})}.items():
            stub.append(f'    {key}) printf "%s\\n" {shlex.quote(value)} ;;')
        stub += ['    *) return 1 ;;', 'esac', '}',
                 'fixture_wm() { [ "$*" = size ] || return 2; printf "%s\\n" ' +
                 shlex.quote(wm) + '; }']
        src = src.replace('/system/bin/getprop', 'fixture_prop').replace('/system/bin/wm', 'fixture_wm')
        src = src.replace('/sys/class/', './')
        assert '/sys/' not in src and '/system/bin/' not in src.split('\n', 1)[1]
        before = {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
        shell = os.environ.get('TEST_SHELL', '/bin/sh' if os.name != 'nt' else
                               r'C:\Program Files\Git\bin\bash.exe')
        result = subprocess.run([shell],
                                input='\n'.join(stub + [src]), capture_output=True,
                                text=True, timeout=5, cwd=root)
        assert before == {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
        if error:
            assert result.returncode == 2 and not result.stdout
            assert result.stderr == 'ROC model unavailable or unsupported\n'
            return
        assert result.returncode == 0 and not result.stderr, result
        entries = result.stdout.splitlines()
        d = dict(row.split('=', 1) for row in entries)
        assert len(d) == len(entries)
        return d


class Readout(unittest.TestCase):
    def test_other_device(self):
        for value in ('', 'unknown', 'fake\nrg28xx', 'rg28xx;echo PRIVATE'):
            run_case(value, error=True)

    def test_unavailable(self):
        d = run_case('rg35xxplus')
        self.assertEqual(d.pop('model'), 'rg35xxplus')
        self.assertEqual(d.pop('roc_display'), '1')
        self.assertEqual(set(d.values()), {'?'})

    def test_properties(self):
        d = run_case(props={
            'ro.boot.roc_route': 'start_once', 'ro.boot.roc_panel_profile': '5',
            'ro.boot.roc_native_width': '480', 'ro.boot.roc_native_height': '640',
            'ro.boot.roc_logical_width': '640', 'ro.boot.roc_logical_height': '480',
            'ro.boot.roc_rotation': '90', 'ro.surface_flinger.primary_display_orientation': 'ORIENTATION_90',
        }, wm='Physical size: 640x480\nOverride size: 320x240')
        self.assertEqual([d[x] for x in ('model', 'route', 'profile', 'boot_native', 'boot_logical',
                                         'boot_rotation', 'sf_property', 'wm_initial', 'wm_override')],
                         ['rg28xx', 'start_once', '5', '480x640', '640x480', '90',
                          'ORIENTATION_90', '640x480', '320x240'])

    def test_geometry(self):
        for w, h in ((480, 640), (640, 480), (800, 480), (1280, 720), (1280, 1024)):
            files = {'graphics/fb0/virtual_size': '480,1280\n', 'graphics/fb0/stride': '1920\n',
                     'graphics/fb0/bits_per_pixel': '32\n', 'graphics/fb0/pan': '0,640\n',
                     'graphics/fb0/mode': 'U:480x640p-60\n',
                     'disp/disp/attr/sys': 'screen 0:\n\tlcd output\tbacklight( 50)\tfps:60.0\t'
                                           f'{w:4d}x{h:4d}\nprivate data\nscreen 1:\n'}
            d = run_case(files=files)
            self.assertEqual([d[x] for x in ('fb_virtual', 'fb_bpp', 'fb_stride_bytes', 'fb_xyoffset',
                                             'fb_mode', 'lcd_screen0')],
                             ['480x1280', '32', '1920', '0,640', '480x640', f'{w}x{h}'])

    def test_only_primary_lcd(self):
        for row in ('screen 0:\n\thdmi output mode(16)\tfps:60.0\t 640x 480\n',
                    'screen 0:\nscreen 1:\n\tlcd output\tanything\t 480x 640\n',
                    'screen 0:\n\tlcd output\tanything\t 480x 640 PRIVATE\n',
                    'screen 0:\n\tlcd output\tanything\t 480x $(echo PRIVATE)\n'):
            self.assertEqual(run_case(files={'disp/disp/attr/sys': row})['lcd_screen0'], '?')

    def test_unexpected_text_is_never_echoed(self):
        for text in ('PRIVATE', '480,640,720', '1\nPRIVATE', '*', '999999', '90;echo PRIVATE'):
            d = run_case(props={'ro.boot.roc_route': text,
                                'ro.boot.roc_native_width': text,
                                'ro.boot.roc_native_height': '640',
                                'ro.boot.roc_rotation': text,
                                'ro.surface_flinger.primary_display_orientation': text},
                         files={'graphics/fb0/virtual_size': text, 'graphics/fb0/stride': text},
                         wm='Physical size: 640x480 PRIVATE\nPRIVATE')
            self.assertNotIn('PRIVATE', str(d))
            self.assertEqual([d[x] for x in ('route', 'boot_native', 'boot_rotation',
                                             'sf_property', 'fb_virtual', 'wm_initial')], ['?'] * 6)
            self.assertIn(d['fb_stride_bytes'], ('?', '1'))  # sysfs exports one line


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions must be enabled')
    unittest.main()
