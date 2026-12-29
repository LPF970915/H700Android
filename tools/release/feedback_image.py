"""Assemble a private regression image from pinned 0.0.4 assets, without device I/O."""
from pathlib import Path
import gzip
import hashlib
import json
import os
import re
import shutil
import sys

from feedback_android import (PARENT, REPO, SETUP_APK, HOME_APK, WIFI_JAR, WPA_BIN, verify_cert,
                              PROVISION, OVERLAY)
from package_002 import debugfs, install, metadata, run, tree_inventory, tree_delta
from package_h700_five_panel_test20 import BOOT_OFFSET, constrained, parts, parse
from test_feedback_usb import BASE_CONFIGFS, BASE_LEGACY, BOARD, CONFIGFS, DISPLAY, run_usb_tests
from verify_002 import RANGES, json_write, regular, require, sha, stream_ranges, verify_gpt
sys.path.insert(0, str(REPO/'tools/public_build'))
from pack import clean_userdata
from validate_manifest import validate

VERSION = '0.0.4-feedback-test1'
FILE = 'ROC_OS_ARM64_ver'+VERSION+'.img.gz'
DISPLAY_ID = 'ROC_OS_ARM64_ver'+VERSION
BOARD_RC = '/system/etc/init/h700-usb-configfs.rc'
USB_RC = '/init.usb.configfs.rc'
BUILD_PROP = '/system/build.prop'
DEFAULT_PROP = '/default.prop'
AXES = 'bb5229fda37b9e8eeee562b4042d7564e294a86cc22ba5108a3ac5ad82da4f23'
PINS = {
    **{'/'+key:value for key, value in PARENT.items() if key.startswith('system/')},
    BUILD_PROP:'f448ca474b357fd9c7ec212e05efab010137fa5702fb646148f14c6332a59bc6',
    DEFAULT_PROP:'e3ecde39cde620bfa869f51cf716afbb99d4a1b8db68ed4d58609d6bb4d45626',
    '/system/app/ROCNavigation/ROCNavigation.apk':'8b3227dc5db5d3fa79a6d99d26647f4c2746f4ecd864609f0d23a29ff61c55d8',
    '/system/priv-app/ROCReleaseLauncher/AT4K.apk':'a8ebfceb70ae4c54946df415b8f6fdbbf8755700184aad318eb11846f23ef7cb',
    BOARD_RC:'8523d9b7ca0d1c9cbdc6f6fec0b1f2303edce325bc69ebe52bb3b4e7fc9cb7de',
    USB_RC:BASE_CONFIGFS,
    '/init.usb.rc':BASE_LEGACY,
    '/system/etc/init/roc-model-display.rc':'9665b2d8a0c9a17b7344662566f08336920d3386aa39a40c27795b726a8799d9',
    '/system/priv-app/MediaProvider/MediaProvider.apk':'09c53c70b5c855a6370d2f4a9decc1f3fe8253371714e06992f17c8c3d5ef242',
    '/system/etc/rgsp/leanback.sha256':'0cdf31cc41a021535620c5809f3cb8da43eda7e133567721afba7079276345ec',
}
VENDOR_PINS = {
    '/bin/hw/wpa_supplicant':PARENT[WPA_BIN], '/modules/h700_stick_axes.ko':AXES,
    '/bin/rgsp-stick-axes.sh':'2853594445a0c0d79d20c257fc932439b31aa320a2c536c1986be6e22050f37a',
    '/etc/init/rgsp-stick-axes.rc':'48eabb1a83abee335ac82eecbd8b3bb738f5c0ee5eb46380bc4d89dcf5ecb6e2',
}
STALE = {
    '/system/framework/oat/arm64/wifi-service.rocsource.odex':'a2620ba049d451db33ebbca0113a2f665ccff321b6231a6c16991310530be983',
    '/system/framework/oat/arm64/wifi-service.rocsource.vdex':'b37a23b51477ad4259842bd76daa44dbafc6d3d6bc976422e8bee07767ead505',
    '/system/framework/wifi-service.rocsource.jar.prof':'b28abc4f3e1f47dce70946f717f101c39c7509123cd07b6249c9d45d7c2dd134',
    '/system/priv-app/PermissionController/oat/arm64/PermissionController.odex':'c72a1062042c8c80cdcb5005c8397932f88b96eb7770362e24e680c691fb7bca',
    '/system/priv-app/PermissionController/oat/arm64/PermissionController.vdex':'f1a27b0bd15fed79328f41e248d1ef55e2a6f03165e257e42fc2f9c473b0f38f',
    '/system/priv-app/ROCReleaseProvisioning/oat/arm64/ROCReleaseProvisioning.odex':'6968b350e377fffde196c0398b0cc673b136d37b8d0b3d7a2207705e1209a957',
    '/system/priv-app/ROCReleaseProvisioning/oat/arm64/ROCReleaseProvisioning.vdex':'966b61c53a03770684aac797de9249d8ba407022b2d4b4ec6a8e432973e7774d',
}
WEB_PREOPT = {
    '/system/product/app/webview/oat/arm64/webview.odex':'6352328210e3403b66ea27613bbfb9a0538edac0fc064011accdd1016943ab81',
    '/system/product/app/webview/oat/arm/webview.odex':'6381ddf16c31758718e3926bb9b8c4b1b245001675488c527a6ab777bc444da3',
    **{'/system/product/app/webview/oat/'+abi+'/webview.vdex':'13516b0306e14c8c425169201c85b57ad25dcc0fb62d099932d0913074edf3db'
       for abi in ('arm','arm64')},
}
HDMI_PREOPT = {
    '/system/framework/services.rocsource.jar.prof':'20e38f96453e14254b0efa3ff9e49a167a5ae7f969f731058e9a3fb42d814ef7',
    '/system/framework/oat/arm64/services.rocsource.vdex':'cd677efeb3509c14de2dc6f9cc5012dd645af8046ebcc2b3d57176c310c17451',
    '/system/framework/oat/arm64/services.rocsource.art':'a3c9dfb406f76e910cfaa5137d1b0757491d17cddc74cbca24d8c4d616cf452e',
    '/system/framework/oat/arm64/services.rocsource.odex':'fc80ec6f675d958dad69c7eac7d41a46c54f00df2e407e249bee75e1f5c6b01d',
}
IME_PREOPT = {
    '/system/app/LeanbackIME/oat/arm64/LeanbackIME.odex':'5cabed65b94fb12adc6a87ad74e043982c7bc3d5480e2eef1fe9fd27fda7ac59',
    '/system/app/LeanbackIME/oat/arm64/LeanbackIME.vdex':'8daedf03c3e64503a308a6f6d423df45022d82b6c43732172f86743709e51df4',
}
PROVISION_PREOPT = {
    '/system/product/priv-app/Provision/oat/arm64/Provision.odex':'ad17f4bcdb77f099fc4e4462afe35e9fc05f9643d4672746374430c270010b11',
    '/system/product/priv-app/Provision/oat/arm64/Provision.vdex':'344125742500c3f04d10c8a1b0390b6e9c621a4af741fea7649b75a5cd5e76d0',
}
TOOLS = {'e2fsck_static':'9e1b2d56f4a9d603438272baf0060fc5bcb334d10365a8e01dd9e3b1c9e21949',
         'roc-grow-userdata-gpt':'edcd9e8d5aad745b501a576434586ed2c1fc2d8ff3796b610058aa029e38421d'}


