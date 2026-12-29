"""Isolated Android Q Bluetooth components for an RG35XX Plus experiment.

Use H700FeedbackBtStack through the low-pressure wrapper. Keep the two original
user graphs and their output read-only. Refuse to run any Ninja action without
the per-process Landlock write boundary. Never start a service or touch a tty.
"""
import ctypes
import hashlib
import mmap
import os
from pathlib import Path
import re
import ssl
import struct
import subprocess
import sys
import zipfile

from feedback_android import (HOST, JDK, KATI, KEYS, NATIVE, OUT, PINS, PLATFORM_CERT, PRODUCT,
                              SDK, SOONG, verify_cert)
from feedback_review import json_write, regular, require, sha, workspace

NINJA = NATIVE/'prebuilts/build-tools/linux-x86/bin/ninja'
NINJA_HASH = '735b48f14a8061779857f226fd748ea64be1267ad6ce21279c6d1928f3de4f2b'
PACKAGE = 'obj/APPS/Bluetooth_intermediates/package.apk'
APK = 'system/app/Bluetooth/Bluetooth.apk'
GOALS = [PACKAGE, 'system/lib64/libbluetooth.so', 'system/lib64/libbluetooth_jni.so',
         'system/etc/bluetooth/bt_stack.conf', 'system/etc/bluetooth/bt_did.conf',
         'vendor/lib64/hw/android.hardware.bluetooth@1.0-impl.so',
         'vendor/bin/hw/android.hardware.bluetooth@1.0-service',
         'vendor/etc/init/android.hardware.bluetooth@1.0-service.rc']
ORIGINAL = os.fsencode(OUT)
PREFIX = ORIGINAL+b'/'
STRIP = os.fsencode((PRODUCT/PACKAGE).with_name('strip.sh'))
NOTICE = b'NOTICE-TARGET-'


def lock_writes(root):
    """Allow file changes only in a fresh WSL directory and writes to /dev/null."""
    libc = ctypes.CDLL(None, use_errno=True)

    def check(ret):
        if ret < 0:
            raise OSError(ctypes.get_errno(), 'Landlock refused')
        return ret

    if os.uname().machine != 'x86_64' or check(libc.syscall(444, 0, 0, 1)) < 3:
        raise RuntimeError('Need x86_64 and Landlock ABI >= 3 (TRUNCATE)')
    write = 1 << 1
    rights = write | sum(1 << bit for bit in range(4, 15))
    rules = check(libc.syscall(444, struct.pack('=Q', rights), 8, 0))
    for path, access in [(root, rights), ('/dev/null', write)]:
        fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        check(libc.syscall(445, rules, 1, struct.pack('=Qi', access, fd), 0))
        os.close(fd)
    check(libc.prctl(38, 1, 0, 0, 0))
    check(libc.syscall(446, rules, 0))
    os.close(rules)


def mapped(path):
    require(sha(regular(path)) == PINS[path], 'Wrong retained user graph')
    with path.open('rb') as file:
        return mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)


def logical(file, pos):
    end = file.find(b'\n', pos)
    while end >= 1 and file[end-1] == 36:
        end = file.find(b'\n', end+1)
    require(end > pos, 'Unterminated Ninja input')
    return end+1


def block(file, pos):
    end = logical(file, pos)
    while file[end:end+1] == b' ':
        end = logical(file, end)
    return file[pos:end]


def parse(file, pos):
    raw = re.sub(rb'\$\n *', b'', file[pos+6:logical(file, pos)]).strip()
    outputs, rhs = raw.split(b': ', 1)
    return set(outputs.split())-{b'|'}, rhs.split()


def index(files):
    builds, rules = {}, {}
    for i, file in enumerate(files):
        start = 0
        while True:
            pos = file.find(b'\nbuild ', start)
            if pos < 0:
                break
            start = pos+7
            name = file[start:start+600].lstrip(b' $\n').split(b': ', 1)[0].split(b' ', 1)[0]
            if name.startswith(PREFIX):
                builds[name] = (i, pos+1)
        if i == 0:
            start = 0
            while True:
                pos = file.find(b'\nrule rule', start)
                if pos < 0:
                    break
                start = pos+6
                rules[file[start:file.find(b'\n', start)]] = pos+1
    return builds, rules


def package_rule(rule):
    # No matching .odex/.vdex is being installed. Keep the uncompressed DEX
    # in the APK, signed by the unchanged product signing step that follows.
    apk = os.fsencode(PRODUCT/PACKAGE)
    old = STRIP+b' '+apk+b'.tmp '+apk
    require(rule.count(old) == 1 and rule.count(b'signapk.jar') == 1, 'Changed package rule')
    return rule.replace(old, b'mv -f '+apk+b'.tmp '+apk)


