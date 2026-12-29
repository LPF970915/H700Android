"""Targeted user build against the retained, read-only Android 10 intermediates.

Only invoked by build_feedback.py inside the constrained build scope. Read the
two pinned Ninja graphs for flags. No Ninja action, shell command from a graph,
source preparation script, device operation or write to the original out tree.
"""
import hashlib
import os
from pathlib import Path
import re
import shlex
import ssl
import struct
import subprocess
import zipfile
import zlib

from build_navigation_fix import KEYS, NATIVE, PLATFORM_CERT, REPO, TOOL_PINS
from verify_002 import json_write, regular, require, sha
from package_h700_v6a import constrained

OUT = Path('/home/lpf/roc-os-user-20261104/out')
PRODUCT = OUT / 'target/product/roc_os_source64'
HOST = OUT / 'soong/host/linux-x86'
FRAMEWORK = OUT / 'soong/.intermediates/frameworks/base/framework/android_common/combined/framework.jar'
SDK = NATIVE / 'prebuilts/sdk/tools/linux'
JDK = NATIVE / 'prebuilts/jdk/jdk9/linux-x86'
JAVAC = JDK / 'bin/javac'
CC = NATIVE / 'prebuilts/clang/host/linux-x86/clang-r353983c/bin'
KATI = OUT / 'build-roc_os_release_candidate.ninja'
SOONG = OUT / 'soong/build.ninja'
WIFI = OUT / 'target/common/obj/JAVA_LIBRARIES/wifi-service.rocsource_intermediates'
PERM = OUT / 'soong/.intermediates/packages/apps/PermissionController/PermissionController/android_common'
STA = PRODUCT / 'obj/EXECUTABLES/wpa_supplicant_intermediates'
HIDL = PRODUCT / 'obj/STATIC_LIBRARIES/libwpa_hidl_intermediates'
RTL = PRODUCT / 'obj/STATIC_LIBRARIES/lib_driver_cmd_rtl_intermediates'
OVERLAY = REPO / 'build-support/public/overlay'
PROVISION = REPO / 'android/h700-android10/device/roc/roc_os_release_candidate/Provisioning'
IE = 'frameworks/opt/net/wifi/service/java/com/android/server/wifi/util/InformationElementUtil.java'
HOME = 'packages/apps/PermissionController/src/com/android/packageinstaller/role/model/HomeRoleBehavior.java'
MK = 'external/wpa_supplicant_8/wpa_supplicant/Android.mk'
WIFI_JAR = 'system/framework/wifi-service.rocsource.jar'
HOME_APK = 'system/priv-app/PermissionController/PermissionController.apk'
SETUP_APK = 'system/priv-app/ROCReleaseProvisioning/ROCReleaseProvisioning.apk'
FIRST_APK = 'system/product/priv-app/Provision/Provision.apk'
FIRST_SOURCE = OVERLAY/'packages/apps/Provision'
FIRST_PARENT = 'd7241e612b044cc36dafd601c2e85c3853c0f3b4ca135e66f8ba9714b2b29772'
WPA_BIN = 'vendor/bin/hw/wpa_supplicant'
PARENT = {
    WIFI_JAR: 'd60774c0fc840e64876297cde6994c87a3f0b56196aad32e58f4f17f8de0e07d',
    HOME_APK: '2fdedc7c17f076852fe2f62d9165aa3402d0c1764b26438bec143a1afd2e5528',
    SETUP_APK: 'f02bedcdc4e9240fc71f8d8f72e1b019bddd77234a629de64dd0cc3d4ea47591',
    WPA_BIN: '913d9e7bfe4e419ba330a3bf9d1a924935384e659a99d36766b73a5c2237fd61',
}
PINS = {
    FRAMEWORK: 'c52d7d92fa0e272f5a10923800f293dfb683b5f5733d6ba6e80b619d4db21585',
    KATI: '8de6558cb6cdc2d88fd8f17f5e9992d17e289539a7f3552712e02346ab1f563c',
    SOONG: '0c01b1a0eae18b1efd8359acb85b881b9d786cf4794a90abab0879e8f4746ea7',
    PERM / 'combined/PermissionController.jar': '7e19279a4ca7c1503eba11345e3c2abbb71892d177b033417a697f350bbe44f8',
    WIFI / 'classes.jar': '87f81002f8b76b1135038365b05af4b9754f7bbb41c60c1a2a6a2d8028cb4b33',
    NATIVE / IE: '277e78f29dfe26935ded5397e39cffd201b32c68d35addcb7759554335be89ad',
    NATIVE / HOME: 'eefe056ce79961c114b00e47044eb8ac96f7bdebf11d602a9294d4a2bb5878ad',
    NATIVE / MK: 'c10e73e5b0573e8b152ff9d9de9e44896f832ac582c9f0cb5fbe51c97dfa8e94',
    **{NATIVE / k: v for k, v in TOOL_PINS.items()},
    **{PRODUCT / k: v for k, v in PARENT.items() if k != SETUP_APK},
}


