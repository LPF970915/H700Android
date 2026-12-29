"""Read-only codec checks against files extracted from the official Android user image."""
from functools import lru_cache
from pathlib import Path
import re
import struct
import subprocess
from xml.etree import ElementTree as ET

from verify_002 import regular, require, sha


HARDWARE = {
    'avc': ('video/avc', 'h264', 'libawh264.so'),
    'hevc': ('video/hevc', 'hevc', 'libawh265.so'),
    'vp9': ('video/x-vnd.on2.vp9', 'vp9', 'libawvp9Hw.so'),
}
# sha256 of the misplaced ELF32 plug-ins on BOTH partitions, then the AArch64
# inputs in the retained BSP. Do not copy externally sourced binary patches.
PLUGINS = {
    'libawh265soft.so': ('0b5afe81550187463fab89cafee93bdad4257616d29480371458306359521e26',
                         'a6c8a24162e083966a3597b84354667afd604af8a910f23f0f076b3cea992cdf'),
    'libawvp9soft.so': ('fc0c872a4b17fa0b92b0baa206adbd95f8210d6789d5208394fd28795efb89b5',
                        '197ddc262a81d6bf64aeb42c998ebff32a90319fa916b1e4131002aae5308a68'),
    'libawwmv12soft.so': ('0bc68ec3025c943ae2aa314e61ad1aacdc7269d6efa8a76e44e83229a4314991',
                          '8bc0ad4d1344ddd1afc6e1369576c60d16beb5c99f50f286f47e51331f642c46'),
}
CODEC_XML = '/etc/media_codecs.xml'
UEVENTD = '/ueventd.rc'
CHILDREN = ('media_codecs_google_audio.xml', 'media_codecs_google_video.xml')
CHIP = '/dev/cedar_dev'
RULE = CHIP+'         0660   mediacodec mediacodec'
PREVIOUS = {
    CODEC_XML:'152e5797f0b9a27101faf43614b438f6b75022e9c24423e333582dccbbaed3b4',
    UEVENTD:'c59ed9aaf33e260bb61bf003c8f0526df255a87adb16d7300964432d021ab6f9',
}
UNCHANGED = {
    '/etc/'+CHILDREN[0]:'f33464aee38c30e1fe52764bdb1d98ccd56a8214618d03b061b0fd63c38b0000',
    '/etc/'+CHILDREN[1]:'876f5f850cbb5ce4f7a9582654ce006888903e6016dd0b8053e61ab0fd993839',
    '/etc/selinux/vendor_file_contexts':'d2a400cf552630cc5a1669015e487a89f14b4b06e644cfb03794424209699852',
    '/etc/selinux/vendor_sepolicy.cil':'347cb23719a66e2adb01ba56f4b64c7e402119d0814d25a7f7cf13ca23757d3e',
    '/bin/hw/android.hardware.media.omx@1.0-service':'02386c13e023701f7cc33cb8d988064cf7e100293650515029a07106af9c76dc',
    '/etc/init/android.hardware.media.omx@1.0-service.rc':'764d52f4043dfff6297ebde167e7c30dc1cff6354a3c2e19aedce3eb96c8f2b2',
    '/lib/libstagefrighthw.so':'5c85bd6593b5e1fa3e31dbfbec6d65a3040fc3bdc8179c63b3c7dfdbbb2ecc5f',
    '/lib/libOmxCore.so':'ab8f053bb4c8e139a2e9ff086fe6f44c03843789defa423b95d8058906cdf60c',
    '/lib/libOmxVdec.so':'2134943da699c5aff473759c070d60bac23dde1225d9b40b663be6667c4593d2',
}


