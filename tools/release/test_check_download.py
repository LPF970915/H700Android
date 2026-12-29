"""Read-only download verification, including failures near the TF1 size limit."""
import gzip
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import check_download as download


class CheckDownload(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.file = self.folder/'demo.img.gz'
        self.data = b'start'+bytes(download.CHUNK)+b'end'
        self.packed = gzip.compress(self.data, mtime=0)
        self.file.write_bytes(self.packed)
        self.info = dict(bytes=len(self.packed), sha256=hashlib.sha256(self.packed).hexdigest(),
                         raw_bytes=len(self.data), raw_sha256=hashlib.sha256(self.data).hexdigest())
        self.ref = {self.file.name:(self.info, 'test')}

    def test_stream_bounded(self):
        for data in [self.data[:-1], bytes(len(self.data)), self.data+b'x']:
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                download.check_stream(BytesIO(data), len(self.data), self.info['raw_sha256'])

    def test_exact_size_and_full(self):
        message = download.check(self.file, self.ref, capacity=len(self.data), full=True)
        self.assertIn('Capacity margin 0', message)
        self.assertIn(self.info['raw_sha256'], message)
        self.assertEqual([self.file], list(self.folder.iterdir()))
        self.assertEqual(self.packed, self.file.read_bytes())
        self.assertNotIn(self.info['raw_sha256'], download.check(self.file, self.ref))

    def test_reject_wrong_file(self):
        for data in [b'', self.packed+b'x', self.packed[:-1], bytes(len(self.packed))]:
            self.file.write_bytes(data)
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                download.check(self.file, self.ref)

    def test_raw_and_card(self):
        raw = self.file.with_suffix('')
        raw.write_bytes(self.data)
        self.assertIn(self.info['raw_sha256'], download.check(raw, self.ref, full=True))
        for capacity in (-1, 0, len(self.data)-1):
            with self.subTest(size=capacity), self.assertRaises(ValueError):
                download.check(raw, self.ref, capacity=capacity)
        self.assertIn('margin 1', download.check(raw, self.ref, capacity=len(self.data)+1))

    def test_wrong_expansion(self):
        self.info['raw_sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            download.check(self.file, self.ref, full=True)
        self.info['raw_bytes'] = 2
        with self.assertRaisesRegex(ValueError, 'Excess'):
            download.check(self.file, self.ref, full=True)

    def test_unknown_and_special_files(self):
        with self.assertRaisesRegex(ValueError, 'Unknown name'):
            download.check(self.file, {})
        folder = self.folder/'empty.img.gz'
        folder.mkdir()
        with self.assertRaisesRegex(ValueError, 'regular'):
            download.check(folder, {folder.name:(self.info, 'test')})
        try:
            link = self.folder/'link.img.gz'
            link.symlink_to(self.file)
        except OSError:  # Windows without Developer Mode
            return
        with self.assertRaisesRegex(ValueError, 'regular'):
            download.check(link, {link.name:(self.info, 'test')})

    def test_catalog(self):
        refs = download.catalog()
        approved = [x for x, (_, kind) in refs.items() if kind == 'official']
        self.assertEqual(['ROC_OS_ARM64_ver0.0.4.img.gz'], approved)
        images = [obj for obj, _ in refs.values() if 'raw_bytes' in obj]
        self.assertEqual(12, len(images))
        self.assertEqual(len(images), len(set(item['raw_sha256'] for item in images)))
        self.assertEqual({32434554368}, {item['raw_bytes'] for item in images})
        self.assertEqual(14, len({e['sha256'] for e, _ in refs.values()}))
        self.assertEqual({'ROC_OfflineCheck_1.0.apk', 'ROC_OfflineCheck_1.1.apk'},
                         {name for name in refs if name.endswith('.apk')})
        general = refs['ROC_OS_ARM64_ver0.0.4-feedback-test1.img.gz'][0]
        self.assertEqual(general['parent_sha256'], refs[approved[0]][0]['sha256'])
        variants = [obj for obj in images if obj.get('parent_sha256') == general['sha256']]
        self.assertEqual(8, len(variants))
        for variant in variants:
            delta = {k for k, h in general['ranges'].items() if variant['ranges'][k] != h}
            name = variant['artifact']
            if name.endswith('-rg28xx-menu.img.gz'):
                self.assertEqual({'prefix'}, delta)
            elif name.endswith(('-webview1.img.gz', '-ruime1.img.gz')):
                self.assertEqual({'system'}, delta)
            else:
                self.assertEqual({'system','vendor'}, delta)

    def test_combo2_lineage(self):
        refs = download.catalog()
        old, new = [refs[f'ROC_OS_ARM64_ver0.0.4-feedback-test1-combo{i}.img.gz'][0] for i in (1, 2)]
        self.assertEqual(new['parent_sha256'], old['sha256'])
        self.assertEqual(set(old['ranges']), set(new['ranges']))
        self.assertEqual({'system', 'prefix'},
                         {k for k, h in old['ranges'].items() if h != new['ranges'][k]})
        self.assertEqual(refs[new['artifact']][1], 'unpublished test')

    def test_rc1_identity_and_lineage(self):
        refs = download.catalog()
        parent = refs['ROC_OS_ARM64_ver0.0.4-feedback-test1-combo2.img.gz'][0]
        name = 'ROC_OS_ARM64_ver0.0.5-rc1.img.gz'
        self.assertEqual([name], [x for x, (_, kind) in refs.items()
                                  if kind == 'unpublished release candidate'])
        image = refs[name][0]
        self.assertEqual(parent['sha256'], image['parent_sha256'])
        self.assertEqual(set(parent['ranges']), set(image['ranges']))
        delta = {k for k, h in parent['ranges'].items() if image['ranges'][k] != h}
        self.assertEqual({'system'}, delta)
        report = json.loads((download.ROOT/'build-support/validation'/download.RC_REPORT).read_bytes())
        self.assertFalse(report['release_approved'])
        self.assertEqual(report['delta']['restored_system_sha256'], parent['ranges']['system'])
        self.assertEqual(report['delta']['properties'],
                         {'ro.build.display.id': name.removesuffix('.img.gz'), 'ro.roc.os.version': '0.0.5-rc1'})

    def test_rc1_rejects_inconsistent_identity_and_missing_verification(self):
        support = self.folder/'build-support'
        for kind, name in [('releases', '0.0.4.json'), ('validation', download.RC_REPORT)]:
            (support/kind).mkdir(parents=True)
            path = support/kind/name
            path.write_bytes((download.ROOT/'build-support'/kind/name).read_bytes())
        receipt = support/'validation'/download.RC_REPORT
        original = receipt.read_bytes()
        with mock.patch.object(download, 'ROOT', self.folder), \
                mock.patch.object(download, 'TEST_REPORTS', (download.RC_REPORT,)):
            self.assertEqual(2, len(download.catalog()))
            for keys, value in [
                (('version',), '0.0.5'),
                (('images', 0, 'artifact'), 'ROC_OS_ARM64_ver0.0.5.img.gz'),
                (('delta', 'properties', 'ro.roc.os.version'), '0.0.4'),
                (('delta', 'properties', 'ro.build.display.id'), 'ROC_OS_ARM64_ver0.0.4'),
                (('independent_extraction', 'passed'), False),
            ]:
                obj = item = json.loads(original)
                for key in keys[:-1]:
                    item = item[key]
                item[keys[-1]] = value
                receipt.write_text(json.dumps(obj))
                with self.subTest(keys=keys), self.assertRaisesRegex(ValueError, 'release candidate'):
                    download.catalog()

    def test_only_pinned_receipts_and_valid_entries(self):
        support = self.folder/'build-support'
        releases, reports = support/'releases', support/'validation'
        releases.mkdir(parents=True)
        reports.mkdir()
        official = '0.0.4.json'
        (releases/official).write_bytes(
            (download.ROOT/'build-support/releases'/official).read_bytes())
        (reports/'nearby.json').write_bytes(b'not a receipt')
        image = dict(self.info, artifact='ROC_fixture.img.gz')
        def write(images, approved=False):
            (reports/'fixture.json').write_text(json.dumps(dict(
                schema=1, base_release='0.0.4', release_approved=approved, images=images)))

        with mock.patch.object(download, 'ROOT', self.folder), \
                mock.patch.object(download, 'TEST_REPORTS', ('fixture.json',)):
            write([image])
            self.assertEqual(len(download.catalog()), 2)
            write([image], approved=True)
            with self.assertRaises(ValueError):
                download.catalog()
            for changed in (dict(artifact='../ROC_other.img.gz'), dict(artifact='ROC_other.apk'),
                            dict(artifact=r'ROC_dir\other.img.gz'), dict(sha256='0'*63),
                            dict(raw_sha256='Z'*64), dict(bytes=True), dict(raw_bytes=0)):
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    write([dict(image, **changed)])
                    download.catalog()
            write([image, image])
            with self.assertRaises(ValueError):
                download.catalog()


if __name__ == '__main__':
    unittest.main()
