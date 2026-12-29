"""Private, offline ROC OS candidate. Run only via build_h700_low_pressure.ps1."""

import gzip
import json
import os
import shutil
import struct
import sys
import tempfile
import time
import unittest
import zlib
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from package_h700_five_panel_test20 import (
    BOOT_OFFSET, ENV_OFFSET, ENV_SIZE, MATRIX, PREFIX_BYTES, REPO, TOC_BYTES,
    TOC_OFFSET, boot_proof, bridge, constrained, decode_env, digest, early_tests,
    json_write, parts, patch_boot, read_toc, regular, require, sha, stream_ranges,
    verify_gpt, verify_ramdisk,
)
from five_panel_menu import native_source, hook_source
from portrait_menu import GROUPS, REPS, build
from test_portrait_menu import run_menu_tests
from test_feedback_android import run_android_tests
from test_feedback_usb import run_usb_tests, run_default_tests
from check_feedback_panel import check_panels
from check_feedback_kernel import check_kernel_handoffs

PARENT = REPO / 'docs/baselines/roc-os-004-20261122/verify-result.json'
RECEIPT_HASH = '6b1888696d3827273533fd452583c7b1ee4e3b087152da4651aa9019abd85a17'
ENV_HASH = 'babe0d6babafa5d163635da952b0aab2455f77ecb0520a8697ed560bc10a39c8'
DISP = '/soc@03000000/disp@01000000'


@contextmanager
def guarded_emulation():
    """Adjust Unicorn wall time only in the guarded, single-job feedback process.

    Retain the frozen machine fixtures byte-for-byte. Unicorn 2.1.4 uses a
    wall timer even when the cgroup is throttled for 9 of every 10 ms.
    Never increase instruction limits or retry/continue a stopped machine.
    """
    if os.environ.get('H700_GUARDED') != '1':
        yield
        return
    import unicorn as uc
    from guard_h700_build import check_limits, group
    check_limits(group())
    require(uc.__version__ == '2.1.4', 'Unexpected emulator version')
    original = uc.Uc.emu_start
    calls = exceeded = 0
    longest = 0.0

    def run(machine, begin, until, timeout=0, count=0):
        nonlocal calls, exceeded, longest
        if timeout <= 0 or count <= 0:
            return original(machine, begin, until, timeout, count)
        start = time.monotonic()
        original(machine, begin, until, timeout * 10, count)
        elapsed = time.monotonic() - start
        calls += 1
        longest = max(longest, elapsed)
        exceeded += int(elapsed * 1_000_000 > timeout)
        require(not machine.query(uc.UC_QUERY_TIMEOUT),
                f'Unicorn timeout at {begin:#x}, count={count}, wall={elapsed:.2f}s')

    print('Guarded Unicorn wall time x10, instruction limits unchanged', flush=True)
    with patch.object(uc.Uc, 'emu_start', run):
        yield
    require(calls > 0, 'No bounded emulation observed')
    print(f'EMU_COMPLETE calls={calls} above_old_timeout={exceeded} max_s={longest:.3f}', flush=True)


def check_emulation_limit():
    """Stop after the first of two ARM NOPs and check fixture isolation."""
    import unicorn as uc
    from unicorn.arm_const import UC_ARM_REG_PC
    original = uc.Uc.emu_start
    with guarded_emulation():
        cpu = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_ARM)
        cpu.mem_map(0x1000, 0x1000)
        cpu.mem_write(0x1000, struct.pack('<II', 0xe320f000, 0xe320f000))
        cpu.emu_start(0x1000, 0x1008, timeout=1_000_000, count=1)
        require(cpu.reg_read(UC_ARM_REG_PC) == 0x1004, 'Unicorn instruction limit changed')
    require(uc.Uc.emu_start is original, 'Unicorn timer override leaked')


