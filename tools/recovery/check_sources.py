#!/usr/bin/env python3
"""Offline Stage 1 source preflight, with optional Git/image checks and backup.

No build, extraction, Git writes, key access, WSL or connected device required.
Use this script from a trusted source tree. The separate restore_source.py
verifies archives without importing anything from them.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/recovery'))
from restore_source import (HEADER, LIMIT, PANELS, digest, ordinary, read_snapshot, require,
                            source_name, unique)

LOCK = 'build-support/recovery/rc1-stage1.json'
RECEIPT = 'build-support/validation/roc-os-0.0.5-rc1-20261228.json'
COMBO = 'build-support/validation/feedback-combo2-20261228.json'
RELEASE = 'docs/baselines/roc-os-004-20261122/verify-result.json'
FROZEN = 'docs/baselines/h700-v5i-usb-network-20261028/source-lock.json'
PUBLIC = 'build-support/public/source-manifest.json'
BOOT = 'build-support/public/boot-sources.json'
EXTERNAL = 'build-support/public/external-inputs.json'
HANDOFF = 'tools/boot_selector/twelve_model/handoff_fixture.py'
PRODUCT = 'device/roc/roc_os_release_candidate/release_properties.mk'
EXECUTABLE = 'tools/input_profiles/build_digital_triggers.sh'


def read(name, *, panels=False):
    path = ROOT / source_name(name, panels=panels)
    require(ordinary(path).st_size < LIMIT and path.resolve(strict=True) == path,
            f'Unexpected path or size: {name}')
    return path.read_bytes()


def panel_inputs():
    result = {}
    for name, expected in PANELS.items():
        data = read(name, panels=True)
        require(digest(data) == expected, f'Panel SHA-256 mismatch: {name}')
        result[name] = data
    print(f'PANEL_INPUTS_OK files={len(result)}')
    return result


def pin(mapping, name, sha):
    source_name(name)
    require(re.fullmatch('[0-9a-f]{64}', sha) and mapping.setdefault(name, sha) == sha,
            f'Conflicting or invalid SHA-256: {name}')


def decode(data):
    return json.loads(data, object_pairs_hook=unique)


def collect():
    """Expand the three existing locks. Never learn a missing hash from disk."""
    lock_bytes = read(LOCK)
    lock = decode(lock_bytes)
    require(lock['schema'] == 1 and lock['checkpoint'] == 'stage1-20261229'
            and set(lock['anchors']) == {RECEIPT, FROZEN}, 'Unexpected Stage 1 lock format')
    expected = {}
    bodies = {LOCK: lock_bytes}
    for name, sha in lock['anchors'].items():
        pin(expected, name, sha)
    for name, sha in lock['additional_sha256'].items():
        pin(expected, name, sha)
    alternate = lock['checkout_sha256']

    def checked(name):
        if name not in bodies:
            data = read(name)
            require(digest(data) in (expected[name], alternate.get(name)),
                    f'Source SHA-256 mismatch: {name}')
            bodies[name] = data
        return bodies[name]

    receipt = decode(checked(RECEIPT))
    rc = receipt['source_sha256']
    require(receipt['version'] == '0.0.5-rc1' and len(rc) == 39, 'Unexpected RC1 identity')
    for name, sha in rc.items():
        pin(expected, name, sha)
    frozen = decode(checked(FROZEN))['files']
    public = decode(checked(PUBLIC))
    inherited = set(rc)
    for entry in frozen.values():
        name = entry['repository_path']
        pin(expected, name, entry['sha256'])
        inherited.add(name)
        require(len(checked(name)) == entry['bytes'], f'Frozen source size mismatch: {name}')
    repository = set()
    for entry in public['files']:
        if entry['input']['kind'] == 'repository':
            name = entry['input']['path']
            pin(expected, name, entry['sha256'])
            repository.add(name)
            inherited.add(name)
    require((len(frozen), len(repository), len(inherited)) == (364, 632, 741)
            and public['statistics']['input_kinds'] == {'repository': 641, 'source': 1125, 'image': 8},
            'Unexpected public or frozen source inventory')
    require(not (inherited & alternate.keys()) and not (inherited & lock['additional_sha256'].keys())
            and not (alternate.keys() - expected.keys()) and LOCK not in expected
            and {BOOT, EXTERNAL, HANDOFF, EXECUTABLE} <= expected.keys()
            and len(expected) == lock['source_files'], 'Unexpected lock coverage or alternate digest')
    for name in expected:
        checked(name)

    # Check the exact staged files and all copy dependencies with the public
    # validator. Its scope deliberately excludes the BSP and image bodies.
    sys.path.insert(0, str(ROOT / 'tools/public_build'))
    from boot_sources import BootSources, GROW_ENTRY
    from validate_manifest import validate
    result = validate(ROOT / PUBLIC, ROOT)
    require(result['source_manifest_sha256'] == rc[PUBLIC], 'Public manifest changed during validation')
    boot = BootSources(ROOT)
    require(boot.digest == expected[BOOT] and boot.external_digest == expected[EXTERNAL]
            and boot.final[GROW_ENTRY] == rc['tools/source64/storage/grow_userdata.sh'],
            'Mismatched boot or external input lock')
    require(digest(bodies[HANDOFF]).encode() in bodies[HANDOFF.replace('handoff_fixture',
                                                                      'verify_final_handoff')],
            'Handoff fixture differs from the verified loader')
    require(b'ROC_OS_VERSION := 0.0.5-rc1' in bodies['android/h700-android10/' + PRODUCT].splitlines()
            and b'override BUILD_DISPLAY_ID := ROC_OS_ARM64_ver0.0.4-community'
            in bodies['build-support/public/overlay/' + PRODUCT].splitlines(),
            'RC1 and community product identity mismatch')
    images = {'rc1': receipt['images'][0], 'combo2': decode(bodies[COMBO])['images'][0],
              'release004': decode(bodies[RELEASE]), 'reference': decode(bodies[EXTERNAL])['reference_image']}
    require(images['rc1']['parent_sha256'] == images['combo2']['sha256'], 'Wrong RC1 parent')
    print(f'SOURCES_OK rc1={len(rc)} frozen={len(frozen)} public_unique={len(repository)} '
          f'public_targets={result["files"]} additional={len(lock["additional_sha256"])} '
          f'unique={len(expected)} boot={len(boot.final)} lock_sha256={digest(lock_bytes)}')
    return lock, bodies, images


def git_status(names, strict=False):
    def git(*args, data=None):
        return subprocess.check_output(['git', '--no-optional-locks', '--no-replace-objects',
                                        '-C', str(ROOT), *args], input=data,
                                       env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'))

    require(Path(git('rev-parse', '--show-toplevel').decode().strip()).resolve() == ROOT,
            'Git check must target the project root')
    head = git('rev-parse', 'HEAD').decode().strip()
    tracked = set(git('ls-files', '-z').decode().split('\0'))
    changed = set(git('diff', '--no-ext-diff', '--name-only', '-z', head).decode().split('\0'))
    missing, modified = set(names) - tracked, set(names) & changed
    print(f'GIT head={head} not_tracked={len(missing)} modified={len(modified)}')
    if not strict:
        return
    if missing or modified:
        for name in sorted(missing | modified):
            print('UNTRACKED' if name in missing else 'MODIFIED', name)
        raise ValueError('Source checkpoint is not completely represented by HEAD')
    # A clean diff can hide assume-unchanged paths or mode changes on Windows.
    # Hash the actual checkout using Git's EOL rules, without writing objects.
    entries = {}
    for row in git('ls-tree', '-r', '-z', head).split(b'\0'):
        if row:
            meta, path = row.split(b'\t', 1)
            entries[path] = meta.split()
    paths = sorted(names)
    data = ''.join(name + '\n' for name in paths).encode()
    ids = git('hash-object', '--stdin-paths', data=data).splitlines()
    require(len(ids) == len(paths), 'Incomplete Git object list')
    for name, oid in zip(paths, ids):
        mode = b'100755' if name == EXECUTABLE else b'100644'
        require(entries.get(name.encode()) == [mode, b'blob', oid],
                f'Git HEAD bytes or file mode mismatch: {name}')
    require(git('rev-parse', 'HEAD').decode().strip() == head, 'HEAD changed during validation')
    print(f'COMMITTED_INPUTS_OK files={len(paths)}')


def check_image(path, spec, *, archive=False):
    kind = 'Source archive' if archive else 'Image'
    require(ordinary(path).st_size == spec['bytes'], f'{kind} byte count differs: {path}')
    sha = hashlib.sha256()
    with path.open('rb') as source:
        while block := source.read(1024**2):
            sha.update(block)
            time.sleep(0.005)
    require(sha.hexdigest() == spec['sha256'], f'{kind} SHA-256 mismatch: {path}')
    print('SOURCE_ARCHIVE_OK' if archive else 'COMPRESSED_IMAGE_OK',
          path.name, spec['bytes'], sha.hexdigest())


def installed_images(images):
    """Follow the author's exact RC1 package and verification lookup rules."""
    for key in ('release004', 'combo2', 'rc1'):
        spec = images[key]
        name = spec['artifact']
        require(re.fullmatch(r'ROC_OS_ARM64_ver[0-9a-z.-]+\.img\.gz', name),
                'Unexpected local image name')
        directory = 'roc-os-0.0.4-20261122' if key == 'release004' else 'roc-feedback-*'
        for path in sorted((ROOT / 'out').glob(directory + '/' + name)):
            if path.is_symlink() or not path.is_file() or path.resolve() != path:
                continue
            try:
                check_image(path, spec)
            except ValueError:
                continue
            break
        else:
            raise ValueError(f'No matching gzip in out/{directory}/{name}')


