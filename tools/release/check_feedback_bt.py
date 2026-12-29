"""Assemble and check an optional Plus-only Bluetooth variant.

This is a host-side, static review of an Android Q user image. Hardware, actual
linker namespaces, service startup, firmware transfer and audio are unverified.
"""
import hashlib
import json
from pathlib import Path
from typing import NamedTuple
import re
import xml.etree.ElementTree as ET
import zipfile

from check_feedback_media import dependencies, symbols
from feedback_android import HOST, PLATFORM_CERT, REPO, SDK, install_dex, normalize_dex, run, verify_cert
from feedback_bt_build import APK, GOALS, PACKAGE
from feedback_bt_vendor import FIRMWARE, INPUTS, RTK, VENDOR, firmware_patches
from feedback_additions import CompiledPolicy, populate as add_files
from feedback_review import regular, require, sha
from package_002 import metadata
from package_h700_five_panel_test20 import MODEL_PROFILE

CONFIG = Path(__file__).resolve().with_name('feedback_bt')
HAL = '/bin/hw/android.hardware.bluetooth@1.0-service'
IMPL = '/lib64/hw/android.hardware.bluetooth@1.0-impl.so'
ADAPTER = '/lib64/libbt-vendor.so'
CORE = '/etc/permissions/handheld_core_hardware.xml'
ORIGINAL_CORE = 'e29b8d0422c445c52a619ca1e6eeee0d909e93b81b96369cb9a386b3066df4b3'
GATED_CORE = '502b319fd3a30d608fdae8f8331f88c1acf47b8896c520d313b662bb1c303ba6'
BOOT_RC = '/system/etc/init/roc-plus-bluetooth.rc'
HAL_RC = '/etc/init/android.hardware.bluetooth@1.0-service.rc'
SKU = 'roc_rg35xxplus'
FEATURES = '/odm/etc/permissions/sku_'+SKU+'/android.hardware.bluetooth.xml'
MANIFEST = '/odm/etc/vintf/manifest_'+SKU+'.xml'
VINTF = '/etc/vintf/manifest.xml'
CONF = '/etc/bluetooth/rtkbt.conf'
POLICY = '/etc/selinux/precompiled_sepolicy'
ORIGINAL_RC = '80234987ee79a7b6070d07cde677cf0ef22a6b50ae08a60343daa65c80e15cb8'
# The product has an arm64-first zygote, and the signed app has no forced ABI.
BUILT_APK = '40ca7f4b3d761a1815fa18ea04621b336a05922f53f574d7aa4b7c60ea6ef11d'
SYSTEM_PINS = {
    '/'+APK: 'e12c25b3a382389ca9afc4efc498c9111819b12f9ff777ae5947990f694540da',
    '/system/etc/bluetooth/bt_did.conf': '309f395e16b14e4c8b7cf62c429ce9eca7d3c42d4880b740c61e4e1d4ba4235e',
    '/system/etc/bluetooth/bt_stack.conf': 'a9d1235b711007d6bcea8c6aa8c99d83e552e6e81951069515a266a57a2e3033',
    BOOT_RC: '62603b5ce0b9a634127a8f9d99cca01ed666a796dc224605a7c3c260a96d5659',
    **{'/system/lib64/'+k+'.so': h for k,h in {
        'android.hardware.bluetooth.audio@2.0': '4f64fa32f8e6a736975ed692132b7fbbe920bc89b37adc0cac89038353b887f4',
        'android.hardware.bluetooth@1.0': '9152adc4d5e25506390772964a275f7cd6708bfdab1398be15041a61e1d3834a',
        'android.hardware.bluetooth.a2dp@1.0': 'b8fca74a64a467167091d221416b54fdca2eeda41735b7f6fde57576345e3648',
        'libbluetooth-binder': 'b8a4080d3a30de761dde7ffcf82a01535e2788ed76e0181385e48813d5d90af9',
        'libbluetooth': 'c9b9b85ab3884cf6a67b58693aaf772ed6c3c5fc1e0b72eee7f0ec201730e5a3',
        'libbluetooth_jni': '4ee0edb18b3b202e73dadc3daf24d2c26fe60e04273df8cc232e1a63efdb0fe2',
        'libldacBT_abr': 'b78678d7b032fc5826becf265803668c4428db8f1d053e03d7fa9b718c596ae2',
        'libldacBT_enc': 'b1149e613ad4b4e1f637d8139e2c433741101e121283d2244e0be1024652d5c4',
    }.items()},
}
VENDOR_PINS = {
    HAL: '5089f5392a03165df8744748ee57f9362e77f0ff84ab249cb981863ee008480b',
    IMPL: '6c9f29e5d1da9858d3d50e205a06b1101eff86bf2d9fa0eaac1c495884c4e03d',
    ADAPTER: 'f4e76c1f223c4c5d70778d6fd480a05cebb1b9e82d6f6ed77935c1abc9aa5fc7',
    CONF: hashlib.sha256(RTK).hexdigest(),
    HAL_RC: '0e46c228fb802a9673495b8125501a96334a533952158c809af3f42ea222a458',
    FEATURES: '15f7f3c7bb628492b4462b0a02a637b0380ea48f7d7fba857a738c6bb1f0b3d5',
    MANIFEST: '63a6bb186059a29f7da9d0ccf7716138a236a852a86fe811ef2b1e06f6398625',
    **{'/etc/firmware/'+k: h for k,h in FIRMWARE.items()},
}
PINS = dict(system=SYSTEM_PINS, vendor=VENDOR_PINS)
DIRS = dict(system=['/system/app/Bluetooth', '/system/etc/bluetooth'],
            vendor=['/etc/bluetooth', '/etc/firmware', '/odm/etc/permissions',
                    '/odm/etc/permissions/sku_'+SKU, '/odm/etc/vintf'])


