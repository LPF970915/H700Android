"""Check the shipped ARM64 GPT tool using private sparse regular files only."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import time
import zlib

from . import layout

HEAD_SHA256 = '647943823577db521e57f691049ec8923bae75fef4c6ed747c28d0dad778223d'
TOOL_SHA256 = 'edcd9e8d5aad745b501a576434586ed2c1fc2d8ff3796b610058aa029e38421d'
FIRST_DATA = layout.DATA_START // 512
SIZES = (63_864_569_856, 64_000_000_000, 128_000_000_000,
         256_000_000_000, 512_000_000_000, 10**12, 2**41,
         *((FIRST_DATA + (872 * 32768 + tail) * 8 + 3) * 512 for tail in (1, 563, 564)))


def wall_limit():
    """Keep a five-second CPU budget on the 10% feedback runner."""
    if os.environ.get('H700_GUARDED') != '1':
        return 5
    from guard_h700_build import check_limits, group
    check_limits(group())
    return 50


def replay(head, program):
    if not __debug__ or hashlib.sha256(head).hexdigest() != HEAD_SHA256 or (
            hashlib.sha256(program).hexdigest() != TOOL_SHA256):
        raise ValueError('Unexpected seed or executable')
    initial, backup = layout.grow(head, layout.SEED_BYTES)
    assert initial == head
    limit = wall_limit()
    timings = []
    cases = []
    with tempfile.TemporaryDirectory(prefix='roc-gpt-fixture-') as tmp:
        work = Path(tmp)
        exe = work / 'grow'
        exe.write_bytes(program)
        exe.chmod(0o700)
        fixture = work / 'fixture'
        # No path supplied by the caller is ever opened by the executable.
        with fixture.open('x+b', buffering=0) as f:
            def write(offset, data):
                f.seek(offset)
                assert f.write(data) == len(data)

            def pair(size):
                f.seek(0)
                primary = f.read(2048)
                f.seek(size - len(backup))
                return primary, f.read(len(backup))

            def run(mode, code, size):
                start = time.monotonic()
                before = os.times()
                p = subprocess.run(['/usr/bin/qemu-aarch64', './grow', mode, './fixture',
                                    '--image-test'], cwd=work, timeout=limit,
                                   capture_output=True, text=True)
                after = os.times()
                cpu = (after.children_user - before.children_user
                       + after.children_system - before.children_system)
                elapsed = time.monotonic() - start
                timings.append((elapsed, cpu))
                if cpu > 5.0:
                    raise TimeoutError(f'GPT fixture CPU limit exceeded ({cpu:.3f}s)')
                assert p.returncode == code, (p.returncode, p.stderr)
                if code == 1:
                    assert 'ROC_GROW_REJECTED:' in p.stderr
                else:
                    assert p.stdout == f'ROC_USERDATA_TARGET_SECTORS={size//512-FIRST_DATA-3}\n'

            def seed(size):
                f.truncate(0)
                f.truncate(size)
                write(0, head)
                write(layout.SEED_BYTES - len(backup), backup)
                write(layout.DATA_START, b'preserve userdata')

            for size in SIZES:
                seed(size)
                expected = layout.grow(head, size)
                before = pair(size)
                run('--check', 4, size)
                assert pair(size) == before
                run('--apply', 0, size)
                assert pair(size) == expected
                run('--check', 0, size)
                run('--apply', 0, size)
                assert pair(size) == expected
                f.seek(layout.DATA_START)
                assert f.read(17) == b'preserve userdata'
                f.seek(layout.SEED_BYTES - len(backup))
                assert f.read(len(backup)) == backup
                sectors = size // 512 - FIRST_DATA - 3
                cases.append(dict(bytes=size, p7_sectors=sectors,
                                  remaining_group_blocks=sectors//8 % 32768))
            # Recover one damaged copy from the other. Both must match the oracle.
            for position in (512, size-512):
                write(position, b'!')
                run('--check', 4, size)
                run('--apply', 0, size)
                assert pair(size) == expected
            # Damaged primary before expansion, a valid but foreign disk ID,
            # protected partition drift, and a card that would require shrinking.
            for scenario in ('crc', 'foreign', 'extent', 'shrink'):
                seed(size)
                if scenario == 'crc':
                    write(512, b'!')
                elif scenario == 'foreign':
                    h = bytearray(head[512:1024])
                    h[56] ^= 1
                    struct.pack_into('<I', h, 16, 0)
                    struct.pack_into('<I', h, 16, zlib.crc32(h[:92]))
                    write(512, h)
                elif scenario == 'extent':
                    table = bytearray(head[1024:])
                    table[32] ^= 1
                    write(0, layout.headers(head[:512], head[512:1024], table, layout.SEED_BYTES)[0])
                else:
                    write(0, layout.grow(head, size + 512)[0])
                before = pair(size)
                run('--check', 1, size)
                run('--apply', 1, size)
                assert pair(size) == before
    assert len(timings) == len(SIZES)*4 + 2*2 + 4*2
    timing = dict(calls=len(timings), wall_limit_s=limit, cpu_limit_s=5,
                  above_5s=sum(wall > 5 for wall, _ in timings),
                  max_wall_s=round(max(wall for wall, _ in timings), 3),
                  max_cpu_s=round(max(cpu for _, cpu in timings), 3))
    print('GPT_REPLAY_COMPLETE', timing, flush=True)
    return dict(cases=cases, recovered=2, rejected=4, physical_device=False, timing=timing)
