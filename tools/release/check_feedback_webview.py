"""Offline WebView compatibility checks. Do not launch, modify or re-sign an APK."""
import os
import re
import struct
import subprocess
import zipfile

from check_feedback_media import symbols
from feedback_android import JDK, REPO, SDK, run
from verify_002 import regular, require, sha

PACKAGE = 'com.android.webview'
LIB = 'libwebviewchromium.so'
TARGET = '/system/product/app/webview/webview.apk'
APK = REPO/'out/feedback-inputs-20261226/Cromite-v153-arm64_SystemWebView.apk'
# uazo/cromite, v153.0.8010.37-11507ac1061b5ea227806f5e84db5a57df6ccf6a,
# GitHub release asset 565583839 (arm64_SystemWebView.apk). Preserve its signature.
UPSTREAM = 'dcb233a86d58ca922f8aa08dd4216c9158450866286d727a1358e502e935baa3'
SIGNER = '633fa41d8211d6d0916a819b89668c6de92e64232da67f9d16fd81c3b7e923ff'
STOCK = 'af3239801c171997e6566ad6a03c6c6c0ae317e4d3b8151a9d3231511af1f89d'
OLD_CERT = '0c36c56fc987292638584955eb12d4fe93eaef265a2ca7964a1b431d521d9db0'
FRAMEWORK = '37ff73e1b9332c23c685c433e9b2bf9e810be8b36744b40dc172c192d37d1975'
ARCH = {'arm64-v8a': (64, 183, 1024), 'armeabi-v7a': (32, 40, 130)}


def signer(file):
    text = run(JDK/'bin/java', '-Xmx512m', '-jar', SDK/'lib/apksigner.jar', 'verify',
               '--min-sdk-version', '29', '--max-sdk-version', '29', '--print-certs',
               regular(file), capture=True)
    certs = re.findall(r'certificate SHA-256 digest: ([a-f0-9]{64})', text)
    require(len(certs) == 1, 'Expected one APK signer for Android 10')
    return certs[0]


def policy(config, badging, manifest, digest):
    require(config.count('E: webviewprovider (') == 1 and
            'packageName="com.android.webview"' in config and
            'availableByDefault=(type 0x12)0xffffffff' in config, 'Provider policy mismatch')
    require(digest == SIGNER and digest != OLD_CERT, 'Unexpected WebView signing key')
    require(badging.startswith("package: name='com.android.webview' versionCode='801003701' "
                               "versionName='153.0.8010.37' ") and
            "sdkVersion:'29'" in badging and "targetSdkVersion:'36'" in badging and
            not re.search(r'^uses-library:|^uses-split:|^package: .* split=', badging, re.M),
            'Unsupported WebView manifest')
    require('android:multiArch(0x0101048e)=(type 0x12)0xffffffff' in manifest and
            'android:extractNativeLibs(0x010104ea)=(type 0x12)0x0' in manifest and
            '"com.android.webview.WebViewLibrary"' in manifest and f'"{LIB}"' in manifest and
            'android:sharedUserId(' not in manifest and 'android:debuggable(' not in manifest,
            'Unsafe or incomplete WebView manifest')