def file_meta(part, name, dirs=DIRS):
    directory = name in dirs[part]
    executable = name == HAL and part == 'vendor'
    if part == 'system':
        label = 'system_lib_file' if name.startswith('/system/lib64/') else 'system_file'
    elif executable:
        label = 'hal_bluetooth_default_exec'
    elif name.startswith('/lib64/'):
        label = 'vendor_file'
    else:
        label = 'vendor_configs_file'
    return dict(kind='directory' if directory else 'regular',
                mode='0755' if directory or executable else '0644', uid=0,
                gid=2000 if part == 'vendor' and (directory or executable) else 0,
                selinux='u:object_r:'+label+':s0')


def check_metadata(image, part, dirs=DIRS, pins=PINS):
    for name in dirs[part]+list(pins[part]):
        require(metadata(image, name) == file_meta(part, name, dirs), 'Wrong owner, mode or label '+name)
    if part == 'vendor':
        require(metadata(image, CORE) == file_meta('vendor', CORE), 'Changed core metadata')


def populate(part, image, original, payloads, work):
    return add_files(part, image, original, payloads, work, files=PINS[part], folders=DIRS[part],
                     replace_vendor=CORE, file_meta=file_meta, check_metadata=check_metadata)


def check_gates(boot_rc, hal_rc, features, manifest):
    def lines(data):
        return [s.strip() for s in data.decode().splitlines() if s.strip() and not s.strip().startswith('#')]

    def triggers(row, event, props):
        title, *extra = row.split(' && ')
        return title == 'on '+event and all(x.startswith('property:') and '=' in x
                    and props.get(x[9:].split('=')[0]) == x.split('=',1)[1] for x in extra)

    first, second = lines(boot_rc), lines(hal_rc)
    require(len(first) == 3 and first[1:] == [
        'setprop ro.boot.product.hardware.sku '+SKU,
        'setprop ro.bt.bdaddr_path /sys/class/addr_mgt/addr_bt'], 'Wrong SKU or address source')
    require(len(second) == 14 and second[:8] == [
        'service vendor.bluetooth-1-0 /vendor'+HAL, 'class hal', 'disabled', 'oneshot',
        'capabilities BLOCK_SUSPEND NET_ADMIN SYS_NICE', 'user bluetooth', 'group bluetooth',
        'writepid /dev/stune/foreground/tasks'], 'Unrestricted Bluetooth service')
    require(second[9:] == [
        'chown bluetooth bluetooth /dev/ttyS1', 'chmod 0660 /dev/ttyS1',
        *['chown bluetooth bluetooth /sys/devices/platform/soc/soc@03000000:bt/rfkill/rfkill%d/state'%i
          for i in (0,1)], 'start vendor.bluetooth-1-0'], 'Unscoped service commands')
    enabled = []
    for name in list(MODEL_PROFILE)+['', 'unknown', 'rg35xxplus2']:
        model = {'ro.boot.roc_model': name}
        sku = {'ro.boot.product.hardware.sku':SKU}
        eligible = triggers(first[0], 'early-init', model)
        require(not triggers(second[8], 'boot', model), 'HAL started without SKU')
        require(triggers(second[8], 'boot', model | sku) == (name=='rg35xxplus'),
                'Wrong model with Plus SKU')
        if eligible:
            require(triggers(second[8], 'boot', model | sku), 'Plus startup missing')
            enabled.append(name)
    require(len(MODEL_PROFILE) == 12 and enabled == ['rg35xxplus'], 'Unexpected BT model')
    check_declarations(features, manifest)


