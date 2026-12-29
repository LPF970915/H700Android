#!/usr/bin/env python3
"""Read-only preflight for this workstation's RC1 verification dependencies.

Run with the Linux interpreter selected by build_h700_low_pressure.sh.
No keys, raw partitions, emulator execution, Android build or device access.
"""
import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_sources as sources
from restore_source import ordinary, require

VENV = Path('/home/lpf/roc-h700-panel-tables-20261114-v2/venv')
FIXED = ('/usr/bin/make', '/usr/bin/qemu-aarch64', '/usr/sbin/dumpe2fs',
         '/usr/sbin/debugfs', '/usr/sbin/e2fsck')
COMMANDS = ('debugfs', 'e2fsck', 'mke2fs', 'bash', 'sh')


def check_files(pins, executables=()):
    errors = []
    for path, expected in pins.items():
        try:
            ordinary(path)
            with path.open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
                    errors.append('changed ' + str(path))
            if path in executables and not os.access(path, os.X_OK):
                errors.append('not executable ' + str(path))
        except (OSError, ValueError) as exc:
            errors.append(f'unavailable {path} ({exc})')
    require(not errors, 'Linux input errors:\n' + '\n'.join(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--incremental', action='store_true',
                        help='also verify retained Android build inputs used before RC1 promotion')
    args = parser.parse_args()
    require(sys.platform == 'linux' and platform.machine() == 'x86_64'
            and sys.version_info >= (3, 11) and __debug__, 'Use x86-64 Linux Python 3.11+ without -O')
    require(Path(sys.prefix) == VENV, f'Use {VENV}/bin/python -IB for this authoring environment')
    missing = [name for name in (*FIXED, *COMMANDS) if not shutil.which(name)]
    require(not missing, 'Missing host tools: ' + ', '.join(missing))
    _, bodies, _ = sources.collect()
    sources.panel_inputs()
    root = sources.ROOT
    sys.path[:0] = [str(root / d) for d in ('tools/release', 'tools', 'tools/boot_selector/twelve_model')]
    import unicorn
    require(unicorn.__version__ == '2.1.4', 'Expected the recorded Unicorn 2.1.4 environment')
    import feedback_rc1 as rc
    import build_navigation_fix as navigation
    import test_feedback_first_home as provision
    import feedback_android as android

    receipt = sources.decode(bodies[sources.RECEIPT])
    require(rc.inputs() == receipt['source_sha256'], 'RC1 runtime inputs differ from the verification record')
    local = {Path(m.__file__).resolve().relative_to(root).as_posix() for m in sys.modules.values()
             if getattr(m, '__file__', None) and Path(m.__file__).resolve().is_relative_to(root)}
    require(not (local - bodies.keys()), f'Unpinned local modules: {sorted(local - bodies.keys())}')
    native = navigation.NATIVE
    tools = {native / k: v for k, v in navigation.TOOL_PINS.items()}
    original = native / 'packages/apps/Provision' / provision.SOURCE
    check_files({**tools, original: provision.BSP}, {p for p in tools if p.parent.name == 'bin'})
    print(f'RC1_LINUX_INPUTS_OK python={platform.python_version()} unicorn={unicorn.__version__} '
          f'tools={len(tools)} provision=1 loaded_local_files={len(local)}')
    if args.incremental:
        require(all(android.PINS.get(p) == v for p, v in tools.items()), 'Inconsistent tool digests')
        check_files({p: v for p, v in android.PINS.items() if p not in tools})
        print(f'INCREMENTAL_INPUTS_OK pins={len(android.PINS)} includes_tools={len(tools)}')
    print('Images, private signing identity, full Android intermediates and devices were not checked.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, ImportError) as exc:
        sys.exit(f'ERROR: {exc}')
