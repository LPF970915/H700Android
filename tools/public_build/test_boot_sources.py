"""Offline regression checks for the reference/archive vs. replacement pins."""
from pathlib import Path
from unittest.mock import patch
import hashlib
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boot_sources import BootSources, PATHS, GROW_ENTRY, require_extraction
import common
import extract
import pack
import prepare
import record_build


@unittest.skipUnless(os.name == 'posix', 'POSIX BSP symlinks require a Linux checkout')
class BspLinksTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def test_only_known_bsp_links(self):
        self.assertEqual(len(common.BSP_LINKS), 3)
        for name, target in common.BSP_LINKS.items():
            path = self.root / name
            real = path.parent / target
            real.parent.mkdir(parents=True, exist_ok=True)
            real.write_bytes(b'expected')
            path.symlink_to(target)
            self.assertEqual(common.bsp_input(self.root, name), real)
            with self.assertRaises(ValueError):
                common.regular(path)
            with self.assertRaisesRegex(ValueError, 'SHA256 mismatch'):
                common.require_hash(common.bsp_input(self.root, name), '0' * 64)
            path.unlink()
            path.symlink_to(real)
            with self.assertRaisesRegex(ValueError, 'Unexpected BSP link'):
                common.bsp_input(self.root, name)

    def test_wrong_dangling_and_nested_bsp_links(self):
        name = 'build/envsetup.sh'
        path = self.root / name
        real = path.parent / 'make/envsetup.sh'
        real.parent.mkdir(parents=True)
        path.symlink_to('make/envsetup.sh')
        with self.assertRaises(OSError):
            common.bsp_input(self.root, name)
        copy = self.root / 'copy'
        copy.write_bytes(b'expected')
        real.symlink_to(copy)
        with self.assertRaisesRegex(ValueError, 'Linked BSP'):
            common.bsp_input(self.root, name)
        path.unlink()
        path.symlink_to('../../elsewhere')
        with self.assertRaisesRegex(ValueError, 'escapes root'):
            common.bsp_input(self.root, name)
        other = self.root / 'other'
        other.symlink_to('copy')
        with self.assertRaisesRegex(ValueError, 'Unexpected BSP link'):
            common.bsp_input(self.root, 'other')


class BootPinsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.manifest = self.root / 'build-support/public/boot-sources.json'
        self.manifest.parent.mkdir(parents=True)
        self.manifest.with_name('external-inputs.json').write_bytes(b'{}')
        self.original = b'#!/bin/sh\n# original\n'
        self.replacement = b'#!/bin/sh\n# replacement\n'
        self.old = hashlib.sha256(self.original).hexdigest()
        self.new = hashlib.sha256(self.replacement).hexdigest()
        self.table = {'schema': 2, 'files': []}
        self.entries = []
        for name, filename in PATHS.items():
            item = dict(archive_name=name, repository_path=filename, archive_sha256=self.old)
            dest = self.root / filename
            dest.parent.mkdir(parents=True, exist_ok=True)
            if name == GROW_ENTRY:
                self.grow = item
                item['replacement_sha256'] = self.new
                dest.write_bytes(self.replacement)
            else:
                dest.write_bytes(self.original)
            self.table['files'].append(item)
            self.entries.append(dict(name=name, data=self.original, uid=0, gid=0, nlink=1, mode=0o100755))
        self.write_table()

    def write_table(self):
        self.manifest.write_bytes(json.dumps(self.table).encode())

    def test_two_distinct_pins_and_wrong_direction(self):
        sources = BootSources(self.root)
        sources.verify(self.entries, final=False)
        with self.assertRaisesRegex(ValueError, 'rebuilt'):
            sources.verify(self.entries, final=True)
        with patch.object(pack, 'GROW_SOURCE', self.root / PATHS[GROW_ENTRY]):
            pack.update_boot_helpers(self.entries, {GROW_ENTRY: pack.grow_script(sources)})
        sources.verify(self.entries, final=True)
        with self.assertRaisesRegex(ValueError, 'reference'):
            sources.verify(self.entries, final=False)
        self.grow['archive_sha256'] = self.new
        self.write_table()
        with self.assertRaisesRegex(ValueError, 'distinct pins'):
            BootSources(self.root).verify([dict(e, data=self.original) for e in self.entries], final=False)

    def test_wrong_member_data_metadata_missing_duplicate_or_alias(self):
        sources = BootSources(self.root)
        for member in self.entries:
            remaining = [e for e in self.entries if e != member]
            for bad in (remaining, self.entries + [member],
                        self.entries + [dict(member, name='./'+member['name'])]):
                with self.assertRaises(ValueError):
                    sources.verify(bad, final=False)
            for changes in (dict(mode=0o100644), dict(mode=0o120755), dict(uid=1000), dict(gid=1000),
                            dict(nlink=2), dict(data=b'#!/bin/sh\n# wrong\n')):
                with self.subTest(member=member['name'], changes=changes), self.assertRaises(ValueError):
                    sources.verify(remaining + [dict(member, **changes)], final=False)

    def test_bad_table(self):
        initial = self.manifest.read_bytes()
        for mutate in (lambda: self.table.update(schema=1), lambda: self.table['files'].pop(),
                       lambda: self.table['files'].append(self.grow),
                       lambda: self.grow.pop('replacement_sha256'),
                       lambda: self.grow.update(archive_sha256='bad'),
                       lambda: self.grow.update(repository_path='../other'),
                       lambda: self.grow.update(replacement_sha256=self.old),
                       lambda: self.table['files'][0].update(replacement_sha256=self.old)):
            self.table = json.loads(initial)
            self.grow = next(item for item in self.table['files'] if item['archive_name'] == GROW_ENTRY)
            mutate()
            self.write_table()
            with self.assertRaises(ValueError):
                BootSources(self.root)
        self.manifest.write_bytes(initial.replace(b'"schema":', b'"schema": 2, "schema":'))
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            BootSources(self.root)

    def test_missing_or_changed_sources_block_extraction_before_creating_output(self):
        dest = self.root / PATHS[GROW_ENTRY]
        output = self.root / 'output'
        dest.unlink()
        with patch.object(extract, 'BootSources', lambda: BootSources(self.root)), \
             patch.object(extract, 'require_hash') as read_image:
            with self.assertRaises(FileNotFoundError):
                extract.extract('unused', output)
            for body in (self.original, self.replacement + b'# changed\n', self.replacement[:-1],
                         b'#!/bin/sh\n\0\n', self.replacement.replace(b'\n', b'\r\n')):
                dest.write_bytes(body)
                with self.assertRaises(ValueError):
                    extract.extract('unused', output)
            read_image.assert_not_called()
        self.assertFalse(output.exists())
        for body in (b'#!/bin/sh\r\n', b'#!/bin/sh\n\0\n', b'#!/bin/sh\nno LF', b'#!/bin/bash\n'):
            dest.write_bytes(body)
            self.grow['replacement_sha256'] = common.sha(dest)
            self.write_table()
            with self.assertRaisesRegex(ValueError, 'Invalid early'):
                BootSources(self.root)

    def test_real_manifest_keeps_original_pin(self):
        sources = BootSources()
        self.assertEqual(sources.archive[GROW_ENTRY],
                         '24b0a5cb0cf2322eeaed34add37eecd7f349f93e6ff1bac3a7e17f654c55dd9f')
        self.assertEqual(sources.final[GROW_ENTRY], common.sha(pack.GROW_SOURCE))
        self.assertEqual([n for n in PATHS if sources.archive[n] != sources.final[n]], [GROW_ENTRY])
        with patch.object(pack, 'GROW_SOURCE', self.root / PATHS[GROW_ENTRY]):
            with self.assertRaisesRegex(ValueError, 'SHA256'):
                pack.grow_script()


class ReceiptTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.pin = BootSources()
        self.manifest = common.load('source-manifest.json')
        self.spec = common.load('external-inputs.json')['reference_image']
        self.receipt = dict(passed=True, **self.pin.binding(),
                            source_manifest_sha256=common.sha(common.SUPPORT / 'source-manifest.json'),
                            image_sha256=self.spec['sha256'], raw_sha256=self.spec['raw_sha256'],
                            userdata_extracted=False, physical_device_accessed=False,
                            files={e['path']: e['sha256'] for e in self.manifest['files']
                                   if e['input']['kind'] == 'image'})

    def test_extraction_is_bound_to_all_inputs(self):
        marker = self.root / 'extraction.json'
        common.write_json(marker, self.receipt)
        self.assertEqual(require_extraction(self.root, self.spec, self.manifest, self.pin), self.receipt)
        for bad in (None, [], 0, True, 'invalid'):
            common.write_json(marker, bad)
            with self.assertRaises(ValueError):
                require_extraction(self.root, self.spec, self.manifest, self.pin)
        for field in self.receipt:
            broken = self.receipt.copy()
            del broken[field]
            for case in (broken, dict(self.receipt, **{field: 'stale'})):
                common.write_json(marker, case)
                with self.subTest(field=field), self.assertRaises(ValueError):
                    require_extraction(self.root, self.spec, self.manifest, self.pin)

    def test_bad_boot_receipts_stop_before_processing_keys_payloads_or_images(self):
        source = self.root / 'source'
        common.write_json(source / 'build/envsetup.sh', {})
        output = self.root / 'output'
        args = type('Args', (), dict(inputs=self.root, product=self.root, output=output))()
        for field in self.pin.binding():
            receipt = dict(self.receipt, product='roc_os_release_candidate-user')
            receipt.pop(field)
            common.write_json(self.root / 'extraction.json', receipt)
            common.write_json(source / '.roc-public/prepare.json', receipt)
            common.write_json(self.root / 'public-build.json', receipt)
            with self.assertRaisesRegex(ValueError, 'boot/external'):
                prepare.prepare(source, self.root, self.root / 'keys', apply=True)
            with self.assertRaisesRegex(ValueError, 'boot/external'):
                record_build.prepared_receipt(source)
            with self.assertRaisesRegex(ValueError, 'boot/external'):
                pack.main(args)
            self.assertFalse(output.exists())
        common.write_json(self.root / 'public-build.json',
                          dict(self.receipt, product='roc_os_release_candidate-user'))
        with self.assertRaisesRegex(ValueError, 'boot/external'):
            pack.main(args)
        self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