def snapshot(image, folder, pins):
    run(['e2fsck', '-f', '-n', regular(image)])
    folder.mkdir()
    debugfs(image, f'rdump / {folder}')
    records = tree_inventory(folder)
    for name, expected in pins.items():
        require(records.get(name, {}).get('sha256') == expected, 'Unexpected payload '+name)
    return records


def attributes(image, name, directory):
    stat = debugfs(image, f'stat {name}')
    require(re.search(r'Links:\s+1\b', stat), 'Refuse a hard-linked file')
    length = re.findall(r'^\s+([a-zA-Z0-9._-]+) \((\d+)\)', debugfs(image, 'ea_list '+name), re.M)
    require('security.selinux' in dict(length), 'Missing SELinux xattr on '+name)
    entries = {}
    for attr, n in length:
        dest = directory/attr
        debugfs(image, f'ea_get -f {dest} {name} {attr}')
        require(regular(dest).stat().st_size == int(n), 'Invalid xattr '+attr)
        entries[attr] = dest
    return entries


def replace_files(image, changes, remove, work):
    # All paths live inside a new, detached, ordinary image. No mounts.
    require(image.parent == work and image.name in ('system.raw', 'vendor.raw')
            and regular(image).stat().st_nlink == 1, 'Refuse an external filesystem')
    receipt = {}
    for index, (name, source) in enumerate(changes.items()):
        dest = work/(image.stem+'-metadata-'+str(index))
        dest.mkdir()
        meta = metadata(image, name)
        require(meta['kind'] == 'regular', 'Refuse non-regular target '+name)
        attrs = attributes(image, name, dest)
        copy = dest/'payload'
        shutil.copyfile(regular(source), copy)
        install(image, copy, name, meta, dest, replace=True)
        for key, data in attrs.items():
            debugfs(image, f'ea_set -f {data} {name} {key}', True)
        after = dest/'after'
        after.mkdir()
        restored = attributes(image, name, after)
        fingerprints = {k: sha(v) for k, v in attrs.items()}
        require(fingerprints == {k:sha(v) for k,v in restored.items()} and
                metadata(image, name) == meta, 'File metadata mismatch '+name)
        receipt[name] = dict(meta, attributes=sorted(attrs), sha256=sha(copy))
    for name in remove:
        require(name in {**STALE, **WEB_PREOPT, **HDMI_PREOPT, **IME_PREOPT, **PROVISION_PREOPT}
                and image.name == 'system.raw',
                'Unapproved stale path')
        debugfs(image, 'rm '+name, True)
    return receipt


