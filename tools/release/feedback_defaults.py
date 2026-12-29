"""Incremental, detached combo2 build from the exact tested combo1 image."""
import gzip
import json
import os
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import feedback_combo
from build_feedback import BOOT_OFFSET, PARENT, digest, patch_boot, verify_ramdisk
from feedback_additions import populate
from feedback_android import (FIRST_APK, FIRST_PARENT, FIRST_SOURCE, FRAMEWORK, JDK,
                              NATIVE, PINS, PROVISION, SDK, SETUP_APK,
                              java_components, normalize_dex, verify_cert)
from feedback_image import (BUILD_PROP, FILE, PROVISION_PREOPT, RANGES, REPO, VERSION, metadata, parse,
                            parts, rewrite, run, tree_inventory, validate, write_image)
from feedback_review import (GENERAL_PREFIX, candidate, json_write, regular, require,
                             sha, verify, workspace)
from pack import GROW_ENTRY, GROW_SOURCE, grow_script
from source64.storage.replay_gpt import replay
from source64.storage.replay_seed import replay_seed
from source64.storage.test_grow_userdata import arm64_smoke
from test_feedback_first_home import run_home_tests
from test_feedback_usb import DEVICE, GRANTS, HOME_XML, PREFERRED, check_defaults, run_default_tests

BASE = VERSION+'-combo1'
NEXT = VERSION+'-combo2'
BASE_SHA = '1db4c8a5ca678d6f72565aa54a0b74d2e5d5290a88fa764a8b81b59999c0fcfe'
OLD_GROW = '24b0a5cb0cf2322eeaed34add37eecd7f349f93e6ff1bac3a7e17f654c55dd9f'
GRANT_PATH = '/system/etc/'+GRANTS
HOME_PATH = '/system/etc/'+PREFERRED
XML = {HOME_PATH: HOME_XML, GRANT_PATH: DEVICE/'configs'/Path(GRANTS).name}
XML_PINS = dict(zip(XML, (
    '267d77fa1c53f5aa74489a40d7a2d8caf7f330e97de93596306a7c100c775c1e',
    '478fc7a33f1d10f872d1ae2a42e8f089831c7db7c47a4464f37b4bf02af19db6')))
FIXED = dict(vendor='73ad3343661d1a6e4b6fb27b7eb6b67696149e4f88a914c54c84f6b818febdb0',
             userdata='00510e62096c9173211479f6d4d3c6bde3de9b1cb6f35812d3893ab74f88a54c',
             backup_gpt='ba9ba2c16fbb57653f2d5b221bb2f0c2ee698550f1d9dc33df30b5565d23c5dc')


def source_pins():
    files = [PROVISION/'AndroidManifest.xml', *sorted((PROVISION/'src').rglob('*.java')),
             FIRST_SOURCE/'AndroidManifest.xml', *sorted((FIRST_SOURCE/'src').rglob('*.java')),
             *XML.values(), GROW_SOURCE, Path(__file__),
             *(Path(__file__).with_name(p) for p in (
                 'feedback_android.py', 'feedback_image.py', 'feedback_review.py',
                 'check_feedback_radio_kernel.py', 'feedback_combo.py', 'build_feedback.py',
                 'test_feedback_first_home.py', 'test_feedback_usb.py',
                 'test_feedback_frame_readout.py', 'feedback_frame_readout.sh')),
             REPO/'build-support/public/source-manifest.json',
             *(REPO/'tools/source64/storage'/name for name in (
                 'replay_gpt.py', 'replay_seed.py', 'test_grow_userdata.py', 'layout.py'))]
    return {p.relative_to(REPO).as_posix(): sha(regular(p)) for p in files}


def check_apk(apk):
    verify_cert(apk)
    badging = run([SDK/'bin/aapt', 'dump', 'badging', apk])
    require("name='com.roc.os.provisioning' versionCode='5' versionName='1.4-usb-default'" in badging
            and "uses-permission: name='android.permission.MANAGE_USB'" in badging,
            'Setup version or permission mismatch')
    return sha(regular(apk))