def reference(work):
    require(sha(PARENT) == RECEIPT_HASH, 'Unexpected 0.0.4 receipt')
    parent = json.loads(PARENT.read_bytes())
    source = regular(REPO / 'out/roc-os-0.0.4-20261122' / parent['artifact'])
    require(parent['passed'] and source.stat().st_size == parent['bytes'], 'Incomplete 0.0.4 gzip')
    local = work / parent['artifact']
    with source.open('rb') as reader, local.open('xb') as writer:
        shutil.copyfileobj(reader, writer, 4 * 1024**2)
    require(sha(local) == parent['sha256'], 'Expected the complete original 0.0.4 gzip')
    return local, parent


def portrait_environment(original):
    """Only the RG28XX dispatch writes explicit fb0 geometry to the runtime control FDT."""
    require(digest(original) == ENV_HASH, 'Refuse modified or in-use environment')
    entries = decode_env(original)
    before = dict(entries)
    key = 'roc_apply_rg28xx'
    require(before[key].endswith(' roc_lid0') and len(entries) == len(before),
            'Unexpected RG28XX dispatch')
    # Keep U-Boot run at its existing argument count. Preserve lcd timing,
    # the clamshell flag, the leading empty entry and zero-filled padding.
    extra = {'roc_5_fb0_width': f"fdt set {DISP} fb0_width '<0x1e0>'",
             'roc_5_fb0_height': f"fdt set {DISP} fb0_height '<0x280>'",
             'roc_5_end': 'run roc_5_fb0_width roc_5_fb0_height roc_lid0'}
    require(not set(extra).intersection(before), 'Unexpected existing fb0 override')
    updates = {key: before[key].removesuffix('roc_lid0') + 'roc_5_end'}
    rows = [(k, updates.get(k, v)) for k, v in entries] + list(extra.items())
    body = b'\0'.join(f'{k}={v}'.encode('ascii') if k else b'' for k, v in rows) + b'\0\0'
    require(len(body) < ENV_SIZE-4, 'U-Boot environment full')
    body = body.ljust(ENV_SIZE-4, b'\0')
    encoded = struct.pack('<I', zlib.crc32(body)) + body
    require(dict(decode_env(encoded)) == {**before, **updates, **extra}, 'Environment delta')
    return encoded


def menu_prefix(source, parent, work, output):
    with gzip.open(source, 'rb') as reader:
        prefix = bytearray(reader.read(PREFIX_BYTES))
    require(digest(prefix) == parent['ranges']['prefix'], 'Parent prefix mismatch')
    require(digest(native_source().encode()) == 'd8b7594556505f3c428fa60b39738da0ca0a84b46a459851dc90c57a935901be'
            and digest(hook_source().encode()) == 'd8ff5cd31e28ef00d0eebca85fdcfcb8bc2af1e7a55686ab9e640595cae81fc3',
            'Historical Test20 source output changed')
    toc = prefix[TOC_OFFSET:TOC_OFFSET+TOC_BYTES]
    components = {e['name']: bytes(toc[e['offset']:e['offset']+e['bytes']])
                  for e in read_toc(toc)['items']}
    env = portrait_environment(bytes(prefix[ENV_OFFSET:ENV_OFFSET+ENV_SIZE]))
    prefix[ENV_OFFSET:ENV_OFFSET+ENV_SIZE] = env
    replacements = build(work)
    original = bytes(prefix[BOOT_OFFSET:])
    changed, delta = patch_boot(original, replacements)
    verify_ramdisk(original, changed, replacements)
    print('Checking panel programs in the final U-Boot and kernel', flush=True)
    kernel = parts(changed)['kernel']['data']
    panels = check_panels(components['u-boot'], kernel)
    prefix[BOOT_OFFSET:] = changed
    del original, changed
    prefix_path = work / 'candidate-prefix.raw'
    prefix_path.write_bytes(prefix)
    prefix_hash = digest(prefix)
    seed = bytes(prefix[ENV_OFFSET:BOOT_OFFSET])
    del prefix
    print('Testing final Linux handoff with real U-Boot code', flush=True)
    handoffs = boot_proof(prefix_path, prefix_hash, output / 'handoff', timings=MATRIX, portrait=True)
    print('Checking kernel boot options, LCD timings and fb0 layer geometry', flush=True)
    fb = check_kernel_handoffs(kernel, output / 'handoff/result.json')
    json_write(output / 'kernel-checks.json', fb)
    print('Testing ARM64 selector, state writer and init hook', flush=True)
    tests = run_menu_tests(work, seed)
    json_write(output / 'menu-tests.json', tests)
    print('Testing early display with real U-Boot code', flush=True)
    # The historical receipt was archived. Check the actual retained U-Boot,
    # and enter the Thumb hook at its linked address (0x4a026501).
    require(sha(bridge.ORIGINAL) == 'a11271e1276173cee48bd5705d068fd8446cfc0ffb43fca70b3b6808c2e9d0db'
            and digest(components['u-boot']) == '2154daec6b3379eb30155d5b68912d8c65ea4b082e0157bad9d47e8f95e0f413',
            'Unexpected U-Boot fixture')
    early = early_tests(components['u-boot'], components['dtb'], REPS, entry=0x4a026501)
    require(len(early) == 88, 'Early link coverage')
    json_write(output / 'early-routes.json', early)
    return prefix_path, dict(prefix_sha256=prefix_hash, changed_ramdisk_payloads=delta,
                             environment_sha256=digest(env), groups=GROUPS,
                             native=tests['selftest'], picker_cases=len(tests['cases']),
                             rotation=tests['rotation'], state=tests['state'],
                             hook_cases=len(tests['hook']), early_cases=len(early),
                             handoffs=handoffs, panels=panels, kernel=fb, physical_verified=False)


