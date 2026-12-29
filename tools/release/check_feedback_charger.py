"""Restore the existing Android Q charger graphics path in one optional image.

No boot-mode edits, second renderer, SELinux exceptions, sysfs writes or
changes to the power, shutdown, suspend or battery-monitoring logic.
"""
import mmap
from pathlib import Path
import re
import shlex
import shutil
import subprocess

from feedback_additions import CompiledPolicy, populate as add_files
from feedback_android import HOST, KATI, NATIVE, PINS as GRAPH_PINS, PRODUCT, run
from feedback_review import json_write, regular, require, sha, workspace
from package_002 import metadata

HERE = Path(__file__).resolve().with_name('feedback_charger')
BSP = NATIVE/'system/core/healthd'
COMMON = '/etc/init/hw/init.common.rc'
SERVICE = '/etc/init/roc-charger.rc'
RES = '/system/product/etc/res'
DESC = RES+'/values/charger/animation.txt'
SCALE = RES+'/images/charger/battery_scale.png'
UNKNOWN = RES+'/images/charger/battery_fail.png'
OLD = '3690b91dc93a8fad5f797a7985150338cda8e050d0861400068fa1489d475a0d'
REMAINDER = '44d96cfd290eee58483bfae44a1074a0e9051c9ecc2ba39e9219b4eb3e86c92a'
POLICY = '/etc/selinux/precompiled_sepolicy'
PINS = {
    'system': {
        DESC: '7e3718014e3ad605fbbc505968e572520b481b6802ae313e5f993abf46221834',
        SCALE: '7c95e165f9696d9aa61cf5abcb5cbbafd6a00e3ebb50ac20e1fbc533834a8cfe',
        UNKNOWN: 'a6adc7aaeee6bb1db8ad1dc3d6c2185b166fa106286092d300bfbb0aefae00a2',
    },
    'vendor': {SERVICE: '7017811d3a6b27adf1d1e4fabdb24e5492a93a5e91cfb8eb1435d8b08b94d48f'},
}
DIRS = dict(system=[RES, RES+'/images', RES+'/images/charger', RES+'/values', RES+'/values/charger'],
            vendor=[])
CHARGER = '502015c86b2aa61e0e8e5e126458814e0255a0a8da4a7029f7b3aa11820fcd43'


def check_pin(file, digest):
    require(sha(regular(file)) == digest, 'Unexpected charger input '+file.name)


