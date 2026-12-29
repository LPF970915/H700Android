"""Exercise sanitized, read-only SurfaceFlinger sampling with shell fixtures."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).with_name('feedback_frame_readout.sh')
LAYER = 'SurfaceView - com.roc.offlinecheck/com.roc.offlinecheck.CheckActivity#0'
PERIOD = 16_673_150
PENDING = 2**63 - 1


def sample(values, layers=LAYER, *, model='rg35xxsp', raw=None):
    script = SCRIPT.read_bytes()
    assert b'\r' not in script and b'--latency-clear' not in script
    script = script.decode('ascii').replace('/system/bin/dumpsys', 'fixture_dumpsys')
    script = script.replace('/system/bin/getprop', 'fixture_getprop').replace('/system/bin/awk', 'awk')
    assert '/system/bin' not in script.split('\n', 1)[1]
    stubs = r'''
fixture_getprop() {
    case "$1" in
      ro.boot.roc_model) printf '%s\n' "$MODEL" ;;
      debug.sf.disable_backpressure) echo true ;;
      *) echo PRIVATE ;;
    esac
}
fixture_dumpsys() {
    [ "$1 $2 $3" = "-t 4 SurfaceFlinger" ] || exit 3
    case "$4" in
      --list) printf '%s\n' "$LAYERS" ;;
      --latency) [ "$5" = "$TARGET" ] && printf '%s\n' "$TRACE" ;;
      *) exit 4 ;;
    esac
}
'''
    trace = str(PERIOD) + ''.join(f'\n7\t{v}\t9' for v in values)
    env = os.environ | dict(LAYERS=layers, TARGET=LAYER, MODEL=model,
                            TRACE=trace if raw is None else raw)
    with tempfile.TemporaryDirectory() as d:
        shell = '/bin/sh' if os.name != 'nt' else r'C:\Program Files\Git\bin\bash.exe'
        result = subprocess.run([shell], cwd=d, env=env, input=stubs+script,
                                capture_output=True, text=True, timeout=5)
        assert not list(Path(d).iterdir())
    assert 'PRIVATE' not in result.stdout + result.stderr
    if model != 'rg35xxsp':
        assert result.returncode == 2 and not result.stdout
        return None
    assert not result.stderr and result.returncode == 0
    records = result.stdout.splitlines()
    report = dict(row.split('=', 1) for row in records)
    assert len(report) == len(records) and report['software_vsync'] == '?'
    assert report['disable_backpressure'] == '1'
    return report


class FrameReadout(unittest.TestCase):
    def test_30fps(self):
        ts = [10**13 + i*PERIOD*2 for i in range(121)]
        report = sample([0, *ts, PENDING], layers='PRIVATE\n'+LAYER)
        self.assertEqual(report['sample'], 'measured')
        self.assertEqual(report['presented'], '121')
        self.assertEqual(report['pending'], '1')
        self.assertEqual(report['span_ns'], str(PERIOD*240))
        self.assertEqual(report['max_gap_ns'], str(PERIOD*2))
        self.assertEqual(report['gaps_over_2_5_periods'], '0')

    def test_gap(self):
        report = sample([1, PERIOD+1, 4*PERIOD+1, 8*PERIOD+1])
        self.assertEqual(report['max_gap_ns'], str(4*PERIOD))
        self.assertEqual(report['gaps_over_2_5_periods'], '2')

    def test_missing(self):
        for layers in ('', LAYER+'\n'+LAYER, LAYER+';echo PRIVATE', 'PRIVATE'):
            self.assertEqual(sample([], layers)['sample'], 'unavailable')
        for values in ([], [PENDING, 0], [1]):
            self.assertEqual(sample(values)['sample'], 'insufficient')
        self.assertEqual(sample([], raw='')['sample'], 'unavailable')

    def test_reject(self):
        sample([], model='PRIVATE')
        for vals in ([3, 3], [4, 3], [-1], [2**60], ['PRIVATE'], list(range(135))):
            self.assertEqual(sample(vals)['sample'], 'invalid')
        for raw in ('PRIVATE', '1\n1 2 3', '16673150\n1 2', '16673150\n1 2 3 4'):
            self.assertEqual(sample([], raw=raw)['sample'], 'invalid')


if __name__ == '__main__':
    unittest.main()
