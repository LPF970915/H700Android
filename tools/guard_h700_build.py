"""Supervise one feedback invocation inside its transient systemd unit.

The parent sends short, sequential tokens on stdin. A broken pipe, vanished
controller or changed limit ends the unit. No persistent jobs or retries.
"""
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import time


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def group():
    parts = Path('/proc/self/cgroup').read_text().strip().splitlines()
    unit = next(p[3:] for p in parts if p.startswith('0::'))
    require(re.fullmatch(r'/system.slice/h700-low-pressure-\d{8}-\d{6}-[a-f0-9]{8}\.service',
                         unit), 'Not a guarded build service')
    return Path('/sys/fs/cgroup')/unit[1:]


def check_limits(path):
    def setting(name):
        return (path/name).read_text().strip()

    require(setting('cpu.max').split() == ['1000', '10000'], 'Wrong CPU budget')
    if (path/'cpu.max.burst').exists():
        require(setting('cpu.max.burst') == '0', 'Unexpected burst budget')
    require(setting('cpuset.cpus.effective') == '0-1' and os.sched_getaffinity(0) == {0, 1}
            and os.nice(0) == 19, 'Wrong CPU set or priority')
    require(int(setting('memory.max')) <= 6 * 1024**3
            and int(setting('memory.high')) <= 5 * 1024**3
            and int(setting('memory.swap.max')) <= 512 * 1024**2, 'Wrong RAM or swap limit')
    require(setting('cpu.weight') == '1', 'Unexpected CPU weight')


def metrics(path):
    fields = dict(line.split() for line in (path/'cpu.stat').read_text().splitlines())
    ram = int((path/'memory.current').read_text()) // 1024**2
    swap = int((path/'memory.swap.current').read_text()) // 1024**2
    result = (f"cpu_s={int(fields['usage_usec'])/1e6:.3f} "
              f"throttled_periods={fields['nr_throttled']} ram_MiB={ram} swap_MiB={swap}")
    if (path/'memory.peak').is_file():
        result += f" peak_MiB={int((path/'memory.peak').read_text()) // 1024**2}"
    return result


def wait_pulse(seconds):
    readable, _, _ = select.select([0], [], [], seconds)
    require(readable, 'Host monitoring timed out')
    data = os.read(0, 256)
    require(data and data == b'+' * len(data), 'Host monitoring stopped')
    return len(data)


def supervise(mode, root, target):
    require(mode in ('check', 'run') and re.fullmatch(r'H700Feedback[A-Za-z0-9]+', target)
            and os.getuid() != 0, 'Invalid supervision request')
    path = group()
    check_limits(path)
    print('GUARD_LIMITS=1000/10000us affinity=0-1 nice=19 memory_MiB=6144 swap_MiB=512',
          flush=True)
    # One initial token can have been buffered during WSL startup. Wait for
    # fresh Windows measurements before allowing any build step.
    for _ in range(3):
        wait_pulse(12)
    check_limits(path)
    disk = os.stat('/home/lpf').st_dev
    device = Path(f'/sys/dev/block/{os.major(disk)}:{os.minor(disk)}').resolve().name
    errors = Path('/sys/fs/ext4')/device/'errors_count'
    if errors.is_file():
        require(int(errors.read_text()) == 0, 'WSL source volume reports ext4 errors')
        print('GUARD_SOURCE_EXT4_ERRORS=0', flush=True)
    require(not os.statvfs('/home/lpf').f_flag & os.ST_RDONLY, 'WSL volume is read-only')
    require(not os.statvfs('/mnt/d').f_flag & os.ST_RDONLY, 'Workspace is read-only')
    if mode == 'check':
        print('H700_GUARD_CHECK_COMPLETE=1', flush=True)
        return
    start = time.monotonic()
    next_log = start + 60
    child = subprocess.Popen(['/bin/bash', Path(__file__).with_name('build_h700_low_pressure.sh'),
                              root, target], env={**os.environ, 'H700_GUARDED': '1'},
                             stdin=subprocess.DEVNULL)
    try:
        while child.poll() is None:
            wait_pulse(12)
            check_limits(path)
            now = time.monotonic()
            if now >= next_log:
                print(f'GUARD_JOB elapsed_s={now-start:.0f} '+metrics(path), flush=True)
                next_log = now + 60
        require(child.returncode == 0, f'Build returned {child.returncode}')
        print('GUARD_FINISHED '+metrics(path), flush=True)
    finally:
        if child.poll() is None:
            # Only this service's child. KillMode=control-group stops any
            # descendants when the supervising main process exits.
            child.terminate()


if __name__ == '__main__':
    try:
        supervise(*sys.argv[1:])
    except (OSError, RuntimeError, ValueError, StopIteration) as error:
        sys.exit('Guard stopped: '+str(error))