def check_first(apk):
    verify_cert(apk)
    badging = run([SDK/'bin/aapt', 'dump', 'badging', apk])
    require("name='com.android.provision' versionCode='29' versionName='10'" in badging
            and "uses-permission: name='android.permission.SET_PREFERRED_APPLICATIONS'" in badging
            and "targetSdkVersion:'29'" in badging, 'Unexpected first HOME installer')
    with zipfile.ZipFile(apk) as pkg:
        dex = pkg.read('classes.dex')
        require(not pkg.testzip() and dex == normalize_dex(dex, 'setHomeActivity', 'RocFirstHome',
                'com.overdevs.at4k.MainActivity', 'roc_os_release_candidate'), 'Invalid Provision DEX')
    return sha(regular(apk))


def build_setup(work):
    print('Checking Android tools and compiling Provision and ROCReleaseProvisioning', flush=True)
    for path, pin in PINS.items():
        if path == FRAMEWORK or path.is_relative_to(NATIVE):
            require(sha(path) == pin, 'Android input changed: '+path.name)
    apps = java_components(work, {}, (SETUP_APK, FIRST_APK))
    return apps, {SETUP_APK: check_apk(apps[SETUP_APK]), FIRST_APK: check_first(apps[FIRST_APK])}


def new_prefix(work, original):
    require(len(original) == RANGES['prefix'][1] and digest(original) == GENERAL_PREFIX,
            'Unknown combo1 prefix')
    replacements = {GROW_ENTRY: grow_script()}
    boot = original[BOOT_OFFSET:]
    after, changed = patch_boot(boot, replacements)
    verify_ramdisk(boot, after, replacements)
    require(changed[GROW_ENTRY]['before_sha256'] == OLD_GROW, 'Unexpected grow script')
    target = work/'prefix.raw'
    with target.open('xb') as stream:
        stream.write(original[:BOOT_OFFSET])
        stream.write(after)
    prefix = target.read_bytes()
    require(prefix[:BOOT_OFFSET] == original[:BOOT_OFFSET] and prefix[BOOT_OFFSET:] == after,
            'Boot partition readback mismatch')
    return target, dict(prefix_sha256=digest(prefix), replacements=changed,
                        **check_grow(prefix))


def check_grow(prefix, seed=None):
    entries = parse(gzip.decompress(parts(prefix[BOOT_OFFSET:])['ramdisk']['data']))
    nodes = {item['name']:item['data'] for item in entries}
    script = next(item for item in entries if item['name'] == GROW_ENTRY)
    require(len(nodes) == len(entries) and script['data'] == grow_script() and
            stat.S_ISREG(script['mode']) and script['mode'] & 0o111 and script['nlink'] == 1
            and script['uid'] == script['gid'] == 0, 'Wrong initramfs script')
    print('Testing shipped ARM64 GPT and ext4 tools on isolated regular files', flush=True)
    checks = dict(grow_script_sha256=digest(script['data']), ext4=arm64_smoke(nodes),
                  gpt=replay(prefix[:2048], nodes['grow/roc-grow-userdata-gpt']))
    if seed is not None:
        checks['seed'] = replay_seed(seed, prefix[:2048], nodes)
    return checks


def preflight(work):
    from build_feedback import check_emulation_limit
    print('Validating checked-in payloads, default policy and storage fixtures', flush=True)
    check_emulation_limit()
    manifest = validate(REPO/'build-support/public/source-manifest.json')
    require({k:sha(regular(v)) for k,v in XML.items()} == XML_PINS, 'Unexpected config XML')
    subprocess.run([sys.executable, '-B', REPO/'tools/release/test_feedback_frame_readout.py'],
                   check=True)
    subprocess.run([sys.executable, '-B', REPO/'tools/source64/storage/test_grow_userdata.py'],
                   check=True)
    subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', REPO/'tools/public_build'],
                   check=True)
    return dict(defaults=run_default_tests(), public_manifest=manifest['source_manifest_sha256'],
                factory_home=run_home_tests(work, NATIVE, FIRST_SOURCE, JDK))


def expected_meta(part, name):
    require(part == 'system', 'Expected system partition')
    folder = name == '/system/etc/preferred-apps'
    require(folder or name in XML, 'Unexpected setup path')
    return dict(kind='directory' if folder else 'regular', mode='0755' if folder else '0644',
                uid=0, gid=0, selinux='u:object_r:system_file:s0')


