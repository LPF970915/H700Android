#!/usr/bin/env python3
"""Verify or restore a trusted H700 source snapshot. Python 3.10+, stdlib only.

Never import code from the archive. Take the expected SHA-256 from a separate
trusted record. Restore only into a *new* directory under an existing parent.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import zipfile


HEADER = 'H700-SOURCE.json'
LIMIT = 64 * 1024**2
LEGACY = {
    'out/test6-fastboot-readonly-20261116/independent-final-handoff-v4/audit.py',
    'out/boot-selector-integration-20261114/actual-uboot-parser-v1/probe.py',
    'out/boot-selector-integration-20261114/actual-uboot-parser-v1/real_fdt_probe.py',
}
# Optional offline panel evidence. These four local files are never in the
# public repository, and no other output is eligible for a Stage 1 snapshot.
PANELS = {
    'out/roc-os-h700-universal-rg35xxh-20261107/toc/16793600-u-boot.bin':
        'a11271e1276173cee48bd5705d068fd8446cfc0ffb43fca70b3b6808c2e9d0db',
    'out/rg34xx-boot-analysis-20261114/twelve-uboot-streams-20261116-v1/tables.json':
        'be67cd4f51b6216f22645ab636b38c1f97a02e01a0d1aaca011dd0c538c368d3',
    'out/twelve-model-panel-programs-20261117-v7/uboot.panel.elf':
        '747fd9a2d66d34c78e1b212ad3b04ca464d375b05b8832624f018229ccfa28e6',
    'out/twelve-model-panel-programs-20261117-v7/kernel.panel.elf':
        '93f07fa1aa3c31ad31181c64f788d97accd0d8da8a4a9f27fd85c0453c0e0822',
}
TOP_FILES = {'.gitattributes', '.gitignore', 'AGENTS.md', 'README.md', 'README.en.md'}
TOP_DIRS = {'tools', 'android', 'docs', 'build-support', '.github'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unique(pairs):
    value = dict(pairs)
    require(len(value) == len(pairs), 'Duplicate JSON key')
    return value


def component(name):
    require(name and name[-1] not in '. ' and not re.search(r'[\x00-\x1f<>:"\\|?*/]', name)
            and not re.fullmatch(r'(?i:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³])',
                                 name.split('.')[0].rstrip())
            and name.casefold() != '.git', f'Unsafe path component: {name!r}')


def source_name(name, historical=False, panels=False):
    require(isinstance(name, str), 'Expected source path string')
    parts = name.split('/')
    for part in parts:
        component(part)
    require(name in TOP_FILES or (len(parts) > 1 and parts[0] in TOP_DIRS)
            or (historical and name in LEGACY)
            or (panels and not historical and name in PANELS), f'Outside source scope: {name}')
    require(not name.lower().endswith(('.pem', '.pk8', '.jks', '.keystore', '.p12', '.key',
                                      '.log', '.img', '.img.gz', '.vhdx', '.zip')),
            f'Unexpected private or generated input: {name}')
    return name


def ordinary(path, directory=False):
    info = path.lstat()
    require((stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode)
            and not (getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT),
            f'Expected ordinary non-linked path: {path}')
    return info


def read_snapshot(archive, expected):
    require(re.fullmatch('[0-9a-f]{64}', expected), 'Supply a trusted lowercase SHA-256')
    require(ordinary(archive).st_size <= LIMIT, 'Source archive too large')
    data = archive.read_bytes()
    require(digest(data) == expected, 'Archive SHA-256 mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries = z.infolist()
        require(1 < len(entries) <= 4096 and sum(e.file_size for e in entries) <= LIMIT,
                'Unexpected archive size or entry count')
        names = set()
        for e in entries:
            name = e.filename
            require(e.orig_filename == name and not e.is_dir() and not e.flag_bits & 1
                    and stat.S_IFMT(e.external_attr >> 16) in (0, stat.S_IFREG)
                    and e.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                    f'Invalid member: {name!r}')
            require(name.casefold() not in names, f'Duplicate member: {name!r}')
            names.add(name.casefold())
        info = json.loads(z.read(HEADER), object_pairs_hook=unique)
        require(isinstance(info, dict) and set(info) == {'schema', 'checkpoint', 'files', 'base_commit'}
                and type(info['schema']) is int and info['schema'] == 1
                and re.fullmatch('[0-9a-f]{40}', info['base_commit'])
                and info['checkpoint'] in ('pre-stage1-20261229', 'stage1-20261229'),
                'Unrecognized snapshot header')
        historical = info['checkpoint'].startswith('pre-')
        files = info['files']
        require(isinstance(files, dict) and HEADER not in files
                and set(z.namelist()) == set(files) | {HEADER}, 'Unexpected or missing members')
        panel_files = files.keys() & PANELS.keys()
        require(not panel_files or panel_files == PANELS.keys(), 'Incomplete panel fixture set')
        bodies = {}
        for name, record in files.items():
            source_name(name, historical, panels=bool(panel_files))
            parts = name.casefold().split('/')
            require(not any('/'.join(parts[:n]) in names for n in range(1, len(parts))),
                    f'File/directory collision: {name}')
            require(isinstance(record, dict) and set(record) == {'bytes', 'sha256', 'mode'}
                    and record['mode'] in ('100644', '100755') and type(record['bytes']) is int
                    and record['bytes'] == z.getinfo(name).file_size, f'Bad file metadata: {name}')
            data = z.read(name)
            require(len(data) == record['bytes'] and digest(data) == record['sha256'],
                    f'Source SHA-256 mismatch: {name}')
            if name in PANELS:
                require(record['sha256'] == PANELS[name], f'Panel SHA-256 mismatch: {name}')
            bodies[name] = data
    return info, bodies


def restore(folder, info, bodies):
    folder = folder.absolute()
    component(folder.name)
    for parent in folder.parents:
        ordinary(parent, directory=True)
    require(folder.parent.resolve(strict=True) == folder.parent, 'Use a direct restore directory')
    folder.mkdir(mode=0o700)  # Always exclusive. No extraction into a pre-existing tree.
    for name, data in bodies.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        require(target.parent.resolve(strict=True) == target.parent, f'Redirected directory: {name}')
        with target.open('xb') as stream:
            stream.write(data)
        ordinary(target)
        mode = int(info['files'][name]['mode'], 8) & 0o777
        if os.name == 'posix':
            target.chmod(mode)
            require(stat.S_IMODE(target.stat().st_mode) == mode, f'Wrong restore mode: {name}')
        require(target.read_bytes() == data, f'Restore readback failed: {name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--sha256', required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--verify', action='store_true')
    action.add_argument('--restore', type=Path, metavar='NEW_DIRECTORY')
    args = parser.parse_args()
    info, bodies = read_snapshot(args.archive, args.sha256)
    if args.restore:
        restore(args.restore, info, bodies)
    print('RESTORED' if args.restore else 'VERIFIED', info['checkpoint'], len(bodies), 'files',
          args.sha256)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, TypeError, OSError, KeyError, zipfile.BadZipFile, RuntimeError) as exc:
        sys.exit(f'ERROR: {exc}')
