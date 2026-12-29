"""First-boot replay on disposable copies of the extracted empty /data.

All media arguments to the ARM utilities are private, newly-created regular
files. No block devices, mounts, permissions changes on the seed, or reboot.
"""
from pathlib import Path
import hashlib
import os
import shutil
import struct
import subprocess
import tempfile

from . import layout
from .replay_gpt import HEAD_SHA256
from .test_grow_userdata import GROUP, SEED, SCRIPT, harness

# Substitute only kernel-facing operations. The shell, od, GPT, fsck and
# resize2fs are all the ARM64 payloads recovered from the verified archive.
ADAPTERS = r"""
fixture_helper() {
    case "$1:$2" in
        --check:disk|--apply:disk|--check-volume:diskp7)
            /usr/bin/qemu-aarch64 ./roc-grow-userdata-gpt "$@" --image-test ;;
        *) exit 95 ;;
    esac
}
fixture_check() {
    [ "$*" = '-f -p diskp7' ] || exit 96
    echo fsck >> trace
    /usr/bin/qemu-aarch64 ./e2fsck_static "$@"
}
fixture_resize() {
    [ "$*" = 'diskp7' ] || exit 97
    echo resize >> trace
    /usr/bin/qemu-aarch64 ./roc-resize2fs-static "$@"
}
fixture_sync() { echo sync >> trace; }
fixture_reboot() { exit 98; }
fixture_tick() {
    echo tick >> trace
    printf '%s\n' "$KERNEL_SECTORS" > diskp7.size
}
od() {
    /usr/bin/qemu-aarch64 ./lib/ld-linux-aarch64.so.1 --library-path ./lib ./busybox od "$@"
}
"""


def replay_seed(seed, head, nodes):
    if not __debug__ or hashlib.sha256(head).hexdigest() != HEAD_SHA256:
        raise ValueError('Unexpected image header')
    if seed.is_symlink() or not seed.is_file() or seed.stat().st_size != SEED*4096:
        raise ValueError('Expected private 20 GiB regular seed')
    if nodes['grow/grow-userdata.sh'] != SCRIPT.read_bytes() or (
            nodes['bin/sh'], nodes['usr/bin/od']) != (b'/bin/busybox', b'../../bin/busybox'):
        raise ValueError('Unrecognized initramfs')
    # This is run only after check_ranges + check_grow pinned the entire
    # prefix, checked the individual executables and verified blank /data.
    assert nodes['init'].index(b'/grow/roc-selector-init.sh') < nodes['init'].index(
        b'/grow/grow-userdata.sh') < nodes['init'].index(b'mount -t ext4')
    original, tail = layout.grow(head, layout.SEED_BYTES)
    assert original == head
    with seed.open('rb') as fp:
        fp.seek(1024)
        superblock = fp.read(1024)
    assert struct.unpack_from('<I', superblock, 4)[0] == SEED
    assert struct.unpack_from('<6I', superblock, 20) == (0, 2, 2, GROUP, GROUP, 8192)
    assert struct.unpack_from('<H', superblock, 88)[0] == 256
    assert struct.unpack_from('<H', superblock, 206)[0] == 1022
    assert superblock[104:120] == layout.DATA_FS_UUID.bytes
    # Straddle the exact small-last-group threshold. Include a non-block
    # aligned p7, as happens on cards with an integral number of MiB.
    sizes = [layout.DATA_START + (872*GROUP + n)*4096 + len(tail) for n in (563, 564)]
    sizes.append(128_000_000_000)
    results = []
    with tempfile.TemporaryDirectory(dir=seed.parent, prefix='roc-large-files-') as folder:
        base = Path(folder)
        (base/'lib').mkdir()
        binaries = {"busybox": nodes['bin/busybox']}
        for name in ('roc-grow-userdata-gpt', 'roc-resize2fs-static', 'e2fsck_static'):
            binaries[name] = nodes['grow/'+name]
        for name, blob in nodes.items():
            if (Path(name).parent == Path('lib') and '.so' in name and blob.startswith(b'\x7fELF')):
                binaries[name] = blob
        for name, blob in binaries.items():
            tool = base/name
            with tool.open('xb') as out:
                out.write(blob)
            tool.chmod(0o700)
        (base/'diskp5').touch()
        (base/'diskp6').touch()
        script = ADAPTERS + harness().replace('/size"', '.size"')
        # The verified seed and boot image are read-only inputs. Work on
        # independently copied files, then discard each test before the next.
        for size in sizes:
            print(f'Replaying image /data on {size} bytes of sparse storage', flush=True)
            sectors = (size - layout.DATA_START - len(tail)) // 512
            target = sectors // 8
            expected = target - (target % GROUP if target % GROUP < 564 else 0)
            data = base/'diskp7'
            disk = base/'disk'
            assert not data.exists() and not disk.exists()
            assert shutil.disk_usage(base).free > 10 * 1024**3
            subprocess.run(['cp', '--sparse=always', '--reflink=never', '--', seed, data],
                           check=True, cwd=base, timeout=300)
            assert data.is_file() and not os.path.samefile(data, seed)
            with data.open('r+b') as fp:
                fp.truncate(sectors * 512)
            with disk.open('xb') as fp:
                fp.truncate(size)
                fp.write(original)
                fp.seek(layout.SEED_BYTES-len(tail))
                fp.write(tail)
            (base/'diskp7.size').write_text(str(SEED*8)+'\n')
            trace = base/'trace'
            trace.write_text('')
            for boot in range(2):
                p = subprocess.run(['/usr/bin/qemu-aarch64', './lib/ld-linux-aarch64.so.1',
                                    '--library-path', './lib', './busybox', 'ash', '-s', '--', 'disk'],
                                   cwd=base, input=script, capture_output=True, text=True,
                                   env={'KERNEL_SECTORS':str(sectors), 'LC_ALL':'C'}, timeout=600)
                assert p.returncode == 0, (p.returncode, p.stdout[-450:], p.stderr[-450:])
                assert trace.read_text().splitlines() == ['tick', 'fsck', 'resize', 'sync']
                assert f'ROC_EXT4_BLOCKS={expected} TARGET={target}' in p.stdout.splitlines()
                if boot == 1 and expected != target:
                    assert f'ROC_EXT4_UNUSED_TAIL={target-expected}' in p.stdout.splitlines()
                with disk.open('rb') as fp:
                    primary = fp.read(2048)
                    fp.seek(size-len(tail))
                    assert (primary, fp.read(len(tail))) == layout.grow(head, size)
                with data.open('rb') as fp:
                    fp.seek(1024)
                    sb = fp.read(1024)
                    assert struct.unpack_from('<I', sb, 4)[0] == expected
                    assert sb[104:120] == layout.DATA_FS_UUID.bytes
            subprocess.run(['e2fsck', '-f', '-n', data], check=True, capture_output=True,
                           cwd=base, timeout=300)
            results.append(dict(bytes=size, target_blocks=target, blocks=expected, boots=2,
                                fsck_readonly=True, resizes=1))
            data.unlink()
            disk.unlink()
    return dict(cases=results, physical_device=False, kernel_partition_refresh='simulated')
