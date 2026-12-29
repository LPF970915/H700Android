"""Promote the pinned combo2 to a reproducible 0.0.5 RC1. Detached files only."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from build_feedback import PARENT, RECEIPT_HASH, digest, json_write, regular, require, sha
from feedback_defaults import (audit_new, check_grow, check_meta, check_ranges, preflight,
                               source_pins)
from feedback_image import (BUILD_PROP, FILE, PINS, RANGES, REPO, VERSION, metadata, run,
                            write_image)
from feedback_review import (COMBO2, RC1, RC1_COMMENTS, candidate, extract, verify, workspace)
from package_003 import fs
from test_feedback_usb import DEVICE

RECEIPT = REPO/'build-support/validation/feedback-combo2-20261228.json'
RECEIPT_PIN = '996a5787e0f63e5392a38db5ba66711add34cb6b6a59acb847323ed0ddf55a16'
PROPERTIES = DEVICE/'release_properties.mk'
NAME = FILE.replace(VERSION, RC1)
BLOCK = 4096


def inputs():
    files = [RECEIPT, PARENT, PROPERTIES, Path(__file__),
             *(Path(__file__).with_name(n) for n in (
                 'feedback_defaults.py', 'package_003.py', 'package_002.py', 'verify_002.py',
                 'feedback_boot_readout.sh', 'feedback_radio_readout.sh',
                 'test_feedback_boot_readout.py', 'test_feedback_radio_readout.py')),
             *(REPO/'tools'/n for n in ('build_h700_low_pressure.ps1', 'build_h700_low_pressure.sh',
                                        'guard_h700_build.py', 'guard_h700_host.ps1'))]
    return {**source_pins(), **{p.relative_to(REPO).as_posix(): sha(regular(p)) for p in files}}


def properties(version):
    return {'ro.build.display.id': 'ROC_OS_ARM64_ver'+version, 'ro.roc.os.version': version}


def check_version():
    makefile = ('PRODUCT_SYSTEM_DEFAULT_PROPERTIES := ro.roc.os.version=old\n'
                'BUILD_DISPLAY_ID := old\ninclude '+str(PROPERTIES)+'\n'
                'all:\n\t@echo "$(BUILD_DISPLAY_ID) $(PRODUCT_SYSTEM_DEFAULT_PROPERTIES)"\n')
    output = subprocess.check_output(['/usr/bin/make', '--no-print-directory', '-s', '-j1', '-f', '-'],
                                     input=makefile, text=True).split()
    require(output[0]+'.img.gz' == NAME and
            [s for s in output if s.startswith('ro.roc.os.version=')] == ['ro.roc.os.version='+RC1],
            'Private product identity differs from the RC')
    for test in ('test_feedback_boot_readout.py', 'test_feedback_radio_readout.py'):
        subprocess.run([sys.executable, '-B', Path(__file__).with_name(test)], check=True)


def reject_bad_properties(fixture):
    spans(fixture, RC1)
    for damaged in (fixture[:-1], fixture+fixture, fixture+b'ro.roc.os.version=0.0.4\n',
                    fixture.replace(b'0.0.5-rc1', b'0.0.5-rc2', 1)):
        try:
            spans(damaged, RC1)
        except ValueError:
            continue
        raise ValueError('Invalid RC identity accepted')


def spans(data, version):
    # Each shorter RC property has a descriptive comment of exactly the saved
    # length. No trailing value padding, inode writes or filesystem timestamps.
    plain = data
    found = []
    for key, value in properties(version).items():
        old = (key+'='+properties(COMBO2)[key]+'\n').encode()
        new = (RC1_COMMENTS[key]+key+'='+properties(RC1)[key]+'\n').encode()
        current = new if version == RC1 else old
        require(len(old) == len(new) and len(re.findall(rb'^'+re.escape(current), data, re.M)) == 1,
                'Unexpected version property '+key)
        found.append((data.index(current), old, new))
        plain = plain.replace(current, (key+'='+properties('0.0.4')[key]+'\n').encode())
    require(digest(plain) == PINS[BUILD_PROP], 'Unexpected build.prop content')
    return found


def inspect(system, work, version):
    require(system == work/'system.raw' and system.resolve() == system and work.parent == Path('/home/lpf')
            and work.name.startswith('roc-feedback-') and regular(system).stat().st_nlink == 1
            and system.stat().st_size == RANGES['system'][1], 'Expected a private regular system partition')
    stat = fs(system, 'stat '+BUILD_PROP)
    require(re.search(rb'Links:\s+1\b', stat) and metadata(system, BUILD_PROP)['kind'] == 'regular',
            'Expected a regular build.prop with link count one')
    header = subprocess.check_output(['/usr/sbin/dumpe2fs', '-h', system], stderr=subprocess.DEVNULL)
    require(re.search(rb'^Block size:\s+4096$', header, re.M), 'Unexpected ext4 block size')
    data = fs(system, 'cat '+BUILD_PROP)
    segments = []
    for logical, old, new in spans(data, version):
        while old:
            index, offset = divmod(logical, BLOCK)
            block = int(fs(system, f'bmap {BUILD_PROP} {index}').strip())
            require(0 < block < system.stat().st_size//BLOCK, 'Unmapped property block')
            size = min(len(old), BLOCK-offset)
            segments.append((block*BLOCK+offset, old[:size], new[:size]))
            logical += size
            old, new = old[size:], new[size:]
    return stat, sorted(segments)


def promote(system, work):
    run(['e2fsck', '-f', '-n', system])
    before, segments = inspect(system, work, COMBO2)
    with system.open('r+b') as partition:
        for offset, old, new in segments:
            partition.seek(offset)
            require(partition.read(len(old)) == old, 'Ext4 mapping mismatch')
            partition.seek(offset)
            partition.write(new)
        partition.flush()
        os.fsync(partition.fileno())
    require(inspect(system, work, RC1) == (before, segments), 'Unexpected inode or data change')
    reject_bad_properties(fs(system, 'cat '+BUILD_PROP))
    run(['e2fsck', '-f', '-n', system])


def proof(system, work, original):
    # Reconstruct the entire original system hash in memory from the RC. No
    # change outside the two approved spans can pass this independent check.
    _, segments = inspect(system, work, RC1)
    h = hashlib.sha256()
    with system.open('rb') as reader:
        for offset, old, new in segments:
            require(reader.tell() <= offset, 'Overlapping property spans')
            while reader.tell() < offset:
                chunk = reader.read(min(offset-reader.tell(), 4*1024**2))
                require(chunk, 'Short system read')
                h.update(chunk)
            require(reader.read(len(new)) == new, 'Unexpected RC property bytes')
            h.update(old)
        while chunk := reader.read(4*1024**2):
            h.update(chunk)
        require(reader.tell() == RANGES['system'][1] and h.hexdigest() == original,
                'Additional changes in system')
    return dict(properties=properties(RC1), restored_system_sha256=h.hexdigest(),
                changed_bytes=sum(a != b for _, old, new in segments for a, b in zip(old, new)),
                spans=[dict(img_offset=RANGES['system'][0]+p, length=len(n)) for p, _, n in segments],
                unchanged_inode=True, ext4_checked=True)


def package(work, output, base, pin):
    require(pin == base['sha256'], 'Expected the checked combo2 gzip digest')
    print('Extracting pinned combo2 and checking the full raw image, GPT and ranges', flush=True)
    image = candidate(work, pin, (base['artifact'],))
    layout = json.loads(PARENT.read_bytes())
    paths, ranges, raw = extract(image, work, layout)
    require(raw == base['raw_sha256'] and ranges == base['ranges'] and image.stat().st_size == base['bytes'],
            'Unrecognized combo2 image')
    print('Applying only the two build.prop version fields and checking ext4', flush=True)
    promote(paths['system'], work)
    delta = proof(paths['system'], work, ranges['system'])
    print('Writing '+NAME+' and verifying the entire decompressed image', flush=True)
    report = write_image(paths, layout, work, output, NAME)
    report['delta'] = delta
    return report


def independent(work, output, base, pin):
    tests = preflight(work)
    details = output/'readback'
    details.mkdir()
    paths, report = verify(work, details, pin, version=RC1, extra=audit_new)
    check_meta(paths['system'], 'system')
    report['delta'] = proof(paths['system'], work, base['ranges']['system'])
    report['boot']['storage'] = check_grow(paths['prefix'].read_bytes(), paths['userdata'])
    report.update(preflight=tests, bytes=regular(work/NAME).stat().st_size, raw_bytes=base['raw_bytes'])
    return report


def main(target):
    require(target in ('H700FeedbackRC1', 'H700FeedbackRC1Verify'), 'Unexpected target')
    work, output = workspace()
    pin = os.environ.get('H700_FEEDBACK_SHA256', '')
    require(sha(RECEIPT) == RECEIPT_PIN and sha(PARENT) == RECEIPT_HASH, 'Unknown base or layout')
    base, = json.loads(RECEIPT.read_bytes())['images']
    require(base['artifact'] == FILE.replace(VERSION, COMBO2), 'Wrong base version')
    sources = inputs()
    check_version()
    verifying = target.endswith('Verify')
    report = (independent if verifying else package)(work, output, base, pin)
    check_ranges(report['ranges'])
    unchanged = [k for k in RANGES if report['ranges'][k] == base['ranges'][k]]
    require(unchanged == [k for k in RANGES if k != 'system'] and report['artifact'] == NAME and
            report['raw_bytes'] == base['raw_bytes'] and report['raw_sha256'] != base['raw_sha256'],
            'Unexpected RC delta')
    require(inputs() == sources, 'Inputs changed during RC operation')
    report.update(schema=1, passed=True, version=RC1, parent_sha256=base['sha256'], sources=sources,
                  unchanged_ranges=unchanged, full_android_rebuild=False, physical_device_tested=False,
                  preauthorized_adb_keys=False, release_approved=False)
    json_write(output/('verification.json' if verifying else 'image-result.json'), report)
    print(('RC1_VERIFIED=' if verifying else 'RC1_SHA256=')+report['sha256'], flush=True)


if __name__ == '__main__':
    main(*sys.argv[1:])