def configuration():
    root = ET.Element('MediaCodecs')
    root.append(ET.Comment('ROC OS experimental playback only. No encoder or secure decoder changes.'))
    for child in CHILDREN:
        ET.SubElement(root, 'Include', href=child)
    decoders = ET.SubElement(root, 'Decoders')
    for suffix, (mime, _, _) in HARDWARE.items():
        node = ET.SubElement(decoders, 'MediaCodec', name='OMX.allwinner.video.decoder.'+suffix,
                             type=mime)
        for port in ('input', 'output'):
            ET.SubElement(node, 'Quirk', name=f'requires-allocate-on-{port}-ports')
        # Bound the test surface to a single 720p stream. These are experimental
        # request limits, not a measurement of throughput or power.
        ET.SubElement(node, 'Limit', name='size', min='176x144', max='1280x720')
        ET.SubElement(node, 'Limit', name='alignment', value='2x2')
        ET.SubElement(node, 'Limit', name='block-size', value='16x16')
        ET.SubElement(node, 'Limit', name='blocks-per-second', range='1-108000')
        ET.SubElement(node, 'Limit', name='bitrate', range='1-12000000')
        ET.SubElement(node, 'Limit', name='concurrent-instances', max='1')
    ET.indent(root, '    ')
    return b'<?xml version="1.0" encoding="utf-8"?>\n'+ET.tostring(root)+b'\n'


def validate_xml(blob, software):
    root = ET.fromstring(blob)
    require(root.tag == 'MediaCodecs' and [n.tag for n in root] == ['Include','Include','Decoders'],
            'Unexpected media section')
    require([n.attrib for n in root.findall('Include')] == [{'href':n} for n in CHILDREN],
            'Missing software decoder lists')
    decoders = root.find('Decoders')
    require(len(decoders) == 3, 'Unexpected decoder count')
    soft = ET.fromstring(software)
    for node, (suffix, (mime, name, _)) in zip(decoders, HARDWARE.items()):
        require(node.tag == 'MediaCodec' and
                node.attrib == {'name':'OMX.allwinner.video.decoder.'+suffix, 'type':mime},
                'Unexpected hardware entry')
        require(any(n.get('name') == 'OMX.google.'+name+'.decoder' and n.get('type') == mime
                    for n in soft.iter('MediaCodec')), 'Missing software alternative')
        limits = {n.get('name'):n.attrib for n in node.findall('Limit')}
        require(len(limits) == 6 and limits['size'].get('max') == '1280x720'
                and limits['blocks-per-second'].get('range') == '1-108000'
                and limits['concurrent-instances'].get('max') == '1', 'Unexpected test limits')
    require(blob == configuration(), 'Unapproved hardware profile')