def parser_test(system, res, scratch):
    """Link only the resource reader. Never run the product charger executable."""
    scratch.mkdir()
    check_pin(KATI, GRAPH_PINS[KATI])
    check_pin(system/'system/bin/charger', CHARGER)
    linker = system/'system/bin/bootstrap/linker64'
    check_pin(linker, '52dc1d7b01309d4ec0c3173ee97b512db7b000c49b5d2257e36fef58395c9812')
    check_pin(system/'system/lib64/libpng.so', '73a648dd806a6b0f54e2544ce0a33fdc4514fb1772d548d08d740ebf1800dbf7')
    check_pin(BSP/'animation.h', '5ac74aa03f6241d7be34727f449f777fe3ceabd13302ddec7bf04b015744a923')
    with KATI.open('rb') as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as graph:
        def command(marker):
            pos = graph.find(b'\n description = target '+marker)
            require(pos > 0, 'Missing Q charger command')
            raw = graph[pos:graph.find(b'\nbuild ', pos)].split(b' command = ', 1)[1]
            return shlex.split(shlex.split(raw.decode())[2])
        cc = command(b' C++: libhealthd_charger <= system/core/healthd/AnimationParser.cpp')
        ld = command(b'Executable: charger (')
        require(not any('CHARGER_NO_UI' in x for x in command(b' C++: charger <= system/core/healthd/charger.cpp')),
                'UI disabled at build time')
    require(cc[14] == '$$(cat' and cc[15].endswith('/import_includes)') and cc[-6] == '-MD'
            and len(ld) == 65 and Path(ld[8]).name == 'charger.o' and ld[-3] == '-o', 'Changed charger recipe')
    includes = Path(cc[15][:-1])
    check_pin(includes, 'ac3c9202496605ff3fd9a265839f8445260aab448b6781a534ddc0b0d7ad8a8d')
    check_pin(Path(ld[18]), 'be6d7592118ea3b21afda5f373a997a75b39f59753dc87883cfd3430b58b51a5')
    check_pin(Path(ld[22]), '71452fd3815e59fc4f613ff9e464df307defa290c911b83e1025b8c1bbe2c1df')
    obj, probe = scratch/'check.o', scratch/'check'
    run(*cc[1:14], *shlex.split(includes.read_text()), *cc[16:-6], '-o', obj, HERE/'check_animation.cpp')
    run(*ld[:8], obj, ld[18], ld[22], *ld[24:50], '-Wl,--as-needed', *ld[50:-3], '-o', probe, ld[-1])
    libraries = system/'system/lib64'
    args = ['qemu-aarch64', '-E', f'LD_LIBRARY_PATH={libraries}/bootstrap:{libraries}', linker, probe, res]
    check = subprocess.run(args, cwd=scratch, env={'PATH': '/usr/bin:/bin'}, timeout=30,
                           stdout=subprocess.PIPE, text=True)
    require(check.returncode == 0 and 'CHARGER_OK levels=101 distinct=6 unknown=1' in check.stdout,
            'Android resource reader failed with '+str(check.returncode))
    return dict(arm64_reader=True, levels=101, distinct_frames=6, unknown_frame=True)


def assets():
    sources = {DESC: HERE/'animation.txt', SCALE: BSP/'images/battery_scale.png',
               UNKNOWN: BSP/'images/battery_fail.png'}
    for name, path in sources.items():
        check_pin(path, PINS['system'][name])
    return sources


def service_valid(data):
    return data.splitlines() == [
        b'service vendor.charger /charger',
        b'    class charger',
        b'    user root',
        b'    group shell root system wakelock input log graphics',
        b'    seclabel u:r:charger:s0',
    ]


def check_service(path):
    data = regular(path).read_bytes()
    require(service_valid(data), 'Wrong charger trigger, group or executable')
    for before, after in [(b' graphics', b''), (b' charger\n', b' main\n'), (b'/charger', b'/system/bin/sh'),
                          (b':charger:s0', b':init:s0'), (b' input ', b' '), (b' graphics', b' graphics root')]:
        require(not service_valid(data.replace(before, after)), 'Rejected-service test failed')
    run(HOST/'bin/host_init_verifier', path)


