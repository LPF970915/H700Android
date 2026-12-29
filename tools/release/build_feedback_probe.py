"""Optional standalone, unprivileged H700 field-check APK. No installation or ADB."""
import hashlib
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import zipfile

from feedback_android import HOST, JDK, NATIVE, PLATFORM_CERT, REPO, SDK, checked_dex, run
from feedback_review import json_write, regular, require, sha, workspace

SRC = Path(__file__).resolve().with_name('feedback_probe')
API = NATIVE/'prebuilts/sdk/29/public/android.jar'
WHEEL = REPO/'out/feedback-inputs-20261226/imageio_ffmpeg-0.6.0-py3-none-manylinux2014_x86_64.whl'
NAME = 'ROC_OfflineCheck_1.1.apk'
PINS = {
    WHEEL: 'c7e46fcec401dd990405049d2e2f475e2b397779df2519b544b8aab515195282',
    API: '17ec5ec253c45463160c5a37e9bae5f41b35184010cbdd9240749c7d30e1afd7',
    JDK/'bin/keytool': '99873cd7c846fc14f6b2f1f683c148ab1ca57f62eb182d8a8523cf8dfee4e655',
    JDK/'bin/javac': '8d6dd6678e9bd29f07ab988d7eae4fd58f995997cff8c7202e9e23113e90be1d',
    SDK/'bin/aapt': 'ad71b6a5dc04977ceb84697f45ef2e2c7e8e29f33c8a62f39205f0525fd52835',
    HOST/'bin/d8': '00584eecd4b24513003af36167c69584513a2dd4828657d0543384489a735763',
    HOST/'framework/d8.jar': 'd3c7cb526b3f7177c2bd020c39ff5c2afe5e1c35da42fcb89df2c2407834c8d4',
    SDK/'lib/apksigner.jar': 'b9b61b17a11523da8e10e454f35ef1093397014e22b67323576816456e64537c',
    HOST/'bin/zipalign': 'f9abc4cc73ef50da649eb0a81eef6aa89ce5d55d3b8b643a0296f272d0cdecb8',
}
VIDEOS = {
    'avc.mp4': ['-c:v', 'libx264', '-preset', 'veryfast', '-profile:v', 'baseline', '-bf', '0'],
    'hevc.mp4': ['-c:v', 'libx265', '-preset', 'ultrafast', '-tag:v', 'hvc1',
                 '-x265-params', 'pools=none:frame-threads=1:log-level=error:bframes=0:wpp=0'],
    'vp9.webm': ['-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '6',
                  '-row-mt', '0', '-tile-columns', '0', '-lag-in-frames', '0'],
}


