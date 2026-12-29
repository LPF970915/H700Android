"""Verify an exact feedback image from gzip and derive a portrait-first TF1 fixture.

Run under build_h700_low_pressure.ps1. Only ordinary local files are supported.
No operations on a device, no Android signing keys, no change to the input.
"""
from datetime import datetime, timezone
from pathlib import Path
import gzip
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

from build_feedback import (BOOT_OFFSET, ENV_OFFSET, ENV_SIZE, MATRIX, PARENT, RECEIPT_HASH,
                            TOC_BYTES, TOC_OFFSET, bridge, constrained, decode_env,
                            digest, guarded_emulation, json_write, read_toc, regular, require, sha)
from feedback_android import (HOME_APK, SDK, SETUP_APK, WIFI_JAR, WPA_BIN, verify_cert)
from feedback_image import (BOARD, BOARD_RC, BUILD_PROP, CONFIGFS, DEFAULT_PROP, DISPLAY_ID,
                            FILE, PINS, RANGES, REPO, STALE, USB_RC, VENDOR_PINS, VERSION,
                            debugfs, metadata, parse, parts, run, snapshot, verify_gpt, write_image)
from test_portrait_menu import rotation_tests
from test_feedback_usb import run_usb_tests

PORTRAIT = FILE.replace('.img.gz', '-rg28xx-menu.img.gz')
GENERAL_PREFIX = 'dd360268e237f3eaea0e4ae85d52848293e66b2a7a83f856dd28dda0e0dc4135'
COMBO2 = VERSION+'-combo2'
RC1 = '0.0.5-rc1'
RC1_COMMENTS = {'ro.build.display.id': '# ROC OS build ID\n',
                'ro.roc.os.version': '# Candidate build\n'}
COMBO2_PREFIX = '201a7e4a2ce0193cad88c9a572b67d0b08a21f74f5e3a9dc16366fb21cf5d88c'
COMBO2_APK = 'b025afa4ce6d22582f50ca03fa0ea7a340fec7ee53caba171c5be7698043d668'
COMBO2_FIRST = 'bc51982e4be10a40e070215102a7bd01512c1d6438b484dc24105c5a8ff54a8f'
BUILT = {
    SETUP_APK: '8293854491665f381d48823d1d2c97b1496d62ec19d6426db9e182d4e629c5f8',
    HOME_APK: '4bb991c16dbd5e2276961a7e215b386831a2addad233e39d731b557fc6c8c11d',
    WIFI_JAR: 'a804d9e00581a91506b8af875cb0c42d8dc430caa6f742e2b4cf50b9215e345c',
    WPA_BIN: '2d6bd77e02544fffad5bba9d1946d360d9990de8664f97f54a7dde1310e32b66',
}
PREVIEW = [('roc_next_model', 'rg28xx'), ('roc_next_start', '2')]


def workspace():
    constrained()
    require(__debug__, 'Enable test assertions')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    work = Path(tempfile.mkdtemp(prefix='roc-feedback-'+stamp+'-', dir='/home/lpf'))
    output = REPO/'out'/work.name
    output.mkdir()
    print(f'WORK={work}\nOUTPUT={output}', flush=True)
    return work, output


def candidate(work, pin, names=(FILE,)):
    require(re.fullmatch('[a-f0-9]{64}', pin), 'Supply the expected gzip SHA-256')
    for name in names:
        for path in sorted((REPO/'out').glob('roc-feedback-*/'+name)):
            if path.resolve() != path or path.is_symlink() or not path.is_file():
                continue
            if sha(path) != pin:
                continue
            local = work/name
            with regular(path).open('rb') as src, local.open('xb') as dst:
                shutil.copyfileobj(src, dst, 4*1024**2)
            require(sha(local) == pin, 'Source changed during copy')
            return local
    raise ValueError('No local image matches the requested SHA-256')