def slice_graph(files):
    builds, rules = index(files)
    outputs, leaves, chosen, modules, imports = set(), set(), {}, set(), set()
    todo = [os.fsencode(PRODUCT/name) for name in GOALS]
    while todo:
        name = todo.pop()
        if name in outputs or name in leaves or name.startswith((b'${', NOTICE)) or name == STRIP:
            continue
        if os.path.exists(os.path.join(os.fsencode(NATIVE), name)):
            leaves.add(name)
            continue
        if name not in builds:
            # AAPT2, proto and AAR also have implicit outputs.
            imports.add(name)
            continue
        i, pos = builds[name]
        file = files[i]
        products, (rule, *deps) = parse(file, pos)
        require(name in products and not products & outputs and
                all(p.startswith(PREFIX) and b'..' not in p.split(b'/') for p in products),
                'Output outside the expected user graph')
        outputs.update(products)
        edge = block(file, pos)
        if i == 0:
            definition = block(file, rules[rule])
            if name == os.fsencode(PRODUCT/PACKAGE):
                definition = package_rule(definition)
                require(edge.count(STRIP) == 1, 'Missing DEX dependency')
                edge = edge.replace(STRIP, b'')
            # The NOTICE phony targets are order-only, not build inputs.
            edge = re.sub(rb' NOTICE-TARGET-\S+', b'', edge)
            edge = re.sub(rb' \|\| *\n', b'\n', edge)
            edge = definition+edge
        else:
            modules.add(file.rfind(b'\n# Module:', 0, pos))
        chosen[i, pos] = edge
        todo.extend(d for d in deps if d not in (b'|', b'||'))
    missing = sorted(imports-outputs)
    require(not missing, 'Unresolved graph inputs: '+str([x[-105:] for x in missing[:5]]))
    require(not leaves & outputs and -1 not in modules, 'Conflicting modules')
    soong = files[1]
    parts = [soong[:soong.find(b'\n# Module:')]]
    for pos in sorted(modules):
        end = soong.find(b'\nbuild ', pos)
        require(end > pos, 'Missing Soong module')
        parts.append(soong[pos:end])
    parts.extend(chosen[key] for key in sorted(chosen))
    print(f'Isolated {len(chosen)} rules, {len(modules)} Soong variants, {len(leaves)} inputs', flush=True)
    return b'\n'.join(parts), leaves, outputs


def stage(root, graph, leaves, outputs):
    dest = root/'out'
    dest.mkdir()
    (dest/'empty').mkdir()
    hosts = (Path('host/linux-x86'), Path('soong/host/linux-x86'))
    paths = set()
    for name in leaves:
        if not name.startswith(PREFIX):
            continue
        path = Path(os.fsdecode(name)).relative_to(OUT)
        require('..' not in path.parts, 'Input traversal')
        if path.suffix == '.toc' and (OUT/path.with_suffix('')).is_file():
            paths.add(path.with_suffix(''))
        paths.add(path)
    for path in sorted(set(hosts) | paths):
        if path not in hosts and any(host in path.parents for host in hosts):
            continue
        src, dst = OUT/path, dest/path
        require((src.is_file() or path in hosts and src.is_dir()) and
                os.fsencode(src) not in outputs and dst.resolve() == dst, 'Input boundary')
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.symlink_to(src)
    for name in outputs:
        path = dest/Path(os.fsdecode(name)).relative_to(OUT)
        require(path == path.resolve() and not path.exists(), 'Unsafe target')
    for loc in ('host', 'soong/host'):
        require(not any(n.startswith(os.fsencode(OUT/loc/'linux-x86')+b'/') for n in outputs),
                'Must not build host tools')
    # The vendor libc sysroot is an include path, not an explicit Ninja input.
    headers = Path('soong/.intermediates/bionic/libc/libc.llndk/'
                   'android_arm64_armv8-a_cortex-a53_vendor_shared/gen/include')
    require((OUT/headers/'features.h').is_file(), 'Missing vendor libc headers')
    mapped_graph = graph.replace(ORIGINAL, os.fsencode(dest))
    mapped_graph = mapped_graph.replace(os.fsencode(dest/headers), os.fsencode(OUT/headers))
    # Only the first product of the libchrome include generator is present
    # as a direct dependency. Use the complete existing tree for -I only.
    chrome = Path('soong/.intermediates/external/libchrome/libchrome-include/gen/external/libchrome')
    require((OUT/chrome/'base/bind.h').is_file(), 'Missing libchrome headers')
    mapped_graph = mapped_graph.replace(b'-I'+os.fsencode(dest/chrome), b'-I'+os.fsencode(OUT/chrome))
    # Some AIDL rules only list the .cpp as an input. Include their matching
    # generated headers directly from the same Q build, without linking back
    # any writable output directory.
    for library, header in [
        ('system/security/keystore/libkeystore_aidl', 'android/security/keystore/IKeystoreService.h'),
        ('frameworks/av/media/libaudioclient/libaudioclient', 'android/media/IAudioRecord.h'),
        ('frameworks/native/libs/binder/libbinder', 'android/content/pm/IPackageManagerNative.h'),
    ]:
        include = Path('soong/.intermediates')/library
        folders = [x.relative_to(OUT) for x in (OUT/include).glob('android_arm*_core_shared*/gen/aidl')
                   if b'-I'+os.fsencode(dest/x.relative_to(OUT)) in mapped_graph]
        require(len(folders) == 2, 'Changed AIDL include paths for '+library)
        for folder in folders:
            regular(OUT/folder/header)
            mapped_graph = mapped_graph.replace(b'-I'+os.fsencode(dest/folder), b'-I'+os.fsencode(OUT/folder))
    (root/'build.ninja').write_bytes(mapped_graph)
    return dest/PRODUCT.relative_to(OUT)


