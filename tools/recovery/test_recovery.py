"""Small, offline regression tests. No system image, key or WSL access."""
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'public_build'))
import restore_source as restore
import check_sources as check
import check_linux_inputs as linux


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.archive = self.root / 'source.zip'
        self.dest = self.root / 'clean'
        self.info = dict(schema=1, checkpoint='stage1-20261229', base_commit='a' * 40)
        self.files = {'tools/test.sh': b'#!/bin/sh\n', 'docs/guide.md': b'doc\r\n'}

    def make(self, names=None, damage=None, symlink=None, extra=None, duplicate=False):
        files = names or self.files
        records = {k: dict(bytes=len(v), sha256=restore.digest(v), mode='100755') for k, v in files.items()}
        header = json.dumps(dict(self.info, files=records))
        if duplicate:
            header = header.replace('"schema":', '"schema":1,"schema":')
        with zipfile.ZipFile(self.archive, 'w') as z:
            for key, data in files.items():
                entry = zipfile.ZipInfo(key)
                if key == symlink:
                    entry.external_attr = (stat.S_IFLNK | 0o777) << 16
                z.writestr(entry, data if damage != key else b'X' * len(data))
            z.writestr(restore.HEADER, header)
            if extra:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore', UserWarning)
                    z.writestr(extra, b'extra')
        return restore.digest(self.archive.read_bytes())

    def recover(self, sha):
        info, bodies = restore.read_snapshot(self.archive, sha)
        restore.restore(self.dest, info, bodies)

    def test_fresh_restore_exact_bytes_and_existing_refused(self):
        sha = self.make()
        self.recover(sha)
        for name, data in self.files.items():
            self.assertEqual((self.dest / name).read_bytes(), data)
            if os.name == 'posix':
                self.assertEqual(stat.S_IMODE((self.dest / name).stat().st_mode), 0o755)
        with self.assertRaises(FileExistsError):
            self.recover(sha)
        self.assertEqual((self.dest / 'docs/guide.md').read_bytes(), b'doc\r\n')

    def test_invalid_archives_leave_no_destination(self):
        for options in ({'damage': 'docs/guide.md'}, {'extra': 'tools/unlisted.py'},
                        {'extra': 'tools/test.sh'}, {'symlink': 'tools/test.sh'}, {'duplicate': True}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.recover(self.make(**options))
            self.assertFalse(self.dest.exists())
        self.make()
        with self.assertRaisesRegex(ValueError, 'Archive SHA'):
            self.recover('0' * 64)
        self.assertFalse(self.dest.exists())

    def test_traversal_private_paths_and_name_collisions(self):
        for name in ('tools/../../other', 'tools/./test', 'tools//bad', 'C:/outside', '/bad',
                     'tools/key.pk8', 'tools/file:stream', 'tools/a ', 'tools/NUL.txt',
                     'tools/a\\b', 'tools/.git/config', 'out/any.py', next(iter(restore.LEGACY)),
                     'tools/TEST.sh', 'tools/test.sh/child'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.recover(self.make(names={**self.files, name: b'n'}))
            self.assertFalse(self.dest.exists())

    def test_linked_directory_refused(self):
        redirect = self.root / 'redirect'
        try:
            redirect.symlink_to(self.root, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f'Cannot create test link on this host: {exc}')
        self.dest = redirect / 'destination'
        with self.assertRaises(ValueError):
            self.recover(self.make())
        self.assertFalse((self.root / 'destination').exists())

    def test_snapshot_uses_only_explicit_paths_and_never_overwrites(self):
        lock = dict(self.info, companion_files=[])
        marker = self.root / 'private.pk8'
        marker.write_bytes(b'not material for a snapshot')
        with patch('sys.stdout', new=io.StringIO()):
            check.snapshot(self.archive, lock, self.files)
        sha = restore.digest(self.archive.read_bytes())
        self.assertEqual(restore.read_snapshot(self.archive, sha)[1], self.files)
        with self.assertRaises(ValueError):
            check.snapshot(self.archive, lock, self.files)
        self.assertEqual(restore.digest(self.archive.read_bytes()), sha)

    def test_panel_files_restricted_and_verified_as_a_set(self):
        partial = {next(iter(restore.PANELS)): b'x'}
        with self.assertRaisesRegex(ValueError, 'Incomplete panel'):
            self.recover(self.make(partial))
        with self.assertRaisesRegex(ValueError, 'Panel SHA-256 mismatch'):
            self.recover(self.make(dict.fromkeys(restore.PANELS, b'wrong')))
        with self.assertRaisesRegex(ValueError, 'Outside source scope'):
            restore.source_name('out/other.bin', panels=True)
        with self.assertRaisesRegex(ValueError, 'Outside source scope'):
            restore.source_name(next(iter(restore.PANELS)))
        self.assertFalse(self.dest.exists())

    def test_installed_images_require_correct_locations_names_and_digests(self):
        specs = {}
        for key, version in (('release004', '0.0.4'), ('combo2', '0.0.4-feedback-test1-combo2'),
                             ('rc1', '0.0.5-rc1')):
            name = 'ROC_OS_ARM64_ver' + version + '.img.gz'
            folder = 'roc-os-0.0.4-20261122' if key == 'release004' else 'roc-feedback-b'
            body = key.encode()
            path = self.root / 'out' / folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            specs[key] = dict(artifact=name, bytes=len(body), sha256=restore.digest(body))
        old = self.root / 'out/roc-feedback-a' / specs['rc1']['artifact']
        old.parent.mkdir()
        old.write_bytes(b'bad')
        with patch.object(check, 'ROOT', self.root), patch('sys.stdout', new=io.StringIO()):
            check.installed_images(specs)
            path.rename(self.root / path.name)
            with self.assertRaisesRegex(ValueError, 'No matching gzip'):
                check.installed_images(specs)
            specs['rc1']['artifact'] = '../unsafe'
            with self.assertRaisesRegex(ValueError, 'Unexpected local image'):
                check.installed_images(specs)

    def test_missing_or_changed_linux_dependencies_are_reported_together(self):
        tool = self.root / 'tool'
        tool.write_bytes(b'original')
        expected = restore.digest(tool.read_bytes())
        linux.check_files({tool: expected})
        tool.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, r'(?s)changed .*tool.*unavailable .*missing'):
            linux.check_files({tool: expected, self.root / 'missing': expected})

    def test_bsp_copy_leaves_and_base_checks(self):
        src = self.root / 'build'
        src.mkdir()
        env = src / 'envsetup.sh'
        env.write_bytes(b'original')
        copy = self.root / 'original.c'
        copy.write_bytes(b'source')
        entry = dict(path='new.c', input=dict(kind='source', path='original.c'),
                     sha256=restore.digest(copy.read_bytes()))
        manifest = dict(base_checks={'build/envsetup.sh': restore.digest(env.read_bytes())},
                        files=[entry, dict(path='other.c', input=dict(kind='source', path='new.c'),
                                           sha256=entry['sha256'])])
        with patch('sys.stdout', new=io.StringIO()):
            check.check_bsp(self.root, manifest)
        copy.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'changed original.c'):
            check.check_bsp(self.root, manifest)
        env.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, '2/2'):
            check.check_bsp(self.root, manifest)

    def test_source_pin_and_compressed_image_mismatches(self):
        with self.assertRaises(ValueError):
            check.pin({'tools/a': '0' * 64}, 'tools/a', '1' * 64)
        self.make()
        for n in (1, self.archive.stat().st_size):
            with self.assertRaises(ValueError):
                check.check_image(self.archive, dict(bytes=n, sha256='0' * 64))

    def test_git_strict_checks_committed_bytes_and_mode_even_with_clean_diff(self):
        name = check.EXECUTABLE
        commit, oid = b'a' * 40, b'b' * 40
        tree = b'100755 blob ' + oid + b'\t' + name.encode() + b'\0'
        for meta, ok in ((tree, True), (tree.replace(b'100755', b'100644'), False),
                         (tree.replace(oid, b'c' * 40), False), (b'', False)):
            replies = [str(check.ROOT).encode(), commit, name.encode() + b'\0', b'', meta, oid, commit]
            with self.subTest(tree=meta), patch('sys.stdout', new=io.StringIO()), \
                 patch.object(check.subprocess, 'check_output', side_effect=replies):
                if ok:
                    check.git_status([name], strict=True)
                else:
                    with self.assertRaisesRegex(ValueError, 'file mode mismatch'):
                        check.git_status([name], strict=True)


class HandoffSourceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(HERE.parent / 'boot_selector/twelve_model'))
        with patch.dict(sys.modules, {k: None for k in ('probe', 'audit', 'real_fdt_probe')}):
            import verify_final_handoff
            cls.module = verify_final_handoff

    def test_load_from_verified_bytes_without_legacy_imports(self):
        mod = self.module
        self.assertEqual(restore.digest(mod.fixture_bytes()), mod.FIXTURE_SHA256)
        with patch.dict(sys.modules, {k: None for k in ('probe', 'audit', 'real_fdt_probe')}):
            fixture = mod.load_fixture()
        self.assertTrue(issubclass(fixture.FinalExecution, fixture.Execution))
        self.assertTrue(callable(fixture.command_table) and callable(fixture.invoke))

    def test_missing_tampered_or_redirected_fixture_fails_before_execution(self):
        mod = self.module
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp).resolve() / 'handoff_fixture.py'
            source = mod.FIXTURE
            with patch.object(mod, 'FIXTURE', file):
                with self.assertRaises(FileNotFoundError):
                    mod.load_fixture()
                file.write_bytes(b'raise AssertionError("executed")\n')
                with self.assertRaisesRegex(ValueError, 'SHA256 mismatch'):
                    mod.load_fixture()
            with patch.object(mod, 'FIXTURE', file.parent / '..' / file.parent.name / file.name):
                with self.assertRaisesRegex(ValueError, 'Unexpected handoff fixture path'):
                    mod.load_fixture()
            self.assertEqual(source, mod.FIXTURE)


if __name__ == '__main__':
    unittest.main()