def check_declarations(features, manifest):
    root = ET.fromstring(features)
    require(root.tag == 'permissions' and sorted(f.get('name') for f in root.findall('feature')) ==
            ['android.hardware.bluetooth','android.hardware.bluetooth_le'], 'Missing radio features')
    hal, = ET.fromstring(manifest).findall('hal')
    require(hal.get('format') == 'hidl' and
            [hal.findtext(n) for n in ['name','transport','version','interface/name','interface/instance']]
            == ['android.hardware.bluetooth', 'hwbinder', '1.0', 'IBluetoothHci', 'default'], 'Bad BT HAL')


def check_vintf(boot, service, manifest, base_vintf):
    for file in (boot,service):
        run(HOST/'bin/host_init_verifier', file)
    require(sha(base_vintf) == 'da7a51995db0e14316f6f86db8bc381e78351566e9b861e7524061c321666b4d',
            'Vendor VINTF changed')
    merged = run(HOST/'bin/assemble_vintf','-i',str(base_vintf)+':'+str(manifest),capture=True)
    require(ET.fromstring(merged).get('target-level') == '4' and
            merged.count('<name>android.hardware.bluetooth</name>') == 1, 'Cannot merge ODM manifest')


def check_inputs(configs, base_vintf):
    boot, service, features, manifest = [regular(configs[k]) for k in (BOOT_RC, HAL_RC, FEATURES, MANIFEST)]
    check_vintf(boot, service, manifest, base_vintf)
    values = [f.read_bytes() for f in (boot, service, features, manifest)]
    check_gates(*values)
    mutants = [(0,b'rg35xxplus',b'rg35xx_2025'), (1,b'disabled',b''), (1,b'oneshot',b''),
               (1,b'ro.boot.roc_model=rg35xxplus',b'ro.boot.roc_model=rg35xxh'),
               (1,b' && property:ro.boot.product.hardware.sku=roc_rg35xxplus',b''),
               (1,b'0660',b'0666'), (1,b'soc/soc@03000000:bt',b'soc/wlan'),
               (2,b'bluetooth_le',b'wifi'), (3,b'hwbinder',b'passthrough')]
    for index,old,new in mutants:
        changed = values.copy()
        changed[index] = changed[index].replace(old,new)
        try:
            check_gates(*changed)
        except (ValueError, AssertionError, RuntimeError):
            continue
        raise ValueError('Accepted unsafe Bluetooth configuration '+old.decode())
    return dict(eligible=['rg35xxplus'], models=len(MODEL_PROFILE), negative_cases=len(mutants),
                init_scripts=2, manifests_merged=True)


def permissions(vendor):
    policy = regular(vendor/POLICY[1:])
    require(sha(policy) == '93f36e0189c8a81be2d850e437c91b88b1704548729fc2ba737f0c8362b5c546',
            'New policy is not allowed')
    db = CompiledPolicy(policy)
    hal = 'hal_bluetooth_default'
    queries = [('init','exported2_default_prop','property_service','set'),
               ('init','exported_bluetooth_prop','property_service','set'),
               ('init','hal_bluetooth_default_exec','file','read open getattr execute'),
               ('vendor_init','exported2_default_prop','file','open read map getattr'),
               ('vendor_init','hci_attach_dev','chr_file','setattr'),
               ('vendor_init','sysfs_bluetooth_writable','file','setattr'),
               ('vendor_init','sysfs','file','setattr'),
               (hal,'hci_attach_dev','chr_file','read write open ioctl getattr'),
               (hal,'sysfs_bluetooth_writable','file','read open write getattr'),
               (hal,'sysfs','file','read open write getattr'),
               (hal,'vendor_configs_file','file','read open getattr'),
               (hal,'vendor_file','file','open read map execute'),
               (hal,'exported_bluetooth_prop','file','read open map getattr'),
               ('bluetooth','system_lib_file','file','read open map execute'),
               ('system_server','vendor_configs_file','file','open read getattr')]
    for query in queries:
        require(not db.missing(*query), 'Missing policy access '+str(query))
    return len(queries)