def check_abi(file, width):
    with regular(file).open('rb') as stream:
        head = stream.read(20)
    require(width in (32,64) and head[:7] == b'\x7fELF'+bytes((width//32,1,1))
            and struct.unpack_from('<HH',head,16) == (3, 183 if width==64 else 40),
            'Unexpected shared library ABI: '+str(file))


@lru_cache(maxsize=256)
def symbols(file, width):
    check_abi(file, width)
    text = subprocess.run(['/usr/bin/readelf','-W','-d','--dyn-syms',file], check=True,
                          capture_output=True, text=True).stdout
    dependencies = re.findall(r'\(NEEDED\).*?\[([\w.+@-]+)\]', text)
    require(len(dependencies) == text.count('(NEEDED)'), 'Unexpected SONAME format in '+file.name)
    imports, exports = set(), set()
    # ARM libc IFUNC symbols may be rendered as "<OS specific>: 10".
    for match in re.finditer(r'\b(GLOBAL|WEAK)\s+(DEFAULT|PROTECTED)\s+(\d+|UND|ABS)\s+(\S+)', text):
        name = match[4].split('@')[0]
        if match[3] != 'UND':
            exports.add(name)
        elif match[1] == 'GLOBAL':
            imports.add(name)
    require(exports or imports, 'No dynamic symbols: '+file.name)
    return dependencies, imports, exports


def dependencies(system, vendor, file, namespace, width):
    """Offline NEEDED closure and symbol names. Never execute supplied ELF files."""
    directory = 'lib64' if width == 64 else 'lib'
    platform = system/'system'/directory
    runtime = system/'system/apex/com.android.runtime.release'/directory/'bionic'
    llndk = (system/'system/etc/llndk.libraries.29.txt').read_text().splitlines()
    paths = (platform/'vndk-29', platform/'vndk-sp-29')
    seen, exports = set(), set()
    todo, imports, defined = symbols(file, width)
    todo = [(namespace, name) for name in todo]
    while todo:
        owner, soname = todo.pop()
        if soname in ('libc.so', 'libm.so', 'libdl.so'):
            dirs = [runtime]
        elif owner == 'system' and soname in (
                'libnativehelper.so', 'libandroidicu.so', 'libicui18n.so', 'libicuuc.so'):
            # Android Q exposes these APEX libraries through the runtime link.
            # Do not extend the vendor namespace or search arbitrary APEXes.
            config = regular(system/'system/etc/ld.config.29.txt')
            require(sha(config) == 'b14878ce69280a6b370c146d1ee6dbd9827eedd5002a836f7c601c0c98e3b9e7'
                    and 'namespace.default.link.runtime.shared_libs += '+soname
                    in config.read_text().splitlines(), 'Missing runtime link')
            dirs = [runtime.parent]
        elif owner == 'system' or soname in llndk or soname == 'ld-android.so':
            dirs = [platform]
        else:
            dirs = [vendor/directory, *paths]
        found = next((d/soname for d in dirs if not (d/soname).is_symlink()
                      and (d/soname).is_file()), None)
        require(found is not None, f'{file.name} needs missing {soname}')
        if found in seen:
            continue
        seen.add(found)
        next_owner = 'system' if found.parent in (runtime, runtime.parent, platform) else 'vendor'
        libs, _, names = symbols(found, width)
        todo.extend((next_owner, lib) for lib in libs)
        exports.update(names)
    missing = sorted(imports - exports - defined)
    require(not missing, f'{file.name} unresolved symbol names: {missing[:6]}')
    return len(seen)


def check_ueventd(data, system_rule):
    require(b'\r' not in data and data.endswith(b'\n'), 'Non-native ueventd rules')
    rows = [l.split() for l in (data+system_rule).decode().splitlines()
            if l.split() and l.split()[0] == CHIP]
    require(rows == [RULE.split()], 'Unexpected Cedar device rule')
    require(data.endswith((RULE+'\n').encode()), 'Unexpected rule location')


def check_loaded(system, vendor, enabled, donor=None, *, radio=False):
    """Accept a known software baseline or an exact candidate, never a partial mixture."""
    symbols.cache_clear()
    for name, pin in UNCHANGED.items():
        require(sha(vendor/name[1:]) == pin, 'Changed supporting file: '+name)
    if not enabled:
        for name, pin in PREVIOUS.items():
            require(sha(vendor/name[1:]) == pin, 'Unexpected base: '+name)
    codec = (vendor/CODEC_XML[1:]).read_bytes()
    rules = (vendor/UEVENTD[1:]).read_bytes()
    original_rules = (system/'ueventd.rc').read_bytes()
    require(CHIP.encode() not in original_rules, 'Conflicting system policy')
    if radio:
        from check_feedback_radio_kernel import RF_RULE
        require(enabled and rules.endswith(RF_RULE) and rules.count(RF_RULE) == 1 and
                b'rfkill' not in original_rules, 'Unexpected Bluetooth permissions')
        rules = rules.removesuffix(RF_RULE)
    if enabled:
        check_ueventd(rules, original_rules)
        import hashlib
        require(hashlib.sha256(rules.removesuffix((RULE+'\n').encode())).hexdigest() == PREVIOUS[UEVENTD],
                'Unexpected changes to vendor device permissions')
        validate_xml(codec, (vendor/'etc'/CHILDREN[1]).read_bytes())
    else:
        require(CHIP.encode() not in rules, 'Cedar already configured')
        require(donor is not None, 'Missing retained AArch64 sources')
    check_abi(vendor/'bin/hw/android.hardware.media.omx@1.0-service', 32)
    service = (vendor/'etc/init/android.hardware.media.omx@1.0-service.rc').read_text()
    context = (vendor/'etc/selinux/vendor_file_contexts').read_text()
    policy = (vendor/'etc/selinux/vendor_sepolicy.cil').read_text()
    require('user mediacodec' in service and re.search(
        r'^/dev/cedar_dev\s+u:object_r:cedar_device:s0$', context, re.M)
        and '(allow mediacodec cedar_device (chr_file (ioctl read write open)))' in policy,
        'Unexpected codec service or policy')
    hardware = vendor/'lib'
    core = (hardware/'libOmxCore.so').read_bytes()
    adapter = (hardware/'libstagefrighthw.so').read_bytes()
    require(b'libOmxCore.so' in adapter and b'createOMXPlugin' in adapter and b'libOmxVdec.so' in core
            and CHIP.encode() in (hardware/'libVE.so').read_bytes(), 'Incomplete OMX path')
    shared = ['libVE.so', 'libvdecoder.so', 'libOmxCore.so', 'libOmxVdec.so', 'libstagefrighthw.so']
    for kind, (_, _, library) in HARDWARE.items():
        require(('OMX.allwinner.video.decoder.'+kind+'\0').encode() in core, 'Missing codec: '+kind)
        require('CedarPluginVDInit' in symbols(hardware/library, 32)[2], 'Invalid hardware plug-in')
        shared.append(library)
    abi32 = {name:dependencies(system,vendor,hardware/name,'vendor',32) for name in shared}
    abi64 = {}
    for part, folder in [('system', system/'system'), ('vendor',vendor)]:
        misplaced = set()
        for f in (folder/'lib64').rglob('*.so'):
            if f.is_symlink():
                continue
            with regular(f).open('rb') as stream:
                if stream.read(5) == b'\x7fELF\x01':
                    misplaced.add(str(f.relative_to(folder/'lib64')))
        require(misplaced == (set() if enabled else set(PLUGINS)), 'Unexpected ELF32 files in '+part)
        for name, pins in PLUGINS.items():
            image_lib = folder/'lib64'/name
            require(sha(image_lib) == pins[int(enabled)], 'Unrecognized plug-in '+name)
            dst = image_lib if enabled else donor/name
            require(sha(dst) == pins[1], 'Unknown AArch64 input '+name)
            old = symbols(folder/'lib'/name,32)
            new = symbols(dst,64)
            require('CedarPluginVDInit' in old[2] & new[2] and set(new[0]) == set(old[0]),
                    'Different plug-in interface or NEEDED libraries for '+name)
            abi64[part+'/'+name] = dependencies(system, vendor, dst, part, 64)
    return dict(profile='experimental' if enabled else 'software',
                omx_service_bits=32, decoder_types=[m[0] for m in HARDWARE.values()],
                checked_32bit_dependencies=abi32, checked_64bit_dependencies=abi64,
                misplaced_elf32=0 if enabled else 6, protected_software_lists=len(CHILDREN),
                hardware_playback_verified=False, selinux_runtime_verified=False)


def negative_tests(software, vendor, original):
    xml = configuration()
    rules = vendor+(RULE+'\n').encode()
    validate_xml(xml, software)
    check_ueventd(rules, original)
    cases = [(validate_xml, (xml.replace(name, b'unknown'), software))
             for name in (b'media_codecs_google_video.xml', b'media_codecs_google_audio.xml',
                          b'decoder.avc', b'decoder.hevc', b'decoder.vp9', b'1280x720')]
    cases += [(validate_xml, (xml, software.replace(b'OMX.google.h264.decoder', b'disabled'))),
              (check_ueventd, (rules.replace(b'0660', b'0666'), original)),
              (check_ueventd, (rules, rules)), (check_ueventd, (vendor, original))]
    for check, args in cases:
        try:
            check(*args)
        except ValueError:
            continue
        raise ValueError('Invalid media configuration accepted')
    return len(cases)