def check_meta(image, part):
    for name in [*XML, '/system/etc/preferred-apps']:
        require(metadata(image, name) == expected_meta(part, name), 'Wrong identity: '+name)


def audit_new(system, vendor):
    from feedback_review import COMBO2_APK, COMBO2_FIRST
    launcher = regular(system/'system/priv-app/ROCReleaseLauncher/AT4K.apk')
    launcher_pin = 'a8ebfceb70ae4c54946df415b8f6fdbbf8755700184aad318eb11846f23ef7cb'
    require(sha(launcher) == launcher_pin, 'Unexpected AT4K launcher')
    tree = run([SDK/'bin/aapt', 'dump', 'xmltree', launcher, 'AndroidManifest.xml'])
    activities = [a for a in tree.split('E: activity (')[1:]
                  if '"com.overdevs.at4k.MainActivity"' in a.split('E: intent-filter')[0]]
    require(len(activities) == 1 and 'android:exported(0x01010010)=(type 0x12)0xffffffff'
            in activities[0].split('E: intent-filter')[0] and
            any(all('android.intent.'+s+'"' in f for s in (
                'action.MAIN', 'category.HOME', 'category.DEFAULT'))
                for f in activities[0].split('E: intent-filter')[1:]), 'No usable AT4K HOME')
    require({n:sha(regular(system/n[1:])) for n in XML} == XML_PINS,
            'System default files differ')
    check_defaults(*[(system/n[1:]).read_bytes() for n in XML],
                   (PROVISION/'AndroidManifest.xml').read_bytes())
    require(check_apk(system/SETUP_APK) == COMBO2_APK, 'Unrecognized signed setup app')
    require(check_first(system/FIRST_APK) == COMBO2_FIRST
            and not any((system/n[1:]).exists() for n in PROVISION_PREOPT),
            'Unrecognized first HOME provisioning or stale optimized code')
    require(list((system/'system/etc/preferred-apps').iterdir()) ==
            [system/'system/etc'/PREFERRED], 'Conflicting system HOME rules')
    return dict(**feedback_combo.audit(system, vendor), defaults=run_default_tests(),
                setup_sha256=COMBO2_APK, first_home_sha256=COMBO2_FIRST,
                launcher_sha256=launcher_pin, xml=XML_PINS)


def check_ranges(ranges):
    from feedback_review import COMBO2_PREFIX
    require(ranges['prefix'] == COMBO2_PREFIX and all(ranges[k] == v for k,v in FIXED.items()),
            'Unexpected change to boot, vendor, userdata or GPT')
    require(ranges['system'] != 'a8204a668d9f133bd3c50fb152d3f5a11f45f0d7a9d53df0be33bac92d19d963',
            'Missing system update')


def verify_new(work, output, pin, sources, tests):
    details = output/'readback'
    details.mkdir()
    paths, report = verify(work, details, pin, version=NEXT, extra=audit_new)
    check_ranges(report['ranges'])
    check_meta(paths['system'], 'system')
    report['boot']['storage'] = check_grow(paths['prefix'].read_bytes(), paths['userdata'])
    require(source_pins() == sources, 'Sources changed during readback')
    report.update(sources=sources, preflight=tests)
    report.update(parent_sha256=BASE_SHA, version=NEXT, unchanged_ranges=sorted(FIXED))
    json_write(output/'verification.json', report)
    print('Independent combo2 verification passed: '+pin, flush=True)