def ninja(root, product):
    require(sha(regular(NINJA)) == NINJA_HASH, 'Unexpected ninja')
    tmp = root/'tmp'
    tmp.mkdir()
    env = dict(HOME=str(tmp), TMPDIR=str(tmp), OUT_DIR=str(root/'out'),
               ANDROID_BUILD_TOP=str(NATIVE), ANDROID_PRODUCT_OUT=str(product),
               JAVA_HOME=str(JDK), JAVA_TOOL_OPTIONS=f'-Xmx2048m -Djava.io.tmpdir={tmp}',
               PATH=':'.join(map(str, [JDK/'bin', NATIVE/'prebuilts/build-tools/path/linux-x86',
                                        HOST/'bin', '/usr/bin', '/bin'])),
               LD_LIBRARY_PATH=f'{HOST}/lib64:{SDK}/lib64', LC_ALL='C.UTF-8',
               NINJA_STATUS='[%f/%t] ', PYTHONDONTWRITEBYTECODE='1')
    # Check that the kernel actually denies writes beyond the staging area.
    # Use a probe owned by this run. Do not test against retained files.
    probe = root.parent/'write-probe'
    probe.touch(exist_ok=False)
    guard = ('import sys,os\ntry: os.open(sys.argv[1],os.O_WRONLY)\n'
             'except PermissionError: sys.exit(0)\nsys.exit(1)')
    args = dict(env=env, cwd=NATIVE, preexec_fn=lambda: lock_writes(root))
    subprocess.run([sys.executable, '-B', '-c', guard, probe], check=True, **args)
    cmd = [NINJA, '-f', root/'build.ninja', '-j1']
    with (root/'ninja-local.log').open('x', encoding='utf-8') as log:
        for label, flags, targets in [('plan', ['-n'], GOALS), ('hardware', [], GOALS[3:]),
                                     ('app', [], [PACKAGE]), ('stack', [], GOALS[1:3])]:
            print(f'Running Bluetooth {label}', flush=True)
            with subprocess.Popen([*cmd, *flags, *(product/name for name in targets)],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, errors='replace', **args) as child:
                for line in child.stdout:
                    log.write(line)
                    match = re.match(r'\[(\d+)/(\d+)\] ', line)
                    if label != 'plan' and match and int(match[1]) % 50 == 0:
                        log.flush()
                        print(f'{label}: {match[1]}/{match[2]}', flush=True)
                require(child.wait() == 0, 'Ninja failed. Inspect the private local log in staging.')


def main():
    work, output = workspace()
    root = work/'bt'
    root.mkdir()
    cert = regular(KEYS/'platform.x509.pem')
    require(hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest() == PLATFORM_CERT,
            'Unexpected product signer')
    with mapped(KATI) as kati, mapped(SOONG) as soong:
        graph, leaves, outputs = slice_graph([kati, soong])
    product = stage(root, graph, leaves, outputs)
    ninja(root, product)
    verify_cert(product/PACKAGE)
    with zipfile.ZipFile(product/PACKAGE) as apk:
        require(apk.testzip() is None and apk.read('classes.dex').startswith(b'dex\n'), 'Missing DEX')
    files = {name: sha(regular(product/name)) for name in GOALS}
    json_write(output/'bluetooth-stack.json', {'goals': files, 'installed': False,
                                               'platform_certificate': PLATFORM_CERT})


if __name__ == '__main__':
    main()