def extract(image, work, parent):
    """Independent sequential extraction. No offsets or hashes read from build output."""
    output, hashes = {}, {}
    raw = hashlib.sha256()
    zeros = bytes(4*1024**2)
    with gzip.open(regular(image), 'rb') as reader:
        for key, (start, size) in RANGES.items():
            require(reader.tell() == start, 'Range discontinuity')
            path = work/(key+'.raw')
            output[key] = path
            h = hashlib.sha256()
            with path.open('xb') as target:
                left = size
                while left:
                    block = reader.read(min(len(zeros), left))
                    require(block, 'Truncated gzip range '+key)
                    h.update(block)
                    raw.update(block)
                    if block == zeros:
                        target.seek(len(block), os.SEEK_CUR)
                    else:
                        target.write(block)
                    left -= len(block)
                target.truncate(size)
            hashes[key] = h.hexdigest()
        require(reader.tell() == parent['raw_bytes'] and not reader.read(1), 'Extra data')
    with output['prefix'].open('rb') as source:
        layout = verify_gpt(source.read(1024**2), output['backup_gpt'].read_bytes())
    require(layout == parent['gpt'] and hashes['backup_gpt'] == parent['ranges']['backup_gpt'],
            'Unexpected disk layout')
    return output, hashes, raw.hexdigest()


def check_blank(data):
    run(['e2fsck', '-f', '-n', data])
    require(metadata(data, '/') == dict(kind='directory', mode='0771', uid=1000, gid=1000,
                                      selinux='u:object_r:system_data_file:s0'), 'Wrong userdata root')
    lines = debugfs(data, 'ls -p /').splitlines()
    names = [line.split('/')[5] for line in lines if line.strip()]
    require(sorted(names) == ['.', '..', 'lost+found'], 'Unexpected data on fresh image')
    lost = debugfs(data, 'ls -p /lost+found').splitlines()
    require(all(line.split('/')[5] in ('', '.', '..') for line in lost if line.strip()),
            'Unexpected recovered files')
    return sorted(names)


def check_input_packages(system):
    """Check the unchanged 0.0.4 apps, including the navigation preopt pair."""
    nav = system / 'system/app/ROCNavigation/ROCNavigation.apk'
    lid = system / 'system/priv-app/ROCReleaseLid/ROCReleaseLid.apk'
    oat = nav.parent / 'oat/arm64'
    vdex, odex = oat / 'ROCNavigation.vdex', oat / 'ROCNavigation.odex'
    pins = {
        lid: 'eb298e6fc820404f44877462a253a33a9aac06e3d490f07375955915f39824c6',
        nav: '8b3227dc5db5d3fa79a6d99d26647f4c2746f4ecd864609f0d23a29ff61c55d8',
        vdex: 'd8374a99673fd10f24744304f40101412db375119b79f147afaccb838d91ddbd',
        odex: '1826e3f33483b09b33fd4885d9e1fc81c135cc432ea7a9d9009dbb858d02ff87',
    }
    require({p for d in [nav.parent, lid.parent] for p in d.rglob('*') if p.is_file()} == set(pins)
            and all(sha(regular(p)) == pin for p, pin in pins.items()), 'Unexpected input APK or AOT file')
    for path, version in [(nav, "name='com.roc.rgsp.navtrial' versionCode='18' versionName='2.4-resume-guard'"),
                          (lid, "name='com.roc.rgsp.lid' versionCode='4' versionName='1.3-twelve-model'")]:
        verify_cert(path)
        require(version in run([SDK/'bin/aapt', 'dump', 'badging', path]), 'Input package version mismatch')
    with zipfile.ZipFile(nav) as apk:
        crc = struct.pack('<I', apk.getinfo('classes.dex').CRC)
    header = vdex.read_bytes()
    require(header.startswith(b'vdex021\0' b'000\0' + struct.pack('<I', 1)) and header[28:32] == crc
            and odex.read_bytes().count(crc) == 1, 'Stale navigation preopt checksum')
    dump = run([SDK/'bin/dexdump', '-d', lid])
    classes = {s.split("'", 2)[1]: s for s in dump.split('Class descriptor')[1:]}
    prefix = 'Lcom/roc/rgsp/lid/'
    service = classes[prefix+'LidService;']
    supported = service.split("name          : 'supported'", 1)[1].split('    #', 1)[0]
    call = prefix+'LidService;.supported:()Z'
    gate = prefix+'LidProfile;.supported:'
    require(all(p in supported for p in ['ro.boot.roc_model', 'ro.boot.roc_clamshell',
                                        'ro.product.device', 'persist.vendor.rgsp.input_profile',
                                        'Ljava/io/File;.canRead:()Z'])
            and supported.count(gate) == 1 and service.count(call) == 2
            and classes[prefix+'BootReceiver;'].count(call) == 1, 'Hall selection guard not active')
    return dict(lid=4, navigation=18, platform_signatures=2, navigation_preopt_crc=True,
                boot_selection_guard=True, hardware_verified=False)