def provisioning_classpath():
    # ROCReleaseProvisioning uses platform_apis. The SDK's API 29 system
    # stubs omit UsbManager's unlocked-functions contract.
    require(sha(FRAMEWORK) == PINS[FRAMEWORK], 'Unexpected Android 10 framework')
    return os.pathsep.join(map(str, [FRAMEWORK, NATIVE/'prebuilts/sdk/29/system/android.jar']))


def run(*args, capture=False, extra=None):
    # The Android 10 clang wrappers use /usr/bin/env python. Use the BSP
    # interpreter locally without changing the host or the source tree.
    paths = [str(JDK/'bin'), str(NATIVE/'prebuilts/build-tools/path/linux-x86'), os.environ['PATH']]
    env = os.environ | {'JAVA_HOME': str(JDK), 'PATH': ':'.join(paths), 'PYTHONDONTWRITEBYTECODE': '1',
                        'LD_LIBRARY_PATH': f'{HOST}/lib64:{SDK}/lib64', 'LC_ALL': 'C.UTF-8'}
    result = subprocess.run([str(arg) for arg in args], cwd=NATIVE, env=env | (extra or {}),
                            stdout=subprocess.PIPE if capture else None, text=True)
    require(result.returncode == 0, f'{Path(args[0]).name} failed ({result.returncode})')
    return result.stdout


def rules():
    java, native = {}, []
    tags = [str(f).encode() + b'/' for f in (WIFI, STA, HIDL, RTL)]
    with KATI.open('rb') as file:
        for line in file:
            if not line.startswith(b' command = ') or not any(t in line for t in tags):
                continue
            command = line[11:].decode().strip()
            if 'soong_javac_wrapper' in command and 'wifi-service.rocsource_intermediates' in command:
                args = shlex.split(shlex.split(command)[2])
                for key in ('-bootclasspath', '-classpath'):
                    java[key] = args[args.index(key)+1]
            elif '/bin/d8 ' in command and 'wifi-service.rocsource_intermediates' in command:
                args = shlex.split(shlex.split(command)[2])
                java['d8'] = args[args.index('--output')+2:args.index('--min-api')+2]
            elif ' -MF ' in command or (' -pie ' in command and f'-o {STA}/LINKED/' in command):
                native.append(shlex.split(shlex.split(command)[2]))
    keep = False
    continuation = ''
    with SOONG.open() as file:
        for line in file:
            if continuation:
                line = line.lstrip()
            if line.endswith('$\n'):
                continuation += line[:-2]
                continue
            line, continuation = continuation + line.strip(), ''
            if line.startswith('build '):
                keep = str(PERM) in line[:240] and (': g.java.r8 ' in line or ': g.java.javac ' in line)
            if keep and line.split(' ', 1)[0] in ('bootClasspath', 'classpath', 'r8Flags'):
                name, value = line.split(' = ', 1)
                java[name] = shlex.split(value)
                if name == 'r8Flags':
                    break
    require(set(java) == {'bootClasspath', 'classpath', 'r8Flags', '-bootclasspath', '-classpath', 'd8'}
            and java['d8'][-2:] == ['--min-api', '29'] and '-dontobfuscate' in java['r8Flags'],
            'Unexpected Android Java flags')
    return java, native