def main(target, root):
    constrained()
    require(__debug__, 'Assertions must be enabled')
    require(target in ('H700FeedbackTests', 'H700FeedbackCandidate', 'H700FeedbackAndroid'),
            'Unknown target')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    work = Path(tempfile.mkdtemp(prefix='roc-feedback-' + stamp + '-', dir='/home/lpf'))
    output = REPO / 'out' / work.name
    output.mkdir()
    print(f'WORK={work}\nOUTPUT={output}', flush=True)
    print('Testing mixed-mode Wi-Fi, HOME, navigation and first boot', flush=True)
    android_tests = run_android_tests(REPO, root, work)
    android_tests['usb'] = run_usb_tests()
    android_tests['defaults'] = run_default_tests()
    if target == 'H700FeedbackTests':
        from feedback_android import FIRST_SOURCE, JDK, NATIVE
        from test_check_download import CheckDownload
        from test_feedback_boot_readout import BootReadout
        from test_feedback_display_readout import Readout
        from test_feedback_first_home import run_home_tests
        from test_feedback_frame_readout import FrameReadout
        from test_feedback_radio_readout import RadioReadout
        android_tests['factory_home'] = run_home_tests(work, NATIVE, FIRST_SOURCE, JDK)
        for suite in (CheckDownload, BootReadout, Readout, FrameReadout, RadioReadout):
            cases = unittest.defaultTestLoader.loadTestsFromTestCase(suite)
            result = unittest.TextTestRunner().run(cases)
            require(result.testsRun and result.wasSuccessful() and not result.skipped,
                    f'{suite.__name__} fixture tests failed')
            android_tests[suite.__name__] = result.testsRun
    json_write(output / 'android-tests.json', android_tests)
    if target != 'H700FeedbackTests':
        from feedback_android import build_android
        artifacts = build_android(root, work, output, test1=(target == 'H700FeedbackCandidate'))
        if target == 'H700FeedbackAndroid':
            return
    source, parent = reference(work)
    with guarded_emulation():
        prefix, menu = menu_prefix(source, parent, work, output)
    json_write(output / 'prefix-result.json', menu)
    print('Boot proof complete', flush=True)
    if target == 'H700FeedbackCandidate':
        from feedback_image import package
        package(source, parent, prefix, menu, artifacts, work, output)


if __name__ == '__main__':
    main(sys.argv[1], Path(sys.argv[2]))
