"""Identify an official 0.0.4, release candidate or test image without touching a card.

Use a trusted checkout. Never use a checksum supplied alongside an unknown download.
Only accepts regular .img.gz / .img files and the standalone offline check APK.
"""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import zlib

ROOT = Path(__file__).resolve().parents[2]
CHUNK = 4 * 1024 * 1024
RC_REPORT = 'roc-os-0.0.5-rc1-20261228.json'
RC_VERSION = '0.0.5-rc1'
TEST_REPORTS = ('feedback-20261226.json', 'feedback-combo-20261227.json',
                'feedback-combo2-20261228.json', RC_REPORT)


def catalog():
    release = json.loads((ROOT/'build-support/releases/0.0.4.json').read_bytes())
    if release['release_kind'] != 'official' or release['version'] != '0.0.4':
        raise ValueError('Unexpected reference release')
    entries = [release]
    candidate = None
    # Only explicit, reviewed receipts. Never learn a hash from the input
    # directory, from a nearby sidecar or from an arbitrary validation file.
    for receipt in TEST_REPORTS:
        tests = json.loads((ROOT/'build-support/validation'/receipt).read_bytes())
        if (tests['schema'] != 1 or tests['base_release'] != release['version']
                or tests['release_approved'] is not False):
            raise ValueError('Unexpected reference catalog')
        if receipt == RC_REPORT:
            candidate, = tests['images']
            display = 'ROC_OS_ARM64_ver' + RC_VERSION
            expected = {'ro.roc.os.version': RC_VERSION, 'ro.build.display.id': display}
            if (tests['version'] != RC_VERSION or tests['release_kind'] != 'release candidate'
                    or candidate['artifact'] != display + '.img.gz'
                    or tests['delta']['properties'] != expected
                    or tests['independent_extraction']['passed'] is not True):
                raise ValueError('Unexpected release candidate')
        entries.extend(tests['images'])
        if 'tool' in tests:
            entries.append(tests['tool'])
    result = {}
    for entry in entries:
        name = entry['artifact']
        if (not isinstance(name, str) or not re.fullmatch(r'ROC_[A-Za-z0-9_.-]+\.(img\.gz|apk)', name)
                or name in result):
            raise ValueError('Invalid catalog name')
        image = name.endswith('.img.gz')
        if image != ('raw_bytes' in entry) or image != ('raw_sha256' in entry):
            raise ValueError('Invalid catalog type')
        for prefix in (('', 'raw_') if image else ('',)):
            length, pin = entry[prefix+'bytes'], entry[prefix+'sha256']
            if (type(length) is not int or length <= 0 or not isinstance(pin, str)
                    or not re.fullmatch('[0-9a-f]{64}', pin)):
                raise ValueError('Invalid catalog length or digest')
        status = 'official' if entry is release else 'unpublished test'
        if entry is candidate:
            status = 'unpublished release candidate'
        result[name] = (entry, status)
    return result


def check_stream(stream, length, expected):
    remaining = length
    digest = hashlib.sha256()
    while remaining:
        chunk = stream.read(min(CHUNK, remaining))
        if not chunk:
            raise ValueError('File ended early')
        remaining -= len(chunk)
        digest.update(chunk)
    if stream.read(1):
        raise ValueError('Excess data')
    if digest.hexdigest() != expected:
        raise ValueError('SHA-256 mismatch')


def check(file, entries, *, full=False, capacity=None):
    raw = file.name.endswith('.img')
    reference = file.name+'.gz' if raw else file.name
    if reference not in entries:
        raise ValueError('Unknown name. Keep the exact original filename')
    entry, status = entries[reference]
    if capacity is not None and ('raw_bytes' not in entry or capacity <= 0):
        raise ValueError('Capacity must be a positive byte count for an image')
    info = file.lstat()
    if not stat.S_ISREG(info.st_mode) or file.is_symlink():
        raise ValueError('Select a regular local file')
    prefix = 'raw_' if raw else ''
    length, sha = entry[prefix+'bytes'], entry[prefix+'sha256']
    if info.st_size != length:
        raise ValueError(f'File size mismatch. Expected {length} bytes')
    with file.open('rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size != length:
            raise ValueError('Unexpected file type or length')
        check_stream(stream, length, sha)
        # Only decompress a known, intact archive. Limit reads to the expected size plus one.
        if full and not raw and 'raw_bytes' in entry:
            stream.seek(0)
            with gzip.GzipFile(fileobj=stream) as reader:
                check_stream(reader, entry['raw_bytes'], entry['raw_sha256'])
        after = os.fstat(stream.fileno())
        if (before.st_mtime_ns != after.st_mtime_ns or before.st_size != after.st_size
                or not os.path.samestat(after, file.lstat())):
            raise ValueError('File changed during verification')
    lines = [f'SHA-256 OK  {sha}  {file.name} ({status})']
    if 'raw_bytes' in entry:
        size = entry['raw_bytes']
        lines.append(f'Minimum capacity {size:,} bytes')
        if full and not raw:
            lines.append('Decompressed SHA-256 OK  '+entry['raw_sha256'])
        if capacity is not None:
            if capacity < size:
                raise ValueError(f'Card too small by {size-capacity:,} bytes. Minimum {size:,}')
            lines.append(f'Capacity margin {capacity-size:,} bytes')
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', type=Path)
    parser.add_argument('--full', action='store_true', help='also hash the unpacked image in memory, in chunks')
    parser.add_argument('--capacity-bytes', type=int, help='known card size in bytes, never a device path')
    args = parser.parse_args()
    try:
        print(check(args.file, catalog(), full=args.full, capacity=args.capacity_bytes))
    except (ValueError, KeyError, OSError, EOFError, zlib.error) as error:
        print('STOP - '+str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