def check_runtime_inputs(paths, system, vendor):
    from check_feedback_display import check_display
    orient = b'ro.surface_flinger.primary_display_orientation'
    display = (system/'system/etc/init/roc-model-display.rc').read_bytes()
    require(b'on early-init && property:ro.boot.roc_model=rg28xx' in display and
            b'setprop '+orient+b' ORIENTATION_90' in display, 'Unexpected orientation rule')
    sf = (system/'system/lib64/libsurfaceflinger.so').read_bytes()
    prop = (system/'system/lib64/libSurfaceFlingerProp.so').read_bytes()
    contexts = (system/'system/etc/selinux/plat_property_contexts').read_bytes()
    require(orient in prop and b'ORIENTATION_90' in prop and b'primary_display_orientation' in sf
            and orient+b' u:object_r:exported_default_prop:s0 exact string' in contexts,
            'Missing SurfaceFlinger orientation consumer')
    for file in [system/'default.prop', system/'system/build.prop', vendor/'build.prop']:
        require(orient+b'=' not in file.read_bytes(), 'Unexpected global override')
    wpa = metadata(paths['vendor'], '/bin/hw/wpa_supplicant')
    expected = 'u:object_r:hal_wifi_supplicant_default_exec:s0'
    require(wpa == dict(kind='regular', mode='0755', uid=0, gid=2000, selinux=expected),
            'Unexpected supplicant executable identity')
    policy = (system/'system/etc/selinux/plat_sepolicy.cil').read_text()
    cil = (vendor/'etc/selinux/vendor_sepolicy.cil').read_text()
    require('(allow hal_wifi_supplicant self (capability (setgid setuid net_admin net_raw)))' in policy and
            '(typeattributeset hal_wifi_supplicant (hal_wifi_supplicant_default))' in cil and
            '(typetransition init_29_0 hal_wifi_supplicant_default_exec process hal_wifi_supplicant_default)' in cil,
            'Supplicant process type or capability policy differs')
    return dict(orientation_consumer_present=True, display=check_display(system, vendor, paths['prefix']),
                supplicant_label=wpa['selinux'],
                policy_source_checked=True, input_apps=check_input_packages(system), runtime_verified=False)


