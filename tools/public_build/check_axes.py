#!/usr/bin/env python3
"""Read-only check of the boot and vendor stick loaders on a local ROC image.

Checks only the known RG34XXSP and multi-model module/loader pairs. Does not
load a module, execute code from an image, mount a filesystem or access a card.
"""
from pathlib import Path
import argparse
import gzip
import hashlib
import io
import json
import stat
import sys
import tempfile
import zlib

from common import REPO, load, regular, run, sha, sparse_write

sys.path.insert(0, str(REPO / 'tools'))
from android_bootimg import read_header, component_offsets
from patch_ramdisk import parse

LEGACY = 'rg34xxsp-001'
MULTI = 'twelve-model-004'
EARLY = 'grow/h700-optional-axes.sh'
MODULE = 'modules/h700_stick_axes.ko'
HELPER = 'bin/rgsp-stick-axes.sh'
SERVICE = 'etc/init/rgsp-stick-axes.rc'
INVOCATION = (b'if ! /bin/sh /grow/h700-optional-axes.sh /android-root /proc/modules '
              b'/bin/busybox "$(uname -r)" >> "$LOG" 2>&1; then')
RETIRED = '48eabb1a83abee335ac82eecbd8b3bb738f5c0ee5eb46380bc4d89dcf5ecb6e2'
PAIRS = {
    LEGACY: {
        EARLY: '0997541365471b4fc6837e72753340d3ffe297b5cb8bfc8cdcf36c24b2132aea',
        MODULE: '9c8eacf887cd9d00f5416c05b24118ce625e4deef73003f79ea1805c6a31faf5',
        HELPER: '6a66b70feaf4282eeaab2341c8b08a94b1a524cbb3ced13aa1338cd1534a82c5',
    },
    MULTI: {
        EARLY: '6188e45dbca5d7c9d2648d891f6d3e91d09f1e0f7efba0d11d221bd4ac6fe002',
        MODULE: 'bb5229fda37b9e8eeee562b4042d7564e294a86cc22ba5108a3ac5ad82da4f23',
        HELPER: '2853594445a0c0d79d20c257fc932439b31aa320a2c536c1986be6e22050f37a',
    },
}


def verify_vendor(module, helper, service, profile):
    expected = PAIRS[profile]
    for name, path, wanted in ((MODULE, module, expected[MODULE]),
                               (HELPER, helper, expected[HELPER]), (SERVICE, service, RETIRED)):
        actual = sha(regular(path))
        if actual != wanted:
            raise ValueError(f'{profile}: /vendor/{name} expected {wanted}, found {actual}')
    if profile == MULTI and expected[MODULE].encode() not in helper.read_bytes():
        raise ValueError('Vendor stick loader and module disagree')
    return expected[MODULE]


def verify_tree(root, profile):
    return verify_vendor(root / MODULE, root / HELPER, root / SERVICE, profile)


def verify_ramdisk(entries, required=None):
    def entry(name):
        matches = [n for n in entries if n['name'] == name]
        if len(matches) != 1 or not stat.S_ISREG(matches[0]['mode']) or matches[0]['nlink'] != 1:
            raise ValueError('Missing, duplicate or linked ramdisk entry: ' + name)
        return matches[0]['data']

    calls = [line.strip() for line in entry('init').splitlines() if EARLY.encode() in line]
    if calls != [INVOCATION]:
        raise ValueError('Unknown early stick loader invocation')
    loader = entry(EARLY)
    digest = hashlib.sha256(loader).hexdigest()
    profile = next((k for k, row in PAIRS.items() if digest == row[EARLY]), None)
    if not profile or (required is not None and required != profile):
        raise ValueError('Unexpected or unsupported early stick loader: ' + digest)
    if PAIRS[profile][MODULE].encode() not in loader:
        raise ValueError('Ramdisk stick loader and module disagree')
    return profile


def check_pair(entries, vendor, work, required=None):
    profile = verify_ramdisk(entries, required)
    vendor = regular(vendor).resolve()
    files = []
    for name in (MODULE, HELPER, SERVICE):
        dest = work / Path(name).name
        if dest.exists() or dest.is_symlink():
            raise ValueError('Refuse overwriting a stick verification file')
        run(['debugfs', '-R', f'dump /{name} {dest.name}', vendor], cwd=work)
        files.append(regular(dest))
    actual = verify_vendor(*files, profile)
    return dict(profile=profile, module_sha256=actual, early_sha256=PAIRS[profile][EARLY],
                vendor_helper_sha256=sha(files[1]), legacy_service_retired=True,
                hardware_verified=False)


def check_partitions(boot, vendor, work, required=None):
    boot = regular(boot)
    spec = load('external-inputs.json')['reference_image']
    if boot.stat().st_size > spec['boot']['bytes']:
        raise ValueError('Expected an Android boot partition, not a disk image')
    _, header = read_header(boot)
    with boot.open('rb') as stream:
        stream.seek(component_offsets(header)['ramdisk'])
        compressed = stream.read(header['ramdisk_size'])
    if len(compressed) != header['ramdisk_size']:
        raise ValueError('Truncated boot RAM disk')
    limit = 64 * 1024**2
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as archive:
        data = archive.read(limit+1)
    if len(data) > limit:
        raise ValueError('Unexpected RAM disk size')
    return check_pair(parse(data), vendor, work, required)


def check_image(image, work):
    """Read through vendor only. Full-file identity is checked separately."""
    spec = load('external-inputs.json')['reference_image']
    image = regular(image)
    with image.open('rb') as stream:
        compressed = stream.read(2) == b'\x1f\x8b'
    with (gzip.open(image, 'rb') if compressed else image.open('rb')) as src:
        for name, bounds in [('boot', spec['boot']), ('vendor', spec['ranges']['vendor'])]:
            src.seek(bounds['offset'])
            left = bounds['bytes']
            with (work / (name + '.raw')).open('xb') as out:
                while left:
                    block = src.read(min(left, 1024**2))
                    if not block:
                        raise ValueError('Truncated image in ' + name)
                    sparse_write(out, block)
                    left -= len(block)
                out.truncate(bounds['bytes'])
    return check_partitions(work / 'boot.raw', work / 'vendor.raw', work)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path, help='Local ROC OS .img or .img.gz, standard partition offsets')
    try:
        with tempfile.TemporaryDirectory(prefix='roc-axes-') as directory:
            print(json.dumps(check_image(parser.parse_args().image, Path(directory)), indent=2))
    except (OSError, EOFError, zlib.error, ValueError, RuntimeError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        raise SystemExit(2)