def rewrite(source, dest, substitutions):
    data = regular(source).read_bytes()
    for old, new in substitutions:
        old = old.encode()+b'\n'
        require(data.count(old) == 1, 'Unexpected property: '+old.decode().strip())
        data = data.replace(old, new.encode()+b'\n')
    with dest.open('xb') as f:
        f.write(data)
    return dest


def readback(image, original, changes, remove, installed, folder):
    expected = {name:sha(file) for name,file in changes.items()}
    require(expected == {name:info['sha256'] for name,info in installed.items()}, 'Staging changed')
    current = snapshot(image, folder, expected)
    delta = tree_delta(original, current)
    require(delta == dict(added=[], removed=sorted(remove), changed=sorted(changes)),
            'Unexpected ext4 delta '+str(delta)[:650])
    return dict(delta=delta, files=installed, ext4_checked=True, entries=len(current))


def blank_data(prefix_path, work):
    spec = json.loads((REPO/'build-support/public/external-inputs.json').read_bytes())
    layout = spec['reference_image']['layout']
    require(layout['userdata_bytes'] == RANGES['userdata'][1] and
            layout['userdata_uuid'] == 'cd5e86c5-155f-5d96-8e90-12ec44abf24a', 'Unknown data layout')
    boot = parts(regular(prefix_path).read_bytes()[BOOT_OFFSET:])
    nodes = {e['name']:e['data'] for e in parse(gzip.decompress(boot['ramdisk']['data']))}
    loader = nodes['grow/h700-optional-axes.sh']
    require(hashlib.sha256(loader).hexdigest() ==
            '6188e45dbca5d7c9d2648d891f6d3e91d09f1e0f7efba0d11d221bd4ac6fe002'
            and AXES.encode() in loader, 'Ramdisk stick loader mismatch')
    tools = work/'volume-tools'
    tools.mkdir()
    for name, expected in TOOLS.items():
        executable = tools/name
        executable.write_bytes(nodes['grow/'+name])
        require(sha(executable) == expected, 'Unrecognized volume tool')
        executable.chmod(0o700)
    # The public packager exclusively creates a new regular file. Validation
    # uses only the image-test mode of the same utilities present at boot.
    target = clean_userdata(work/'userdata.raw', layout, tools)
    require(metadata(target, '/') == dict(kind='directory', mode='0771', uid=1000, gid=1000,
                                         selinux='u:object_r:system_data_file:s0'), 'Data root identity')
    return target