def check_android(paths, work, version=VERSION):
    sys_pins = {key:pin for key, pin in PINS.items() if key not in (BUILD_PROP, DEFAULT_PROP)}
    compiled = dict(BUILT)
    setup_version = "versionCode='4' versionName='1.3-first-boot'"
    if version in (COMBO2, RC1):
        compiled[SETUP_APK] = COMBO2_APK
        setup_version = "versionCode='5' versionName='1.4-usb-default'"
    sys_pins.update({'/'+key:compiled[key] for key in (WIFI_JAR, HOME_APK, SETUP_APK)})
    sys_pins.update({USB_RC:sha(CONFIGFS), BOARD_RC:sha(BOARD)})
    sys_pins.update({
        '/system/lib64/libsurfaceflinger.so':'e46d83a884ec6c2a42072105679415fd1806fca79484f32c63c217e5eb5b7505',
        '/system/lib64/libSurfaceFlingerProp.so':'19f00474b67c6a09d2d22e189002af4449632b00b8e3b047ebe821873516645f',
        '/system/etc/selinux/plat_sepolicy.cil':'cd35b85f12790b1430f732c2c0bd1e2f94a41ac527804ca1431329511c86867f',
    })
    from check_feedback_ime import APK_PIN, APP, BUILT_IME, CHECKSUM, DICTIONARY, DICT, PINS as INPUT_PINS
    sys_pins['/'+APP] = APK_PIN
    sys_pins['/'+DICTIONARY] = INPUT_PINS[DICT]
    if version in (VERSION+'-ruime1', VERSION+'-combo1', COMBO2, RC1):
        sys_pins['/'+APP] = BUILT_IME
        sys_pins['/'+CHECKSUM] = digest((BUILT_IME+'\n').encode('ascii'))
    sys_root = work/'system'
    files = snapshot(paths['system'], sys_root, sys_pins)
    require(len(files) > 3000 and not set(STALE).intersection(files), 'Missing tree or stale AOT files')
    vendor = snapshot(paths['vendor'], work/'vendor',
                      {**VENDOR_PINS, '/bin/hw/wpa_supplicant':BUILT[WPA_BIN],
                       '/lib64/hw/hwcomposer.cupid.so':'f2f616af7c7330d3e11d5fcbd0fab32f8f059e21e706393da0c49ad41b1540e2',
                       '/etc/init/init.wireless.wlan.rc':'e6242b5540d85250d525d2f6a25f544dc8ca2adda0da5ab13b7f7b2fb9170ce5',
                       '/etc/selinux/vendor_sepolicy.cil':'347cb23719a66e2adb01ba56f4b64c7e402119d0814d25a7f7cf13ca23757d3e'})
    for path, substitutions in (
        (DEFAULT_PROP, [('persist.sys.usb.config=mtp,adb', 'persist.sys.usb.config=none')]),
        (BUILD_PROP, [('ro.build.display.id=ROC_OS_ARM64_ver'+version, 'ro.build.display.id=ROC_OS_ARM64_ver0.0.4'),
                      ('ro.roc.os.version='+version, 'ro.roc.os.version=0.0.4')])):
        data = (sys_root/path[1:]).read_bytes()
        for actual, original in substitutions:
            if version == RC1 and path == BUILD_PROP:
                actual = RC1_COMMENTS[actual.split('=', 1)[0]] + actual
            require(data.count(actual.encode()+b'\n') == 1, 'Missing property '+actual)
            data = data.replace(actual.encode()+b'\n', original.encode()+b'\n')
        require(digest(data) == PINS[path], 'Unapproved properties in '+path)
    for name in (WIFI_JAR, HOME_APK, SETUP_APK):
        path = regular(sys_root/name)
        if name.endswith('.apk'):
            verify_cert(path)
        with zipfile.ZipFile(path) as archive:
            require(not archive.testzip(), 'ZIP CRC failure')
            dex = archive.read('classes.dex')
            require(dex[12:32] == hashlib.sha1(dex[32:]).digest()
                    and struct.unpack_from('<I', dex, 8)[0] == zlib.adler32(dex[12:]),
                    'DEX signature/checksum failure')
    badging = run([SDK/'bin/aapt', 'dump', 'badging', sys_root/SETUP_APK])
    require("name='com.roc.os.provisioning' "+setup_version in badging,
            'Wrong first-boot receiver version')
    return dict(system_entries=len(files), vendor_entries=len(vendor), compiled=compiled,
                static_checks=check_runtime_inputs(paths, sys_root, work/'vendor'),
                signatures_verified=2, dex_checked=3, usb=run_usb_tests(), obsolete_removed=len(STALE))