def receipt(name, predicate):
    for path in sorted((REPO/'out').glob('roc-feedback-*/bluetooth-'+name+'.json')):
        if not re.fullmatch(r'roc-feedback-\d{8}T\d{6}Z-[a-z0-9_]{8}', path.parent.name):
            continue
        if path.resolve() != path or not path.is_file():
            continue
        data = json.loads(regular(path).read_bytes())
        local = Path('/home/lpf')/path.parent.name
        if local.is_dir() and local.resolve() == local and predicate(data):
            return local
    raise ValueError('No verified local Bluetooth '+name+' build')


def system_config(system, vendor, staged, boot_rc=BOOT_RC):
    require((system/'odm/etc').readlink() == Path('/vendor/odm/etc'), 'Unexpected ODM mapping')
    require(b'ro.zygote=zygote64_32\n' in (system/'default.prop').read_bytes() and
            b'ro.product.cpu.abilist=arm64-v8a,armeabi-v7a,armeabi\n' in (system/'system/build.prop').read_bytes(),
            'Unsupported app ABI')
    for root in [system/'system', system/'system/product', vendor, vendor/'odm']:
        for loc in ('etc/permissions','etc/sysconfig'):
            for file in (root/loc).glob('*.xml'):
                if file == vendor/CORE[1:] and not staged:
                    continue
                require(not re.search(rb'<feature\s[^>]*android\.hardware\.bluetooth', regular(file).read_bytes()),
                        'Unexpected unscoped radio feature')
        for file in [root/'build.prop', *list((root/'etc/init').glob('*.rc'))]:
            if not file.is_file() or file == system/boot_rc[1:]:
                continue
            require(not re.search(rb'(?m)^\s*(?:setprop\s+)?ro\.(?:boot\.product\.hardware\.sku|bt\.bdaddr_path)[ =]',
                                  file.read_bytes()), 'Preexisting Bluetooth property')
    require(sha(vendor/CORE[1:]) == (GATED_CORE if staged else ORIGINAL_CORE), 'Changed core features')
    require(sha(system/'system/lib64/hw/audio.a2dp.default.so') ==
            'ca5100c46e853a905a34b67debd60cd5fbc1023a6c724b34a99543fad0663746'
            and sha(vendor/'etc/audio_policy_configuration.xml') ==
            'dff8e85e3328c55a3b578fc88e9ab771918f9d713be24d76ddfd591b1493c58f'
            and sha(vendor/'etc/a2dp_audio_policy_configuration.xml') ==
            'e20164e2412fa4b6497a908b2304dd8fe19684925fbae38ed6461ad60f3a9ec2', 'Changed A2DP path')
    require(sha(vendor/'firmware/rtlbt/rtl8821c_fw') ==
            '897698b5aa750afa20db1a984bf66ac60dca06e896e32748f9b0cf7f3492fa2a'
            and sha(vendor/'firmware/rtlbt/rtl8821c_config') ==
            'dec80607c1bb6cbbcf59e085997bfc32fe6aa3dd3919c95b827778254805a37f',
            'Original firmware changed')


def stack_root():
    def matches(report):
        pins = {name[1:]: digest for name, digest in SYSTEM_PINS.items() if name != BOOT_RC}
        pins[PACKAGE] = BUILT_APK
        pins.update({'vendor'+k: VENDOR_PINS[k] for k in (HAL, IMPL)})
        pins['vendor'+HAL_RC] = ORIGINAL_RC
        return report['platform_certificate'] == PLATFORM_CERT and all(
            report['goals'].get(k) == pins[k] for k in GOALS)

    return receipt('stack', matches)/'bt/out/target/product/roc_os_source64'


def package_app(work, root):
    """Fix the legacy D8 header in this one pinned APK, retaining its signer."""
    original = regular(root/PACKAGE)
    require(original.resolve() == original and sha(original) == BUILT_APK, 'Changed stack app')
    verify_cert(original)
    directory = work/'bt-app'
    directory.mkdir()
    with zipfile.ZipFile(original) as archive:
        data = archive.read('classes.dex')
    dex = normalize_dex(data, 'bluetooth_jni')
    require(data[:8] == dex[:8] and data[32:] == dex[32:], 'Unexpected Bluetooth DEX delta')
    return install_dex(directory, original, APK, dex)


class Layout(NamedTuple):
    boot: str
    pins: dict
    dirs: dict
    configs: dict
    validate: object
    adapter: str


PLUS = Layout(BOOT_RC, PINS, DIRS, {k:CONFIG/Path(k).name for k in (BOOT_RC, HAL_RC, FEATURES, MANIFEST)},
              check_inputs, 'vendor')


