"""Separate immutable 0.0.1 ramdisk inputs from the reviewed build outputs."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import re

from common import REPO, regular, require_manifest_binding, sha

GROW_ENTRY = 'grow/grow-userdata.sh'
PATHS = {
    'init': 'tools/release/user_boot_init_h700_display.sh',
    'grow/h700-optional-axes.sh': 'tools/release/h700_optional_axes.sh',
    GROW_ENTRY: 'tools/source64/storage/grow_userdata.sh',
    'grow/prepare-android-dev-bootfix1.sh': 'tools/release/prepare_android_dev_bootfix1.sh',
}


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('Duplicate field in public build JSON')
    return result


def source_file(root, name):
    path = regular(root / name)
    if path.resolve() != path:
        raise ValueError(f'Linked boot source path: {name}')
    return path


def check_script(path, expected):
    data = regular(path).read_bytes()
    if not data.startswith(b'#!/bin/sh\n') or b'\r' in data or b'\0' in data or not data.endswith(b'\n'):
        raise ValueError(f'Invalid early boot script: {path}')
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f'Boot source SHA256 mismatch: {path}')
    return data


class BootSources:
    def __init__(self, root=REPO):
        root = Path(root).resolve()
        raw = source_file(root, 'build-support/public/boot-sources.json').read_bytes()
        table = json.loads(raw, object_pairs_hook=unique_fields)
        if (not isinstance(table, dict) or set(table) != {'schema', 'files'}
                or type(table['schema']) is not int or table['schema'] != 2
                or not isinstance(table['files'], list)):
            raise ValueError('Expected boot-sources schema 2')
        self.digest = hashlib.sha256(raw).hexdigest()
        self.archive = {}
        self.final = {}
        for item in table['files']:
            name = item.get('archive_name') if isinstance(item, dict) else None
            if not isinstance(name, str) or name not in PATHS or name in self.archive:
                raise ValueError(f'Unexpected or duplicate boot source: {name!r}')
            fields = {'archive_name', 'repository_path', 'archive_sha256'}
            if name == GROW_ENTRY:
                fields.add('replacement_sha256')
            if set(item) != fields or item['repository_path'] != PATHS[name]:
                raise ValueError(f'Wrong boot source fields or path: {name}')
            for field in fields & {'archive_sha256', 'replacement_sha256'}:
                if not isinstance(item[field], str) or not re.fullmatch('[0-9a-f]{64}', item[field]):
                    raise ValueError(f'Invalid {field}: {name}')
            self.archive[name] = item['archive_sha256']
            self.final[name] = item.get('replacement_sha256', item['archive_sha256'])
            if name == GROW_ENTRY and self.archive[name] == self.final[name]:
                raise ValueError('The reference and replacement grow scripts must have distinct pins')
        if self.archive.keys() != PATHS.keys():
            raise ValueError('Incomplete boot source list')
        for name, expected in self.final.items():
            check_script(source_file(root, PATHS[name]), expected)
        self.external_digest = sha(source_file(root, 'build-support/public/external-inputs.json'))

    def binding(self):
        return {'boot_sources_sha256': self.digest, 'external_inputs_sha256': self.external_digest}

    def require_receipt(self, receipt):
        if (not isinstance(receipt, dict) or receipt.get('passed') is not True
                or any(receipt.get(k) != v for k, v in self.binding().items())):
            raise ValueError('Missing or stale boot/external input binding; extract and prepare afresh')

    def verify(self, entries, *, final):
        expected = self.final if final else self.archive
        seen = set()
        for entry in entries:
            name = entry['name']
            path = PurePosixPath(name)
            if (name in seen or path.is_absolute() or '..' in path.parts
                    or path.as_posix() != name or any(c in name for c in '\\\0\r\n')):
                raise ValueError(f'Duplicate or unsafe boot archive member: {name}')
            seen.add(name)
            if name not in expected:
                continue
            if (entry['mode'], entry['uid'], entry['gid'], entry['nlink']) != (0o100755, 0, 0, 1):
                raise ValueError(f'Invalid boot script mode, owner or link count: {name}')
            if hashlib.sha256(entry['data']).hexdigest() != expected[name]:
                which = 'rebuilt' if final else 'reference'
                raise ValueError(f'Wrong {which} boot script SHA256: {name}')
        if missing := expected.keys() - seen:
            raise ValueError('Missing boot script: ' + ', '.join(sorted(missing)))


def require_extraction(inputs, spec, manifest, sources):
    receipt = json.loads(regular(inputs / 'extraction.json').read_bytes(), object_pairs_hook=unique_fields)
    require_manifest_binding(receipt)
    sources.require_receipt(receipt)
    expected = {e['path']: e['sha256'] for e in manifest['files'] if e['input']['kind'] == 'image'}
    if (receipt.get('image_sha256') != spec['sha256'] or receipt.get('raw_sha256') != spec['raw_sha256']
            or receipt.get('userdata_extracted') is not False
            or receipt.get('physical_device_accessed') is not False or receipt.get('files') != expected):
        raise ValueError('Verified reference-image extraction is required')
    return receipt