def boot_inputs(system, vendor, staged, *, combo=False):
    require(not combo or staged, 'Combined permissions require the installed variant')
    rules_pin = ('82e039c1e9b5acecd07a8e9d012c83b33c37fecd39bea56593fbcfc5428b2beb' if combo else
                 'c59ed9aaf33e260bb61bf003c8f0526df255a87adb16d7300964432d021ab6f9')
    for path, pin in [
        (system/'init.rc', 'a45faf541e009b1f450e4b5ac986eeae028db290b9e2b76bf9b514a874c55635'),
        (system/'system/bin/charger', CHARGER),
        (vendor/'ueventd.rc', rules_pin),
        (vendor/COMMON[1:], REMAINDER if staged else OLD),
        (vendor/POLICY[1:], '93f36e0189c8a81be2d850e437c91b88b1704548729fc2ba737f0c8362b5c546'),
    ]:
        check_pin(path, pin)
    require((system/'charger').readlink() == Path('/system/bin/charger') and
            (system/'product').readlink() == Path('/system/product'), 'Unsupported root links')
    program = (system/'system/bin/charger').read_bytes()
    require(b'/product/etc/res/values/charger/animation.txt' in program and
            b'/product/etc/res/images/' in program, 'No product animation support')
    init = (system/'init.rc').read_bytes()
    require(b'on charger\n    class_start charger\n' in init and
            b'on property:sys.boot_from_charger_mode=1\n    class_stop charger\n' in init,
            'Missing class lifecycle')
    require(re.search(rb'(?m)^/dev/graphics/fb0\s+0660\s+system\s+graphics\s*$', (vendor/'ueventd.rc').read_bytes()),
            'Unexpected framebuffer ownership')
    registered = []
    for root in [system, vendor]:
        for file in sorted(root.rglob('*.rc')):
            if not file.is_file() or file.is_symlink():
                continue
            for line in file.read_bytes().splitlines():
                if re.search(rb'^\s*(?:service\s+(?:vendor\.)?charger\b|class\s+charger\b|'
                             rb'start\s+(?:vendor\.)?charger\b|service\s+\S+\s+\S*\/charger\b)', line):
                    registered.append(file)
    require(registered == [vendor/(SERVICE if staged else COMMON)[1:]]*2, 'Unexpected service or direct start')
    policy = CompiledPolicy(vendor/POLICY[1:])
    checks = [('graphics_device', 'chr_file', 'open read write getattr ioctl map'),
              ('graphics_device', 'dir', 'search read open'), ('system_file', 'dir', 'search read open'),
              ('system_file', 'file', 'open read getattr'), ('sysfs_batteryinfo', 'file', 'open read getattr')]
    for target, cls, permissions in checks:
        require(not policy.missing('charger', target, cls, permissions), 'Missing charger access '+target)
    return dict(single_service=True, original_program=True, policy_queries=len(checks), negative_tests=6)


def prepare(work, system, vendor):
    tests = boot_inputs(system, vendor, False)
    data = (vendor/COMMON[1:]).read_bytes()
    start = data.index(b'service vendor.charger')
    end = data.index(b'\n\n', start)
    common, service = work/'init.common.rc', work/'roc-charger.rc'
    common.write_bytes(data[:start]+data[end+2:])
    service.write_bytes(data[start:end+1].replace(b'input log\n', b'input log graphics\n'))
    check_pin(service, PINS['vendor'][SERVICE])
    check_pin(common, REMAINDER)
    check_service(service)
    return dict(system=assets(), vendor={COMMON: common, SERVICE: service}), tests


def file_meta(part, name):
    directory = name in DIRS[part]
    label = 'system_file' if part == 'system' else 'vendor_configs_file'
    return dict(kind='directory' if directory else 'regular', mode='0755' if directory else '0644',
                uid=0, gid=0, selinux='u:object_r:'+label+':s0')


def check_metadata(image, part):
    for name in DIRS[part]+list(PINS[part])+([COMMON] if part == 'vendor' else []):
        require(metadata(image, name) == file_meta(part, name), 'Unexpected owner, mode or label '+name)


def populate(part, image, original, payloads, work):
    return add_files(part, image, original, payloads, work, files=PINS[part], folders=DIRS[part],
                     replace_vendor=COMMON, file_meta=file_meta, check_metadata=check_metadata)


def audit(system, vendor, *, combo=False):
    tests = boot_inputs(system, vendor, True, combo=combo)
    check_service(vendor/SERVICE[1:])
    for part, root in [('system', system), ('vendor', vendor)]:
        check_metadata(root.parent/(part+'.raw'), part)
        for name, digest in PINS[part].items():
            check_pin(root/name[1:], digest)
    tests.update(parser_test(system, system/RES[1:], system.parent/'charger-reader'))
    tests.update(runtime_verified=False, framebuffer_tested=False, charge_state_modified=False)
    return tests


if __name__ == '__main__':
    work, dest = workspace()
    res = work/'res'
    for name, src in assets().items():
        local = res/Path(name).relative_to(RES)
        local.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(src, local)
    result = parser_test(PRODUCT, res, work/'charger-reader')
    json_write(dest/'charger-tests.json', result)
    print('QEMU: six charger frames, unknown battery and all 101 levels passed')