def read_image(file, outputs=None):
    with gzip.open(regular(file),'rb') as reader:
        raw = stream_ranges(reader, outputs)
    head, tail = raw.pop('head'), raw.pop('tail')
    raw['gpt'] = verify_gpt(head, tail)
    return raw, tail


def write_image(ranges, parent, work, output, label=FILE):
    require(tuple(ranges) == tuple(RANGES), 'Invalid partition sequence')
    packed = work/(label+'.partial')
    expected = {}
    full = hashlib.sha256()
    with packed.open('xb') as raw:
        with gzip.GzipFile(filename='', mode='wb', compresslevel=1, fileobj=raw, mtime=0) as target:
            for key, path in ranges.items():
                require(regular(path).stat().st_size == RANGES[key][1], 'Size mismatch '+key)
                digest = hashlib.sha256()
                with path.open('rb') as reader:
                    while chunk := reader.read(4*1024**2):
                        digest.update(chunk)
                        full.update(chunk)
                        target.write(chunk)
                expected[key] = digest.hexdigest()
        raw.flush()
        os.fsync(raw.fileno())
    print('Checking the entire gzip, both GPT copies and every range', flush=True)
    verify, _ = read_image(packed)
    require(verify['ranges'] == expected and verify['sha256'] == full.hexdigest()
            and verify['gpt'] == parent['gpt'] and verify['bytes'] == parent['raw_bytes']
            and expected['backup_gpt'] == parent['ranges']['backup_gpt'], 'Image verification failed')
    check = sha(packed)
    partial = output/(label+'.partial')
    final = output/label
    require(not final.exists() and not final.is_symlink(), 'Refuse an existing output')
    with packed.open('rb') as src, partial.open('xb') as dst:
        shutil.copyfileobj(src, dst, 4*1024**2)
    require(sha(partial) == check, 'Local gzip copy failed')
    partial.rename(final)
    (output/(label+'.sha256')).write_text(f'{check}  {label}\n')
    return dict(artifact=label, sha256=check, bytes=final.stat().st_size, raw_bytes=verify['bytes'],
                raw_sha256=verify['sha256'], ranges=expected, gpt=verify['gpt'])