def supplicant(work, commands):
    """Recompile every STA object, including the C++ HIDL and RTL consumers.

    The retained graph has SAE via the global hostapd config. Apply exactly the
    two deltas tested against the real Make fragment. Leave hostapd untouched.
    """
    dest = {src: work / src.name for src in (STA, HIDL, RTL)}
    groups = {src: [] for src in dest}
    linker = None
    for args in commands:
        output = Path(args[args.index('-o')+1])
        group = next((d for d in dest if output.is_relative_to(d)), None)
        if group is None:
            continue
        if output == STA / 'LINKED/wpa_supplicant':
            require(linker is None and NATIVE / args[0] == CC / 'clang++', 'Unexpected linker')
            linker = args
            continue
        if output == STA / 'src/common/sae.o':
            continue
        require(output.suffix == '.o' and args[0] == 'PWD=/proc/self/cwd'
                and (NATIVE / args[1]) in (CC / 'clang', CC / 'clang++')
                and args.count('-DCONFIG_SAE') == 1, 'Unexpected C/C++ flags')
        args = args[1:]
        args.remove('-DCONFIG_SAE')
        args = [arg.replace(str(group)+'/', str(dest[group])+'/') for arg in args]
        includes = args.index('$$(cat')
        require(args[includes+1] == str(dest[group] / 'import_includes')+')', 'Unknown includes')
        args[includes:includes+2] = shlex.split(regular(group / 'import_includes').read_text())
        obj = Path(args[args.index('-o')+1])
        dep = Path(args[args.index('-MF')+1])
        require(dep == obj.with_suffix('.d') and obj.resolve().is_relative_to(work)
                and not any('$' in arg for arg in args), 'Unsafe compiler output/expansion')
        obj.parent.mkdir(exist_ok=True, parents=True)
        groups[group].append((obj, args))
    require(linker and [len(groups[g]) for g in dest] == [176, 8, 1], 'Missing arm64 objects')
    require(linker.count(str(STA / 'src/common/sae.o')) == 1, 'Unexpected STA linkage')
    linker.remove(str(STA / 'src/common/sae.o'))
    for group, entries in groups.items():
        print(f'Compiling {len(entries)} objects for {group.name}', flush=True)
        linker = [a.replace(str(group)+'/', str(dest[group])+'/') for a in linker]
        for obj, args in entries:
            run(*args, extra={'PWD': '/proc/self/cwd'})
            regular(obj)
        if group != STA:
            archive = dest[group] / ('libwpa_hidl.a' if group == HIDL else 'lib_driver_cmd_rtl.a')
            require(str(archive) in linker, 'Missing static library')
            run(CC / 'llvm-ar', 'rcsD', archive, *[o for o, _ in entries])
    linked = dest[STA] / 'LINKED/wpa_supplicant'
    require(Path(linker[linker.index('-o')+1]) == linked and not any('$' in a for a in linker)
            and {a for a in linker if a.startswith(str(dest[STA])) and a.endswith('.o')}
            == {str(o) for o, _ in groups[STA]}, 'Unexpected local link inputs')
    linked.parent.mkdir()
    run(*linker)
    binary = work / 'wpa_supplicant'
    run('build/soong/scripts/strip.sh', '-i', linked, '-o', binary, '-d', work/'strip.d',
        '--keep-mini-debug-info', extra={
            'CLANG_BIN': str(CC),
            'CROSS_COMPILE': 'prebuilts/gcc/linux-x86/aarch64/aarch64-linux-android-4.9/bin/aarch64-linux-android-',
            'XZ': 'prebuilts/build-tools/linux-x86/bin/xz'})
    def libs(path):
        blob = regular(path).read_bytes()
        require(blob[:6] == b'\x7fELF\x02\x01' and blob[18:20] == b'\xb7\x00', 'Wrong executable ABI')
        return re.findall(r'Shared library: \[(.*?)\]', run('readelf', '-d', path, capture=True))
    require(libs(binary) == libs(PRODUCT / WPA_BIN) and sha(binary) != PARENT[WPA_BIN],
            'STA dynamic dependency drift or unchanged executable')
    symbols = run('readelf', '-Ws', linked, capture=True)
    require('sae_parse_commit' not in symbols and 'wpa_supplicant_init' in symbols, 'STA symbol check')
    return binary


