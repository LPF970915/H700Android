"""Optional read-only 0.0.1 integration test. Only temporary files are created."""
from pathlib import Path
import gzip
import hashlib
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boot_sources import BootSources, GROW_ENTRY, require_extraction
from common import BSP_LINKS, bsp_input, inside, load, require_hash, run
import extract
import keys
import pack
import prepare
import record_build


def ramdisk(boot):
    _, header = pack.read_header(boot)
    with boot.open('rb') as stream:
        stream.seek(pack.component_offsets(header)['ramdisk'])
        data = stream.read(header['ramdisk_size'])
    return pack.parse(gzip.decompress(data))


def stage_bsp_subset(original, temp, inputs, manifest):
    """Use private copies of referenced BSP files. Never prepare the caller's BSP."""
    source, signing = temp / 'android', temp / 'test-keys'
    targets = {e['path'] for e in manifest['files']}
    leaves = {e['input']['path'] for e in manifest['files'] if e['input']['kind'] == 'source'}
    for name in sorted((leaves - targets) | manifest['base_checks'].keys() | {'build/envsetup.sh'}):
        real = bsp_input(original, name)
        copy = inside(source, name)
        if (original / name).is_symlink():
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.symlink_to(BSP_LINKS[name])
            copy = copy.parent / BSP_LINKS[name]
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(real, copy)
    # Never sign any artifact or open the builder's real key directory.
    old_mask = os.umask(0o077)
    try:
        keys.create(signing)
    finally:
        os.umask(old_mask)
    prepare.prepare(source, inputs, signing)
    if (source / '.roc-public').exists():
        raise AssertionError('Plan changed the sandbox')
    prepare.prepare(source, inputs, signing, apply=True)
    receipt = record_build.prepared_receipt(source)
    if receipt['files'] != len(targets) or receipt['private_keys_copied'] is not False:
        raise AssertionError('Incomplete staged overlay or unexpected signing material')
    for name, sha in manifest['base_checks'].items():
        if name in targets:
            require_hash(inside(source / '.roc-public/before', name), sha)
    print('STAGED_AND_READ_BACK', len(targets), 'targets on a temporary BSP subset', flush=True)


@unittest.skipUnless(os.environ.get('H700_TEST_REFERENCE_IMAGE'), 'requires pinned 0.0.1 image on Linux')
class ReferenceImageTest(unittest.TestCase):
    def test_extraction_and_boot_readback(self):
        sources = BootSources()
        spec = load('external-inputs.json')['reference_image']
        with tempfile.TemporaryDirectory(prefix='h700-public-') as temp:
            inputs, work = Path(temp) / 'inputs', Path(temp) / 'boot'
            extract.extract(Path(os.environ['H700_TEST_REFERENCE_IMAGE']), inputs)
            manifest = load('source-manifest.json')
            receipt = require_extraction(inputs, spec, manifest, sources)
            self.assertEqual(len(receipt['files']), 8)
            self.assertFalse((inputs / 'userdata.raw').exists())
            before = ramdisk(inputs / 'boot.raw')
            sources.verify(before, final=False)
            work.mkdir()
            # Exercise debugfs and the real helper injection path. The pinned
            # ramdisk supplies the three fixture ELFs, not a fresh Android build.
            fixture = Path(temp) / 'fixture'
            binaries = fixture / 'system/bin'
            binaries.mkdir(parents=True)
            nodes = {e['name']: e['data'] for e in before}
            for name in ('roc-grow-userdata-gpt', 'e2fsck_static', 'roc-resize2fs-static'):
                (binaries / name).write_bytes(nodes['grow/' + name])
            system = Path(temp) / 'fixture.ext4'
            with system.open('xb') as stream:
                stream.truncate(64 * 1024**2)
            run(['mke2fs', '-q', '-t', 'ext4', '-d', fixture, system])
            prefix, digest = pack.boot_prefix(inputs, system, work, sources)
            self.assertEqual(prefix.stat().st_size, spec['ranges']['prefix']['bytes'])
            self.assertEqual(digest, sources.final[GROW_ENTRY])
            self.assertNotEqual(digest, sources.archive[GROW_ENTRY])
            with prefix.open('rb') as stream:
                stream.seek(spec['boot']['offset'])
                boot = Path(temp) / 'readback.raw'
                boot.write_bytes(stream.read(spec['boot']['bytes']))
            after = ramdisk(boot)
            sources.verify(after, final=True)
            self.assertEqual([e['name'] for e in before], [e['name'] for e in after])
            for old, new in zip(before, after):
                if old['name'] == GROW_ENTRY:
                    self.assertEqual(hashlib.sha256(new['data']).hexdigest(), digest)
                    self.assertEqual(new['data'], pack.grow_script())
                elif old['name'] in ('grow/roc-grow-userdata-gpt', 'grow/e2fsck_static',
                                     'grow/roc-resize2fs-static'):
                    self.assertEqual(old['data'], new['data'])
                    self.assertEqual((new['mode'], new['uid'], new['gid']), (0o100755, 0, 0))
                else:
                    self.assertEqual(old, new)
            print('BOOT_READBACK_OK', len(after), 'members', digest, flush=True)
            if bsp := os.environ.get('H700_TEST_BSP_ROOT'):
                stage_bsp_subset(Path(bsp).resolve(strict=True), Path(temp), inputs, manifest)


if __name__ == '__main__':
    unittest.main()