def package(source, parent, prefix, menu, artifacts, work, output):
    constrained()
    require(work.resolve() == work and work.parent == Path('/home/lpf') and
            work.name.startswith('roc-feedback-') and output.resolve() == REPO/'out'/work.name,
            'Candidate requires its own temporary directory')
    require(set(artifacts) == set(PARENT) and sha(prefix) == menu['prefix_sha256'], 'Incomplete inputs')
    manifest = REPO/'build-support/public/source-manifest.json'
    public = validate(manifest)
    report = dict(schema=1, passed=False, version=VERSION, parent_sha256=parent['sha256'],
                  physical_device_tested=False, release_approved=False, preauthorized_adb_keys=False,
                  full_android_rebuild=False, public_manifest=public['source_manifest_sha256'])
    try:
        print('Checking the pinned parent and preparing detached ext4 copies', flush=True)
        sysfs, vendor = work/'system.raw', work/'vendor.raw'
        raw, backup = read_image(source, dict(system=sysfs, vendor=vendor))
        require(raw == dict(sha256=parent['raw_sha256'], bytes=parent['raw_bytes'],
                            gpt=parent['gpt'], ranges=parent['ranges']), 'Parent readback mismatch')
        backup_path = work/'backup.raw'
        backup_path.write_bytes(backup)
        print('Checking boot-time volume tools against a new blank userdata file', flush=True)
        blank = blank_data(prefix, work)
        sys_before, ven_before = work/'system-before', work/'vendor-before'
        before = snapshot(sysfs, sys_before, {**PINS, **STALE})
        original_vendor = snapshot(vendor, ven_before, VENDOR_PINS)
        require(AXES in (ven_before/'bin/rgsp-stick-axes.sh').read_text(), 'Stick module SHA mismatch')
        require(sha(DISPLAY) == PINS['/system/etc/init/roc-model-display.rc'], 'Orientation rule drift')
        ime = (sys_before/'system/etc/rgsp/leanback.sha256').read_text().strip()
        require(sum(1 for key, value in before.items() if key.endswith('.apk') and
                    value.get('sha256') == ime) == 1, 'Keyboard verification failed')
        run_usb_tests()
        for key in [SETUP_APK, HOME_APK]:
            verify_cert(sys_before/key)
        print('Installing verified Android payloads and discarding only their obsolete AOT files', flush=True)
        defaults = rewrite(sys_before/DEFAULT_PROP[1:], work/'default.prop', [
            ('persist.sys.usb.config=none','persist.sys.usb.config=mtp,adb')])
        build = rewrite(sys_before/BUILD_PROP[1:], work/'build.prop', [
            ('ro.build.display.id=ROC_OS_ARM64_ver0.0.4', 'ro.build.display.id='+DISPLAY_ID),
            ('ro.roc.os.version=0.0.4','ro.roc.os.version='+VERSION)])
        require({'ro.secure=1','ro.adb.secure=1','ro.debuggable=0','persist.adb.tcp.port=-1',
                 'service.adb.tcp.port=-1'} <= set(defaults.read_text().splitlines())
                and 'ro.build.type=user' in build.read_text().splitlines(), 'Unexpected policy')
        sys_changes = {**{'/'+key:artifacts[key] for key in [SETUP_APK, HOME_APK, WIFI_JAR]},
                       USB_RC:CONFIGFS, BOARD_RC:BOARD, BUILD_PROP:build, DEFAULT_PROP:defaults}
        ven_changes = {'/bin/hw/wpa_supplicant':artifacts[WPA_BIN]}
        installed = replace_files(sysfs, sys_changes, STALE, work)
        installed_vendor = replace_files(vendor, ven_changes, (), work)
        print('Comparing every file, security label of changed files and APK identity', flush=True)
        report['system'] = readback(sysfs, before, sys_changes, STALE, installed, work/'system-after')
        report['vendor'] = readback(vendor, original_vendor, ven_changes, (), installed_vendor, work/'vendor-after')
        from check_feedback_display import check_display
        report['display'] = check_display(work/'system-after', work/'vendor-after', prefix)
        for key in [SETUP_APK, HOME_APK]:
            verify_cert(work/'system-after'/key)
        require(sha(manifest) == public['source_manifest_sha256'] and validate(manifest) == public,
                'Source overlay changed while packaging')
        print('Writing private compressed test image to a new regular file', flush=True)
        ranges = dict(prefix=prefix, system=sysfs, vendor=vendor, userdata=blank, backup_gpt=backup_path)
        report.update(write_image(ranges, parent, work, output))
        require(report['ranges']['prefix'] == menu['prefix_sha256'] and
                report['ranges']['userdata'] != parent['ranges']['userdata'], 'Packaging drift')
        report['passed'] = True
        print('Local candidate SHA-256: '+report['sha256'], flush=True)
    finally:
        json_write(output/'image-result.json', report)