def media(work):
    ffmpeg = work/'ffmpeg'
    with zipfile.ZipFile(WHEEL) as wheel:
        data = wheel.read('imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-v7.0.2')
    require(hashlib.sha256(data).hexdigest() ==
            'e7e7fb30477f717e6f55f9180a70386c62677ef8a4d4d1a5d948f4098aa3eb99', 'Unexpected FFmpeg')
    ffmpeg.write_bytes(data)
    ffmpeg.chmod(0o700)
    flags = [ffmpeg, '-nostdin', '-v', 'error', '-filter_threads', '1', '-threads', '1']
    videos = {}
    for name, params in VIDEOS.items():
        path = work/name
        subprocess.run([*flags, '-f', 'lavfi', '-i', 'testsrc2=size=640x360:rate=30', '-an',
                        '-frames:v', '121', '-pix_fmt', 'yuv420p', '-g', '30', '-b:v', '600k',
                        *params, '-threads', '1', path], check=True, timeout=90)
        output = subprocess.check_output([*flags, '-i', path, '-map', '0:v', '-threads', '1',
                                          '-f', 'framemd5', '-'], timeout=60, text=True)
        rows = [[x.strip() for x in l.split(',')] for l in output.splitlines() if not l.startswith('#')]
        require(len(rows) == 121 and len({r[2] for r in rows}) == len({r[-1] for r in rows}) == 121
                and all(int(r[4]) == 640*360*3//2 for r in rows), 'Bad test stream '+name)
        videos[name] = sha(path)
    return videos


def build(work):
    classes = work/'classes'
    classes.mkdir()
    tests = work/'tests'
    tests.mkdir()
    compile_args = [JDK/'bin/javac', '-encoding', 'UTF-8', '--release', '8', '-g:none']
    files = ['CheckActivity.java', 'VideoCheck.java', 'PanelCheck.java', 'FrameAudit.java',
             'WindowSamples.java', 'RowProbe.java']
    run(*compile_args, '-classpath', API, '-d', classes, *(SRC/f for f in files))
    suites = ('FrameAuditTest', 'RowProbeTest')
    run(*compile_args, '-cp', classes, '-d', tests, *(SRC/(s+'.java') for s in suites))
    for name in suites:
        run(JDK/'bin/java', '-cp', f'{classes}:{tests}', 'com.roc.offlinecheck.'+name)
    dex = work/'dex'
    dex.mkdir()
    run(HOST/'bin/d8', '--min-api', '29', '--lib', API, '--output', dex, *sorted(classes.rglob('*.class')))
    unsigned, aligned = work/'unsigned.apk', work/'aligned.apk'
    run(SDK/'bin/aapt', 'package', '-M', SRC/'AndroidManifest.xml', '-I', API, '-F', unsigned)
    with zipfile.ZipFile(unsigned, 'a') as apk:
        apk.writestr('classes.dex', checked_dex(dex, 'OMX.allwinner.video.decoder.', 'FrameAudit',
                                               'WindowSamples', 'RowProbe', 'RocScreenCheck'))
        for name in VIDEOS:
            apk.write(work/name, 'assets/'+name, compress_type=zipfile.ZIP_STORED)
    run(HOST/'bin/zipalign', '4', unsigned, aligned)
    return aligned


def sign(work, aligned, streams):
    # A fresh app-only test key is local to this one run. No platform key,
    # no password in the command line or build log, no key exported with APK.
    key = work/'local-check.p12'
    env = {'ROC_TEST_PASS': secrets.token_hex(24)}
    run(JDK/'bin/keytool', '-genkeypair', '-alias', 'check', '-keystore', key, '-storetype', 'PKCS12',
        '-storepass:env', 'ROC_TEST_PASS', '-keypass:env', 'ROC_TEST_PASS', '-keyalg', 'RSA', '-keysize',
        '2048', '-validity', '3650', '-dname', 'CN=ROC Offline Test Only', '-noprompt', extra=env)
    key.chmod(0o600)
    final, signer = work/NAME, [JDK/'bin/java', '-Xmx256m', '-jar', SDK/'lib/apksigner.jar']
    run(*signer, 'sign', '--ks', key, '--ks-pass', 'env:ROC_TEST_PASS', '--out', final, aligned, extra=env)
    text = run(*signer, 'verify', '--verbose', '--print-certs', final, capture=True)
    cert = re.search(r'certificate SHA-256 digest:\s*([0-9a-f]{64})', text)
    require(cert and cert[1] != PLATFORM_CERT and 'Number of signers: 1' in text
            and 'Verified using v3 scheme (APK Signature Scheme v3): true' in text, 'Unexpected test signer')
    run(HOST/'bin/zipalign', '-c', '4', final)
    tree = run(SDK/'bin/aapt', 'dump', 'xmltree', final, 'AndroidManifest.xml', capture=True)
    require('package="com.roc.offlinecheck"' in tree and 'uses-permission' not in tree and
            'versionName(0x0101021c)="1.1"' in tree and
            'sharedUserId' not in tree and tree.count('E: activity ') == 1, 'Unexpected application access')
    with zipfile.ZipFile(final) as apk:
        dex = apk.read('classes.dex')
        require(apk.testzip() is None and dex.startswith(b'dex\n') and
                hashlib.sha1(dex[32:]).digest() == dex[12:32] and b'FrameAuditTest' not in dex
                and b'RowProbeTest' not in dex
                and b'OMX.allwinner.video.decoder.' in dex, 'Bad application DEX')
        for name, digest in streams.items():
            item = apk.getinfo('assets/'+name)
            require(item.compress_type == zipfile.ZIP_STORED and
                    hashlib.sha256(apk.read(item)).hexdigest() == digest, 'Invalid APK test stream')
    return final, cert[1]


def main():
    work, output = workspace()
    subprocess.run([sys.executable, '-B', SRC.parent/'test_feedback_screencap_rows.py'], check=True)
    for file, pin in PINS.items():
        require(sha(regular(file)) == pin, 'Unexpected tool input '+file.name)
    streams = media(work)
    final, cert = sign(work, build(work), streams)
    target = output/NAME
    with target.open('xb') as dest, final.open('rb') as src:
        shutil.copyfileobj(src, dest)
    require(sha(target) == sha(final), 'APK handoff failed')
    report = dict(artifact=NAME, sha256=sha(target), signing_certificate=cert, hardware_tested=False,
                  permissions=[], streams=streams, decoded_host_frames_per_stream=121, installed=False)
    json_write(output/'probe-result.json', report)
    print('Standalone check APK SHA-256: '+report['sha256'])


if __name__ == '__main__':
    main()