def package_new(work, output, apps, apk_hashes, sources, tests):
    from feedback_review import COMBO2_APK, COMBO2_FIRST, COMBO2_PREFIX
    require(apk_hashes == {SETUP_APK: COMBO2_APK, FIRST_APK: COMBO2_FIRST},
            'Unexpected compilation result')
    details = output/'parent'
    details.mkdir()
    # Keep the parser fixtures and input boot prefix of each audit separate.
    previous = work/'parent'
    previous.mkdir()
    paths, source = verify(previous, details, BASE_SHA, version=BASE, extra=feedback_combo.audit)
    require(source['raw_sha256'] ==
            '91c7adf8c23d986110ec27ad0c64640719d84514d285c1e2e14d1d17ac8bf66f', 'Wrong parent IMG')
    report = dict(schema=1, passed=False, version=NEXT, parent_sha256=BASE_SHA, sources=sources,
                  preflight=tests, physical_device_tested=False, release_approved=False,
                  full_android_rebuild=False, preauthorized_adb_keys=False)
    try:
        print('Updating only the grow script inside the checked boot archive', flush=True)
        paths['prefix'], report['boot'] = new_prefix(work, paths['prefix'].read_bytes())
        require(report['boot']['prefix_sha256'] == COMBO2_PREFIX, 'Unexpected boot prefix')
        print('Installing the signed setup app and Android HOME/USB defaults', flush=True)
        system = previous/'system'
        # Only the private extraction is writable. Leave the original gzip intact.
        require(paths['system'] == previous/'system.raw' and not (work/'system.raw').exists(),
                'Unexpected system image location')
        paths['system'] = regular(paths['system']).rename(work/'system.raw')
        records = tree_inventory(system)
        build = rewrite(system/BUILD_PROP[1:], work/'version.prop', [
            ('ro.build.display.id=ROC_OS_ARM64_ver'+BASE, 'ro.build.display.id=ROC_OS_ARM64_ver'+NEXT),
            ('ro.roc.os.version='+BASE, 'ro.roc.os.version='+NEXT)])
        require(records['/'+FIRST_APK]['sha256'] == FIRST_PARENT and
                records[HOME_PATH]['sha256'] == XML_PINS[HOME_PATH], 'Unexpected factory defaults')
        changes = {BUILD_PROP: build, **{'/'+k:v for k,v in apps.items()}}
        payloads = {**changes, GRANT_PATH: XML[GRANT_PATH]}
        report['system'] = populate('system', paths['system'], records, payloads, work,
                                    files={GRANT_PATH:XML_PINS[GRANT_PATH]}, folders=[], replace_vendor=None,
                                    file_meta=expected_meta, check_metadata=check_meta,
                                    replacements=set(changes), preopt=PROVISION_PREOPT)
        report['variant'] = audit_new(work/'system-after', previous/'vendor')
        require(source_pins() == sources, 'Source change during build')
        print('Writing combo2 to a new local gzip and checking all ranges', flush=True)
        report.update(write_image(paths, json.loads(PARENT.read_bytes()), work, output,
                                  FILE.replace(VERSION, NEXT)))
        check_ranges(report['ranges'])
        report.update(passed=True, unchanged_ranges=sorted(FIXED))
        print('COMBO2_SHA256='+report['sha256'], flush=True)
    finally:
        json_write(output/'image-result.json', report)


def main(target):
    require(target in ('H700FeedbackDefaults', 'H700FeedbackCombo2', 'H700FeedbackCombo2Verify'),
            'Unexpected target')
    pin = os.environ.get('H700_FEEDBACK_SHA256', '')
    work, output = workspace()
    sources = source_pins()
    tests = preflight(work)
    if target == 'H700FeedbackCombo2Verify':
        return verify_new(work, output, pin, sources, tests)
    require(pin == BASE_SHA, 'Requires the original tested combo1 gzip')
    apps, apk_hashes = build_setup(work)
    print('SETUP_SHA256='+apk_hashes[SETUP_APK], flush=True)
    print('FIRST_HOME_SHA256='+apk_hashes[FIRST_APK], flush=True)
    if target == 'H700FeedbackDefaults':
        print('Checking historical test1 provisioning reproducibility', flush=True)
        legacy = work/'legacy'
        legacy.mkdir()
        previous = java_components(legacy, {}, (SETUP_APK,), test1=True)[SETUP_APK]
        tests['test1_setup_sha256'] = sha(previous)
        image = candidate(work, pin, (FILE.replace(VERSION, BASE),))
        with gzip.open(image, 'rb') as stream:
            _, boot = new_prefix(work, stream.read(RANGES['prefix'][1]))
        print('PREFIX_SHA256='+boot['prefix_sha256'], flush=True)
        require(source_pins() == sources, 'Sources changed during tests')
        json_write(output/'defaults-tests.json', dict(passed=True, setup_sha256=apk_hashes[SETUP_APK],
                   first_home_sha256=apk_hashes[FIRST_APK],
                   sources=sources, preflight=tests, boot=boot, physical_device_tested=False))
        return
    package_new(work, output, apps, apk_hashes, sources, tests)


if __name__ == '__main__':
    main(*sys.argv[1:])