def prepare(work, system, vendor, layout=PLUS):
    system_config(system, vendor, False, layout.boot)

    def adapter_ok(report):
        return (report['vendor_library'] == layout.pins['vendor'][ADAPTER] and report['source'] == INPUTS[1]
                and report['uart_simulations'] == 6 and report['patch_segments'] == [55,132]
                and (layout.adapter == 'vendor' or report['power_and_socket_tests'] is True))

    def app_ok(report):
        return (report['built'] == BUILT_APK and report['platform_certificate'] == PLATFORM_CERT
                and report['corrected'] == SYSTEM_PINS['/'+APK])

    root = stack_root()
    app = receipt('apk', app_ok)/'bt-app'/Path(APK).name
    adapter = receipt(layout.adapter, adapter_ok)/'rtk/libbt-vendor.so'
    sys_changes = {name:root/name[1:] for name in layout.pins['system']}
    configs = layout.configs
    sys_changes.update({'/'+APK:app, layout.boot:configs[layout.boot]})
    core = work/'core.xml'
    core.write_bytes((vendor/CORE[1:]).read_bytes().replace(b'    <feature name="android.hardware.bluetooth" />\n', b''))
    require(sha(core) == GATED_CORE, 'Unexpected handheld features file')
    conf = work/'rtkbt.conf'
    conf.write_bytes(RTK)
    ven_changes = {CORE:core, ADAPTER:adapter, CONF:conf,
                   **{k:root/'vendor'/k[1:] for k in [HAL,IMPL]},
                   **{k:v for k,v in configs.items() if k!=layout.boot},
                   **{'/etc/firmware/'+k:VENDOR.parent/'firmware'/k for k in FIRMWARE}}
    changes = dict(system=sys_changes, vendor=ven_changes)
    for part, pins in layout.pins.items():
        for key, digest in pins.items():
            path = regular(changes[part][key])
            require(path.resolve() == path and sha(path) == digest, 'Unexpected BT artifact '+key)
    checks = layout.validate(configs, vendor/VINTF[1:])
    checks.update(policy_checks=permissions(vendor), simulations=6, bsp_inputs=INPUTS[0])
    return changes, checks


def audit(system, vendor, layout=PLUS):
    system_config(system, vendor, True, layout.boot)
    configs = {k:(system if k == layout.boot else vendor)/k[1:] for k in layout.configs}
    checks = layout.validate(configs, vendor/VINTF[1:])
    libs = {}
    for part, root in [('system',system),('vendor',vendor)]:
        check_metadata(root.parent/(part+'.raw'), part, layout.dirs, layout.pins)
        for name, pin in layout.pins[part].items():
            path = regular(root/name[1:])
            require(sha(path) == pin, 'Wrong installed Bluetooth file '+name)
            if name.endswith('.so') or name == HAL:
                libs[path.name] = dependencies(system, vendor, path, part, 64)
    jni = system/'system/lib64/libbluetooth_jni.so'
    stack = system/'system/lib64/libbluetooth.so'
    require(b'libbluetooth.so' in jni.read_bytes() and 'bluetoothInterface' in symbols(stack,64)[2],
            'Missing JNI to stack link')
    require(b'libbt-vendor.so' in (vendor/IMPL[1:]).read_bytes()
            and 'BLUETOOTH_VENDOR_LIB_INTERFACE' in symbols(vendor/ADAPTER[1:],64)[2],
            'Missing HCI adapter link')
    apk = system/APK
    verify_cert(apk)
    with zipfile.ZipFile(apk) as package:
        dex = package.read('classes.dex')
        require(package.testzip() is None and dex[12:32] == hashlib.sha1(dex[32:]).digest()
                and b'bluetooth_jni' in dex, 'Bluetooth APK or DEX')
    info = run(SDK/'bin/aapt','dump','xmltree',apk,'AndroidManifest.xml',capture=True)
    require('package="com.android.bluetooth"' in info and '"android.uid.bluetooth"' in info and
            'use32bitAbi' not in info, 'Unexpected Bluetooth app ABI or identity')
    checks.update(elf_closures=libs, policy_checks=permissions(vendor), platform_signed=True,
                  bsp_patch_segments=firmware_patches(vendor/'etc/firmware'),
                  runtime_verified=False, rfkill_path_verified_on_device=False)
    return checks


if __name__ == '__main__':
    from feedback_review import json_write, workspace
    work, out = workspace()
    app = package_app(work, stack_root())
    digest = sha(app)
    json_write(out/'bluetooth-apk.json', {'built': BUILT_APK, 'corrected': digest,
                                         'platform_certificate': PLATFORM_CERT})
    print('Checked Bluetooth app SHA-256:', digest)