def check_elf(data, abi, system):
    width, machine, limit = ARCH[abi]
    require(data[:7] == b'\x7fELF'+bytes((width//32, 1, 1)) and
            struct.unpack_from('<HH', data, 16) == (3, machine), 'Wrong native library ABI')
    # Android 10 loads uncompressed, page-aligned libs directly from this APK.
    # Inspect the actual PT_LOAD ranges, not the compressed file size.
    fd = os.memfd_create('webview-elf')
    with os.fdopen(fd, 'w+b') as f:
        f.write(data)
        f.flush()
        text = subprocess.run(['/usr/bin/readelf','-W','-l','-d','--dyn-syms',f'/proc/self/fd/{fd}'],
                              pass_fds=(fd,), check=True, capture_output=True, text=True).stdout
    loads = [l.split() for l in text.splitlines() if l.strip().startswith('LOAD ')]
    require(loads and 'TEXTREL' not in text, 'Invalid WebView ELF')
    end = 0
    for row in loads:
        offset, address, _, disk, size = (int(x,16) for x in row[1:6])
        require(offset+disk <= len(data) and disk <= size and (offset-address)%4096 == 0
                and not {'W','E'} <= set(''.join(row[6:-1])), 'Incompatible LOAD segment')
        end = max(end, address+size)
    require(end <= limit*1024**2, 'Insufficient WebView RELRO reservation')
    dependencies = re.findall(r'\(NEEDED\).*?\[([\w.+-]+)\]', text)
    public = {s.split()[0] for s in (system/'system/etc/public.libraries.txt').read_text().splitlines()
              if s.strip() and not s.lstrip().startswith('#')}
    require(dependencies and len(dependencies)==text.count('(NEEDED)') and
            set(dependencies) <= public, 'Unexpected private NDK dependency')
    directory = 'lib64' if width == 64 else 'lib'
    exports = set()
    for name in dependencies:
        root = system/'system'/directory
        if name in ('libm.so','libdl.so','libc.so'):
            root = system/'system/apex/com.android.runtime.release'/directory/'bionic'
        exports.update(symbols(root/name, width)[2])
    imports = {s.split('@')[0] for s in re.findall(r'\bGLOBAL\s+DEFAULT\s+UND\s+(\S+)', text)}
    require(imports and not imports-exports, 'Missing NDK symbols '+str(sorted(imports-exports)[:5]))
    return dict(load_end=end, max_reservation_mib=limit, imports=len(imports), needed=dependencies)


def inspect_apk(system, apk):
    require(regular(apk).stat().st_size == 305322500 and sha(apk)==UPSTREAM, 'Unknown provider APK')
    res = regular(system/'system/framework/framework-res.apk')
    require(sha(res) == FRAMEWORK, 'Unknown framework resources')
    aapt = SDK/'bin/aapt'
    config = run(aapt, 'dump', 'xmltree', res, 'res/xml/config_webview_packages.xml', capture=True)
    manifest = run(aapt, 'dump', 'xmltree', apk, 'AndroidManifest.xml', capture=True)
    badging = run(aapt, 'dump', 'badging', apk, capture=True)
    digest = signer(apk)
    policy(config, badging, manifest, digest)
    rejected = 0
    for n, value in [(0,config.replace(PACKAGE, 'unlisted')),
                     (1,badging.replace("sdkVersion:'29'", "sdkVersion:'30'")),
                     (1,badging+"\nuses-library:'absent'"),
                     (2,manifest.replace('multiArch','noMultiArch')),
                     (2,manifest.replace('WebViewLibrary','invalid')),
                     (2,manifest+'\nandroid:sharedUserId('), (3, OLD_CERT)]:
        args = [config, badging, manifest, digest]
        args[n] = value
        try:
            policy(*args)
        except ValueError:
            rejected += 1
    require(rejected == 7, 'WebView negative test unexpectedly accepted')
    results = {}
    with zipfile.ZipFile(apk) as z, apk.open('rb') as raw:
        require(z.testzip() is None and len(set(z.namelist()))==len(z.namelist()), 'Damaged provider')
        dex = z.read('classes.dex')
        require(dex[:8] == b'dex\n039\x00' and
                b'Lcom/android/webview/chromium/WebViewChromiumFactoryProviderForQ;' in dex,
                'Missing Android 10 factory')
        expected = {f'lib/{abi}/{item}' for abi in ARCH
                    for item in (LIB, 'libcrashpad_handler_trampoline.so')}
        require({k for k in z.namelist() if k.startswith('lib/')} == expected, 'Missing native library')
        for name in sorted(expected):
            entry = z.getinfo(name)
            raw.seek(entry.header_offset+26)
            offset = entry.header_offset+30+sum(struct.unpack('<HH',raw.read(4)))
            require(entry.compress_type==zipfile.ZIP_STORED and offset%4096==0,
                    'WebView direct load needs uncompressed aligned ELF')
            results[name] = check_elf(z.read(name), name.split('/')[1], system)
    return dict(version='153.0.8010.37', package=PACKAGE, signed_by=digest, sha256=UPSTREAM,
                native=results, unchanged_provider_list=True, unchanged_upstream_apk=True,
                rejected=rejected, clean_data_only=True, provider_runtime_verified=False)


def prepare(work, system, vendor):
    old = regular(system/TARGET[1:])
    require(sha(old)==STOCK and signer(old)==OLD_CERT, 'Unknown original WebView')
    require(regular(APK).resolve()==APK, 'Unexpected input redirect')
    dest = work/'upstream.apk'
    with APK.open('rb') as source, dest.open('xb') as output:
        while data := source.read(4*1024**2):
            output.write(data)
    return dict(system={TARGET:dest},vendor={}), inspect_apk(system, dest)


def audit(system, vendor):
    require(not list((system/TARGET[1:]).parent.rglob('*.?dex')), 'Stale provider preopt')
    return inspect_apk(system, system/TARGET[1:])