def replace_classes(parent, changed, stem, target):
    files = {f.relative_to(changed).as_posix(): f for f in changed.rglob('*.class')}
    pattern = re.compile(re.escape(stem) + r'(\$[^/]*)?\.class$')
    require(stem+'.class' in files and all(pattern.fullmatch(k) for k in files), 'Extra javac outputs')
    with zipfile.ZipFile(parent) as old, zipfile.ZipFile(target, 'x') as new:
        require(stem+'.class' in old.namelist(), 'Missing original class')
        for name in old.namelist():
            if name.endswith('.class') and not pattern.fullmatch(name):
                new.writestr(name, old.read(name))
        for name, file in sorted(files.items()):
            new.writestr(name, file.read_bytes())


def checked_dex(directory, *needles):
    require(list(directory.glob('*.dex')) == [directory/'classes.dex'], 'Expected a single DEX')
    return normalize_dex((directory/'classes.dex').read_bytes(), *needles)


def normalize_dex(data, *needles):
    require(data[:4] == b'dex\n' and struct.unpack_from('<III', data, 32) == (len(data), 112, 0x12345678)
            and all(needle.encode() in data[112:] for needle in needles), 'DEX content mismatch')
    require(struct.unpack_from('<I', data, 8)[0] == zlib.adler32(data[12:]), 'DEX checksum')
    if data[12:32] != hashlib.sha1(data[32:]).digest():
        # The legacy Android 10 toolchain has a known 52-byte-short signature
        # computation. Accept only that exact pattern. Preserve its raw output.
        require(data[12:32] == hashlib.sha1(data[32:-52]).digest(), 'Unknown DEX signature')
        body = hashlib.sha1(data[32:]).digest() + data[32:]
        data = data[:8] + struct.pack('<I', zlib.adler32(body)) + body
    require(data[12:32] == hashlib.sha1(data[32:]).digest(), 'DEX signature')
    return data