def seed_preview(env):
    # Exactly two owned state fields. Never create a saved model or a one-shot
    # Android launch. Verify that reverting the two fields restores all bytes.
    entries = decode_env(env)
    require(not {k for k,v in entries}.intersection({'roc_next_start', 'roc_next_model',
                                                    'roc_saved_model'}), 'Expected a new TF1 state')
    body = env[4:].rstrip(b'\0') + b'\0roc_next_model=rg28xx\0roc_next_start=2\0\0'
    require(len(body) <= ENV_SIZE-4, 'Environment too large')
    body = body.ljust(ENV_SIZE-4, b'\0')
    result = struct.pack('<I', zlib.crc32(body)) + body
    require(decode_env(result) == entries + PREVIEW, 'Unexpected panel preview state')
    return result


def check_stick_inputs(work, entries, vendor):
    from check_axes import EARLY, HELPER, MODULE, MULTI, verify_ramdisk, verify_tree
    from input_profiles import test_loaders
    verify_ramdisk(entries, MULTI)
    module_hash = verify_tree(vendor, MULTI)
    nodes = {e['name']: e['data'] for e in entries}
    require(digest(nodes['bin/busybox']) == test_loaders.BUSYBOX_SHA, 'Stick BusyBox mismatch')
    early = work/'axes-early.sh'
    with early.open('xb') as stream:
        stream.write(nodes[EARLY])
    result = test_loaders.exercise(work/'axes-scenarios', vendor/MODULE, module_hash,
                                   early, vendor/HELPER)
    require(result['passed'] and result['cases'] == 45 and result['hardware_module_not_loaded'],
            'Stick scenario coverage changed')
    return dict(cases=result['cases'], module_sha256=module_hash,
                legacy_service_retired=True, hardware_module_not_loaded=True)


def check_boot(prefix, work, parent, portrait, version=VERSION):
    from check_feedback_panel import check_panels
    from package_h700_five_panel_test20 import MODEL_PROFILE
    original = regular(REPO/'out/roc-os-0.0.4-20261122'/parent['artifact'])
    with gzip.open(original, 'rb') as reader:
        base = reader.read(ENV_OFFSET+ENV_SIZE)
    data = bytearray(regular(prefix).read_bytes())
    env = slice(ENV_OFFSET, ENV_OFFSET+ENV_SIZE)
    from build_feedback import portrait_environment
    normal = portrait_environment(base[env])
    preview = seed_preview(normal)
    require(data[env] == (preview if portrait else normal), 'Incorrect fresh-boot route')
    data[env] = normal
    expected = COMBO2_PREFIX if version in (COMBO2, RC1) else GENERAL_PREFIX
    require(digest(data) == expected, 'Unknown boot image')
    require(data[:ENV_OFFSET] == base[:ENV_OFFSET], 'Original early boot assets differ')
    boot = parts(bytes(data[BOOT_OFFSET:]))
    entries = parse(gzip.decompress(boot['ramdisk']['data']))
    sticks = check_stick_inputs(work, entries, work/'vendor')
    nodes = {e['name']: e['data'] for e in entries}
    for label in ('selector', 'state'):
        exe = work/label
        exe.write_bytes(nodes['grow/roc-boot-'+label])
        exe.chmod(0o700)
    rotations = rotation_tests(work, work/'selector')
    fixture = work/'menu-fixture.part'
    fixture.write_bytes(data[ENV_OFFSET:BOOT_OFFSET])
    cmd = ['/usr/bin/qemu-aarch64', work/'state', '--fixture', fixture]
    run(cmd+['preview', 'rg28xx'])
    require(fixture.read_bytes() == preview+data[env.stop:BOOT_OFFSET], 'ARM64 preview delta')
    require(run(cmd+['status']).splitlines() == ['saved=', 'next=rg28xx', 'next_start=2'],
            'Expected preview only')
    run(cmd+['clear-next'])
    require(fixture.read_bytes() == data[ENV_OFFSET:BOOT_OFFSET], 'Preview rollback failed')
    toc = data[TOC_OFFSET:TOC_OFFSET+TOC_BYTES]
    components = {e['name']: bytes(toc[e['offset']:e['offset']+e['bytes']])
                  for e in read_toc(toc)['items']}
    panels = check_panels(components['u-boot'], boot['kernel']['data'])
    require(sha(bridge.ORIGINAL) == 'a11271e1276173cee48bd5705d068fd8446cfc0ffb43fca70b3b6808c2e9d0db',
            'Unknown U-Boot baseline')
    for slide in (0, 0x1000000):
        env_map = dict(decode_env(preview))
        env_map.pop('', None)
        result = bridge.execute(bridge.ORIGINAL.read_bytes(), components['u-boot'],
                                {'roc_early_after_environment': 0x4a026501},
                                env=env_map, samples=(1,)*5, slide=slide, fdt_blob=components['dtb'])
        require(result['sets'] == dict(roc_active_model='rg28xx', roc_boot_route='selector') and
                result['profile_values'] == list(MATRIX[MODEL_PROFILE['rg28xx']]) and
                result['r0'] == 0 and result['calls'].count('display_after_profile') == 1,
                'Unexpected first panel')
    data[env] = preview
    return data, dict(rotations=rotations, preview_rollback=True, preview_routes=2, panels=panels, sticks=sticks,
                      general_prefix=expected, portrait_prefix=digest(data))