def check_bsp(root, manifest):
    """Verify terminal copy sources and base checks in an unpacked BSP, before signing."""
    from common import bsp_input, sha
    root = root.resolve(strict=True)
    bsp_input(root, 'build/envsetup.sh')
    targets = {entry['path'] for entry in manifest['files']}
    required = dict(manifest['base_checks'])
    leaves = set()
    # validate_manifest.validate has already checked hash and byte equality
    # along every copy edge, including chains and repository/image origins.
    for entry in manifest['files']:
        item = entry['input']
        if item['kind'] == 'source' and item['path'] not in targets:
            name = item['path']
            require(required.setdefault(name, entry['sha256']) == entry['sha256'],
                    f'Conflicting BSP source digest: {name}')
            leaves.add(name)
    errors = []
    for name, expected in sorted(required.items()):
        try:
            path = bsp_input(root, name)
            if sha(path) != expected:
                errors.append('changed ' + name)
        except (OSError, ValueError) as exc:
            errors.append(f'unavailable {name} ({exc})')
    require(not errors, f'BSP mismatch ({len(errors)}/{len(required)}):\n' + '\n'.join(errors))
    print(f'BSP_INPUTS_OK base_checks={len(manifest["base_checks"])} copy_sources={len(leaves)}')


def snapshot(path, lock, bodies):
    """Include only named, reviewed inputs. Never walk out/, a Git index or the worktree."""
    sidecar = path.with_suffix('.zip.sha256')
    require(path.suffix == '.zip' and not os.path.lexists(sidecar), 'Choose a new ZIP and sidecar')
    ordinary(path.absolute().parent, directory=True)
    sources = dict(bodies)
    for name in lock['companion_files']:
        require(name not in sources, f'Duplicate companion: {name}')
        sources[name] = read(name)
    records = {}
    for name, data in sorted(sources.items()):
        require(not re.search(rb'-----BEGIN [^\n-]*PRIVATE KEY-----', data),
                f'Unexpected key material: {name}')
        records[name] = {'bytes': len(data), 'sha256': digest(data),
                         'mode': '100755' if name == EXECUTABLE else '100644'}
    header = dict(schema=1, checkpoint=lock['checkpoint'], base_commit=lock['base_commit'], files=records)
    encoded = json.dumps(header, sort_keys=True, indent=2).encode() + b'\n'
    require(sum(map(len, sources.values())) + len(encoded) <= LIMIT, 'Source snapshot too large')
    with zipfile.ZipFile(path, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for name in [*records, HEADER]:
            item = zipfile.ZipInfo(name, (2026, 12, 29, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100600 << 16
            z.writestr(item, encoded if name == HEADER else sources[name],
                       compress_type=zipfile.ZIP_DEFLATED, compresslevel=1)
    sha = digest(path.read_bytes())
    restored, contents = read_snapshot(path, sha)
    require(contents == sources and restored == header, 'Snapshot readback mismatch')
    with sidecar.open('x', encoding='utf-8', newline='\n') as dst:
        dst.write(f'{sha}  {path.name}\n')
    print('SNAPSHOT_VERIFIED', path.name, len(records), 'files', sha)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    git = parser.add_mutually_exclusive_group()
    git.add_argument('--git', action='store_true', help='report local differences from HEAD')
    git.add_argument('--require-committed', action='store_true', help='fail on missing or modified Git inputs')
    parser.add_argument('--snapshot', type=Path, metavar='NEW_ZIP', help='create a private source archive')
    parser.add_argument('--panels', action='store_true',
                        help='check and include the four local RC1 panel fixtures if making a snapshot')
    parser.add_argument('--bsp', type=Path, metavar='ANDROID_ROOT',
                        help='check public copy inputs in an unpacked Linux BSP without signing keys')
    parser.add_argument('--installed-images', action='store_true',
                        help='check 0.0.4, combo2 and RC1 in the actual authoring lookup locations')
    for item in ('android', 'longan'):
        parser.add_argument('--' + item, type=Path, metavar='TAR_GZ', help='check the external source archive')
    for item in ('reference', 'release004', 'combo2', 'rc1'):
        parser.add_argument('--' + item, type=Path, metavar='IMG_GZ', help='also check compressed bytes')
    args = parser.parse_args()
    lock, bodies, images = collect()
    if args.git or args.require_committed:
        git_status(bodies, args.require_committed)
    if args.panels:
        bodies.update(panel_inputs())
    if args.bsp:
        check_bsp(args.bsp, decode(bodies[PUBLIC]))
    if args.installed_images:
        installed_images(images)
    archives = {spec['name']: spec for spec in decode(bodies[EXTERNAL])['source_archives']}
    for key in ('android', 'longan'):
        if file := getattr(args, key):
            check_image(file, archives[key + '.tar.gz'], archive=True)
    for key, spec in images.items():
        if file := getattr(args, key):
            check_image(file, spec)
    if args.snapshot:
        snapshot(args.snapshot, lock, bodies)
    print('No Android build, signing, hardware or raw IMG validation performed.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, TypeError, OSError, KeyError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f'ERROR: {exc}')