def payload(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        require(len(set(names)) == len(names), 'Duplicate zip members')
        return {n: z.read(n) for n in names if not re.fullmatch(
            r'META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))', n, re.I)}


def verify_cert(apk, expected=PLATFORM_CERT):
    info = run(JDK/'bin/java', '-Xmx256m', '-jar', SDK/'lib/apksigner.jar', 'verify',
               '--min-sdk-version', '29', '--max-sdk-version', '29', '--print-certs', apk, capture=True)
    require(re.findall(r'certificate SHA-256 digest: ([a-f0-9]+)', info) == [expected],
            'Unexpected app signing identity')


def install_dex(directory, original, name, dex):
    raw, aligned = directory/'new.zip', directory/'aligned.zip'
    expected = payload(original)
    expected['classes.dex'] = dex
    with zipfile.ZipFile(original) as src, zipfile.ZipFile(raw, 'x') as out:
        for info in src.infolist():
            if info.filename in expected and info.filename != 'classes.dex':
                out.writestr(info, src.read(info.filename))
        out.writestr(zipfile.ZipInfo('classes.dex'), dex, compress_type=zipfile.ZIP_STORED)
    run(SDK/'bin/zipalign', '-p', '4', raw, aligned)
    output = directory/Path(name).name
    if name.endswith('.apk'):
        role, signer = 'platform', PLATFORM_CERT
        if name == 'system/app/LeanbackIME/LeanbackIME.apk':
            from check_feedback_ime import APK_PIN, CERT, DEX_SHA
            require(sha(original) == APK_PIN and hashlib.sha256(dex).hexdigest() == DEX_SHA,
                    'Refuse signing unexpected input method')
            role, signer = 'releasekey', CERT
        cert = regular(KEYS/(role+'.x509.pem'))
        require(hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest() == signer,
                'Unexpected production certificate')
        run(JDK/'bin/java', '-Xmx256m', '-jar', SDK/'lib/apksigner.jar', 'sign', '--min-sdk-version', '29',
            '--key', regular(KEYS/(role+'.pk8')), '--cert', cert, '--out', output, aligned)
        verify_cert(output, signer)
    else:
        aligned.rename(output)
    run(SDK/'bin/zipalign', '-c', '4', output)
    require(payload(output) == expected, 'Unexpected resource change')
    return output


def candidate_setup(work):
    """Recreate only the historical test1 input, without touching the checkout."""
    target = work/'test1-src'
    java = 'src/com/roc/os/provisioning/'
    expected = {
        'AndroidManifest.xml': 'c73b0dbf0af42df35666d7310a43909e382e8a10ce65f0dce48cb908f8664c0e',
        java+'ProvisionPolicy.java': 'b765ee3b61438adf29454ff3eb19736795b6ed448baa80ec29801ad75388a530',
        java+'ProvisionReceiver.java': '9c0ca62909a8d35e7f72065d42f2dc06566cb94f8032b5cc841a15181905934e'}
    manifest = (PROVISION/'AndroidManifest.xml').read_bytes().replace(
        b'android:versionCode="5" android:versionName="1.4-usb-default"',
        b'android:versionCode="4" android:versionName="1.3-first-boot"')
    receiver = (PROVISION/java/'ProvisionReceiver.java').read_bytes()
    receiver = (receiver[:receiver.index(b' // Android 10 stores the unlocked')] +
                receiver[receiver.index(b' private interface Action'):]).replace(b'&&usbReady', b'')
    drop = (b'android.hardware.usb.UsbManager', b'android.os.SystemClock', b'boolean usbReady=')
    files = {
        'AndroidManifest.xml': b''.join(s for s in manifest.splitlines(True) if b'MANAGE_USB' not in s),
        java+'ProvisionPolicy.java': (PROVISION/java/'ProvisionPolicy.java').read_bytes(),
        java+'ProvisionReceiver.java': b''.join(s for s in receiver.splitlines(True)
                                                if not any(key in s for key in drop))}
    require({k:hashlib.sha256(v).hexdigest() for k,v in files.items()} == expected,
            'Historical test1 setup sources differ from the compilation receipt')
    (target/java).mkdir(parents=True)
    for name, data in files.items():
        with (target/name).open('xb') as f:
            f.write(data)
    return target


def java_components(work, opts, targets=(SETUP_APK, HOME_APK, WIFI_JAR), *, test1=False):
    result = {}
    require(tuple(targets) in ((SETUP_APK,), (SETUP_APK, HOME_APK, WIFI_JAR)) or
            (tuple(targets) == (SETUP_APK, FIRST_APK) and not test1), 'Invalid target set')
    if HOME_APK in targets:
        verify_cert(PRODUCT/HOME_APK)
    common = ['-source', '8', '-target', '8', '-g:source,lines', '-encoding', 'UTF-8',
              '-sourcepath', '', '-proc:none', '-XDstringConcat=inline']
    for target in targets:
        print('Compiling ' + target, flush=True)
        d = work/Path(target).stem
        d.mkdir()
        classes, dex = d/'classes', d/'dex'
        classes.mkdir()
        dex.mkdir()
        combined = d/'input.jar'
        original = PRODUCT/target
        if target in (SETUP_APK, FIRST_APK):
            first = target == FIRST_APK
            options = []
            if first:
                require(sha(regular(original)) == FIRST_PARENT, 'Unexpected AOSP Provision')
                verify_cert(original)
                options = ['--min-sdk-version', '29', '--target-sdk-version', '29',
                           '--version-code', '29', '--version-name', '10']
            original = d/'resources.apk'
            source = FIRST_SOURCE if first else (candidate_setup(work) if test1 else PROVISION)
            run(SDK/'bin/aapt', 'package', *options, '-M', source/'AndroidManifest.xml',
                '-I', NATIVE/'prebuilts/sdk/29/public/android.jar', '-F', original)
            sources = sorted((source/'src').rglob('*.java'))
            run(JAVAC, *common, '-classpath', provisioning_classpath(),
                '-d', classes, *sources)
            run(JDK/'bin/jar', 'cf', combined, '-C', classes, '.')
            run(HOST/'bin/d8', '--min-api', '29', '--lib', NATIVE/'prebuilts/sdk/29/system/android.jar',
                '--output', dex, combined)
            usb = () if test1 else ('usb_mtp_default_v1', 'setScreenUnlockedFunctions',
                                    'getScreenUnlockedFunctions')
            if first:
                data = checked_dex(dex, 'roc_os_release_candidate', 'com.overdevs.at4k.MainActivity',
                                   'setHomeActivity', 'setComponentEnabledSetting', 'RocFirstHome')
            else:
                data = checked_dex(dex, 'navigation_default_v1', 'home_default_v1', 'network_default_v1',
                                   'keyboard_default_v1', 'wallpapers_v1', 'com.overdevs.at4k', *usb)
        elif target == HOME_APK:
            parent = PERM/'combined/PermissionController.jar'
            run(JAVAC, *common, *opts['bootClasspath'], '-classpath',
                str(parent)+':'+opts['classpath'][1], '-d', classes, OVERLAY/HOME)
            replace_classes(parent, classes, 'com/android/packageinstaller/role/model/HomeRoleBehavior', combined)
            run(HOST/'bin/r8-compat-proguard', '-JXmx2048M', '-JXX:TieredStopAtLevel=1',
                '-injars', combined, '--output', dex, '--force-proguard-compatibility',
                '--no-data-resources', '-printmapping', d/'mapping', *opts['r8Flags'])
            data = checked_dex(dex, 'com.overdevs.at4k', 'roc_os_release_candidate', 'HomeRoleBehavior')
        else:
            parent = WIFI/'classes.jar'
            run(JAVAC, *common, '-bootclasspath', opts['-bootclasspath'], '-classpath',
                str(parent)+':'+opts['-classpath'], '-d', classes, OVERLAY/IE)
            replace_classes(parent, classes, 'com/android/server/wifi/util/InformationElementUtil', combined)
            run(HOST/'bin/d8', '-JXmx2048M', '-JXX:TieredStopAtLevel=1', '--output', dex,
                *opts['d8'], combined)
            data = checked_dex(dex, 'roc_os_release_candidate', 'InformationElementUtil', 'RocAtomicFile')
        result[target] = install_dex(d, original, target, data)
        if target == SETUP_APK and test1:
            require(sha(result[target]) == '8293854491665f381d48823d1d2c97b1496d62ec19d6426db9e182d4e629c5f8',
                    'Historical setup APK does not match test1')
    return result


def build_android(root, work, output, *, test1=False):
    constrained()
    require(root == NATIVE and work.resolve().parent == Path('/home/lpf'), 'Unexpected build paths')
    sources = [OVERLAY/IE, OVERLAY/HOME, OVERLAY/MK, PROVISION/'AndroidManifest.xml',
               *sorted((PROVISION/'src').rglob('*.java')), Path(__file__)]
    pins = {p: sha(p) for p in sources}
    print('Validating retained Android 10 user inputs and pinned build flags', flush=True)
    for path, pin in PINS.items():
        require(sha(path) == pin, 'Android input changed: '+path.name)
    java, native = rules()
    artifacts = {WPA_BIN: supplicant(work, native)}
    artifacts.update(java_components(work, java, test1=test1))
    require(all(sha(p) == pin for p, pin in pins.items()), 'Sources changed during build')
    require(set(artifacts) == set(PARENT) and all(sha(f) != PARENT[k] for k, f in artifacts.items()),
            'Incomplete build')
    receipt = dict(parent_sha256=PARENT, compiled_sha256={k: sha(f) for k, f in artifacts.items()},
                   sources={p.relative_to(REPO).as_posix(): h for p, h in pins.items()},
                   test1_setup=test1, user_intermediates=True, physical_verified=False, platform_signature_verified=True,
                   sta_objects=176, hidl_objects=8, rtl_objects=1)
    json_write(output/'android-result.json', receipt)
    print('Android targets built and checked', flush=True)
    return artifacts