def verify(work, output, pin, derive=False, *, version=VERSION, extra=None):
    require(sha(PARENT) == RECEIPT_HASH, 'Unknown layout')
    parent = json.loads(PARENT.read_bytes())
    require(version == VERSION or (not derive and extra and re.fullmatch(r'[a-z0-9.-]+', version)),
            'Unexpected verification variant')
    allowed = (FILE,) if derive else (FILE, PORTRAIT)
    if version != VERSION:
        allowed = (FILE.replace(VERSION, version),)
    source = candidate(work, pin, allowed)
    print('Checking the actual gzip file and extracting every range', flush=True)
    paths, hashes, raw = extract(source, work, parent)
    require(hashes['userdata'] != parent['ranges']['userdata'], 'Unexpected inherited data')
    report = dict(artifact=source.name, sha256=pin, raw_sha256=raw, ranges=hashes,
                  physical_device_tested=False, release_approved=False, passed=False)
    try:
        print('Inspecting userdata, system, vendor, ELF, DEX and signed APKs', flush=True)
        report['userdata_root'] = check_blank(paths['userdata'])
        report['android'] = check_android(paths, work, version)
        if extra:
            report['variant'] = extra(work/'system', work/'vendor')
        print('Replaying the portrait menu with ARM64 tools from the gzip', flush=True)
        with guarded_emulation():
            preview, report['boot'] = check_boot(paths['prefix'], work, parent, source.name == PORTRAIT, version)
        report['passed'] = True
    finally:
        json_write(output/'verification.json', report)
    if derive:
        print('Writing an RG28XX menu-first variant with no saved default', flush=True)
        paths['prefix'] = work/'preview.raw'
        paths['prefix'].write_bytes(preview)
        derived = write_image(paths, parent, work, output, PORTRAIT)
        require(derived['ranges'] == {**hashes, 'prefix': report['boot']['portrait_prefix']},
                'Unexpected changes outside preview')
        derived.update(parent_sha256=pin, physical_device_tested=False, release_approved=False,
                       passed=True, default_saved=False, first_menu='rg28xx', version=VERSION)
        json_write(output/'image-result.json', derived)
        print('RG28XX preview SHA-256: '+derived['sha256'], flush=True)
    return paths, report


def main(target):
    pin = os.environ.get('H700_FEEDBACK_SHA256', '')
    work, output = workspace()
    require(target in ('H700FeedbackVerify', 'H700FeedbackPortrait'), 'Invalid target')
    subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', REPO/'tools/public_build'],
                   check=True)
    verify(work, output, pin, target == 'H700FeedbackPortrait')


if __name__ == '__main__':
    main(sys.argv[1])
