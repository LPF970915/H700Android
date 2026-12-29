"""Private H700 HDMI audio experiment. Never alter the retained Java tree or boot assets."""
import hashlib
import re
import shlex
import struct
import xml.etree.ElementTree as ET
import zipfile

from feedback_android import (HOST, JAVAC, JDK, NATIVE, OUT, PINS, SDK, SOONG, normalize_dex,
                              replace_classes, run)
from feedback_image import HDMI_PREOPT
from rg35xxh_display import BOOT_OFFSET, TOC_BYTES, TOC_OFFSET, fdt_properties, read_toc
from verify_002 import regular, require, sha

STEM = 'com/android/server/WiredAccessoryManager'
SOURCE = NATIVE/'device/roc/roc_os_source64/Services/Core/java'/(STEM+'.java')
SOURCE_HASH = '74238524633a094d579dc972ca1c4d9932d154ace92323ab8262626e6df274bc'
OBJ = OUT/'target/common/obj/JAVA_LIBRARIES/services.rocsource_intermediates'
CLASSES = '350b46f0e419ba1ecf6557e2fba746946b685c27b744339f06ab8632b62e76c0'
STOCK = '60b181c2d9a8df724237b9f9c80104fc6e8ce23ba65d6bc96483d6d39cc60e5d'
JAR = '/system/framework/services.rocsource.jar'
CONFIG = '/etc/audio_platform_info.xml'
CONFIG_HASH = '82d073014fb3c962d54aafe79d5a1dab900d37a89a17536832a0ec3ab4b00aa4'
POLICY_HASH = 'dff8e85e3328c55a3b578fc88e9ab771918f9d713be24d76ddfd591b1493c58f'
MATCH = '.*audio.*|hdmi'
OLD = b'type="frontend" card_name="sndhdmi" device="0"'
NEW = OLD.replace(b'sndhdmi', b'ahubhdmi')
DEX_NAMES = ('classes.dex', 'classes2.dex')
MANIFEST = 'META-INF/MANIFEST.MF'

# The display and analog jack report *different* extcon nodes. A message
# cannot clear the other node's bits. 4.9 state_show() uses one key per line.
METHODS = r'''    private static int mergeExtconState(int previous, int mask, int state) {
        return (previous & ~mask) | (state & mask);
    }

    private static void updateBit(int[] maskAndState, int position, String state, String name) {
        if (state == null) return;
        String prefix = name + "=";
        int value = -1;
        for (String token : state.split("\n")) {
            token = token.trim();
            if (token.startsWith("STATE=")) token = token.substring(6);
            if (!token.startsWith(prefix)) continue;
            if (value != -1) return; // Ambiguous duplicate, leave this cable alone.
            if (token.equals(prefix + "1")) value = 1;
            else if (token.equals(prefix + "0")) value = 0;
            else return;
        }
        if (value < 0) return;
        maskAndState[0] |= position;
        if (value == 1) maskAndState[1] |= position;
    }
'''


def render():
    require(sha(regular(SOURCE)) == SOURCE_HASH, 'Unexpected wired accessory source')
    original = SOURCE.read_text()
    for old, new in (
            ('getExtconInfos(".*audio.*")', 'getExtconInfos("'+MATCH+'")'),
            ('updateLocked(name, mHeadsetState | (mask & state) & ~(mask & ~state));',
             'int next = mergeExtconState(mHeadsetState, mask, state);\n'
             '                if (next != mHeadsetState) updateLocked(name, next);')):
        require(original.count(old)==1, 'Ambiguous extcon patch')
        original = original.replace(old, new)
    cut = original.rindex('    /**\n     * Updates the mask bit')
    require(original[cut:].count('private static') == 1 and
            'private static void updateBit(' in original[cut:], 'Unexpected class tail')
    return original[:cut]+METHODS+'}\n'


def test_java(work, text):
    # Run the actual bit assignments and calls from the modified class, with
    # no Android stubs. Exhaust every old bitset and every partial 4-cable report.
    constants = re.findall(r'private static final int BIT_[A-Z_]+ = \(1 << \d\);', text)
    calls = re.findall(r'updateBit\(maskAndState,.*?;', text)
    pattern = re.findall(r'ExtconInfo.getExtconInfos\("([^"]+)"\)', text)
    require(len(constants)==6 and len(calls)==4 and pattern==[MATCH] and
            'DEVICE_OUT_HDMI' in text and 'mAudioManager.setWiredDeviceConnectionState(' in text,
            'Unexpected extcon wiring')
    harness = 'public class ExtconTest {\n'+'\n'.join(constants)+'\n'+METHODS
    harness += 'static int parse(int old, String status) { int[] maskAndState={0,0};\n'
    harness += '\n'.join(calls)+'\n'
    harness += r'''
        return mergeExtconState(old, maskAndState[0], maskAndState[1]);
    }
    static void check(boolean ok) { if (!ok) throw new AssertionError(); }
    public static void main(String[] args) {
        for (String ok : new String[]{"hdmi", "audio", "sunxi-audio0"}) check(ok.matches(args[0]));
        for (String no : new String[]{"usb", "hdmi-arc", "display", "dp"}) check(!no.matches(args[0]));
        String[] keys = {"MICROPHONE", "HEADPHONE", "HDMI", "LINE-OUT"};
        int[] bits = {1, 2, 16, 32};
        for (int previous=0; previous<64; previous++) {
            for (int report=0; report<81; report++) {
                String msg = "";
                int expected = previous;
                int value = report;
                for (int i=0; i<4; i++, value/=3) {
                    int v = value % 3;
                    if (v == 2) continue;
                    msg += keys[i] + "=" + v + "\n";
                    if (v == 1) expected |= bits[i]; else expected &= ~bits[i];
                }
                check(parse(previous, msg) == expected);
                check(parse(expected, msg) == expected);
                check(parse(previous, "STATE="+msg) == expected);
            }
            for (String bad : new String[]{null, "", "HDMI=11", "HDMI=10", "HDMI=-1",
                    "BADHDMI=1", "HDMI=0\nHDMI=1", "HDMI=1\nHDMI=0", "HDMI=", "HDMI=on"}) {
                check(parse(previous, bad) == previous);
            }
        }
        int s = parse(0, "HDMI=1");
        check(s == 16);
        s = parse(s, "HEADPHONE=1\r\n");
        check(s == 18);
        s = parse(s, "HDMI=0");
        check(s == 2);
        check(parse(s, "HEADPHONE=0") == 0);
        System.out.println("OK");
    }
}
'''
    source = work/'ExtconTest.java'
    source.write_text(harness)
    run(JAVAC, '-source','8','-target','8','-proc:none', '-d', work, source)
    require(run(JDK/'bin/java', '-cp', work, 'ExtconTest', MATCH, capture=True).strip()=='OK',
            'Extcon host check failed')
    return dict(partial_events=64*81, invalid_events=64*10, repeated=True, independent_jacks=True)


def build_flags():
    """Read only the relevant argument vectors from the original user build."""
    require(sha(SOONG)==PINS[SOONG], 'Unknown Soong graph')
    continuation = ''
    keys, opts = (), {}
    with SOONG.open() as f:
        for line in f:
            if continuation:
                line = line.lstrip()
            if line.endswith('$\n'):
                continuation += line[:-2]
                continue
            line, continuation = continuation + line.strip(), ''
            if line.startswith('build '):
                keys = ()
                if '/Services/Core/services.rocsource.core.unboosted/android_common/javac/' in line[:240] \
                        and ': g.java.javac ' in line:
                    keys = ('bootClasspath', 'classpath')
                if '/Services/services.rocsource/android_common/dex/' in line[:240] and ': g.java.d8 ' in line:
                    keys = ('d8Flags',)
            name, _, args = line.partition(' = ')
            if name in keys:
                require(name not in opts, 'Duplicate Soong rule')
                opts[name] = shlex.split(args)
    require(opts['bootClasspath'][0]=='-bootclasspath' and opts['classpath'][0]=='-classpath'
            and len(opts['classpath'])==2 and opts['d8Flags'][:2]==['--min-api','29'],
            'Unexpected services flags')
    return opts


def definitions(data):
    """Collect raw class descriptors across all dex files, including synthetic classes."""
    def word(start):
        return struct.unpack_from('<I', data, start)[0]
    n_strings, strings, n_types, types = struct.unpack_from('<4I', data, 56)
    count, offset = struct.unpack_from('<II', data, 96)
    names = set()
    for i in range(count):
        type_id = word(offset+32*i)
        require(type_id<n_types, 'Invalid DEX type')
        descriptor = word(types+4*type_id)
        require(descriptor<n_strings, 'Invalid DEX string')
        start = word(strings+4*descriptor)
        while data[start] & 128:  # Skip the ULEB128 length.
            start += 1
        end = data.index(b'\0', start+1)
        name = data[start+1:end]
        require(name.startswith(b'L') and name.endswith(b';'), 'Bad class descriptor')
        names.add(name)
    require(len(names)==count, 'Duplicate classes in DEX')
    return names


def inventory(path, patched):
    with zipfile.ZipFile(path) as z:
        require(sorted(z.namelist())==sorted([*DEX_NAMES, MANIFEST]) and not z.testzip(),
                'Damaged services archive')
        require(z.read(MANIFEST)==b'Manifest-Version: 1.0\nCreated-By: soong_zip\n\n', 'Manifest drift')
        names = set()
        matches = 0
        for n in DEX_NAMES:
            data = z.read(n)
            require(data[:8]==b'dex\n039\0', 'Wrong services DEX version')
            if patched:
                require(z.getinfo(n).compress_type==zipfile.ZIP_STORED and normalize_dex(data)==data,
                        'Unexpected DEX storage or integrity')
            current = definitions(data)
            require(not names.intersection(current), 'Duplicate class across dex files')
            names.update(current)
            matches += int(MATCH.encode() in data)
        require(len(names)==6077 and b'Lcom/android/server/WiredAccessoryManager;' in names
                and matches==int(patched), 'Unexpected services payload')
        return names


def build_services(work, source, original):
    parent = OBJ/'classes.jar'
    require(sha(parent)==CLASSES and sha(original)==STOCK, 'Unknown services inputs')
    opts = build_flags()
    main = work/'WiredAccessoryManager.java'
    main.write_text(source)
    classes, dex, combined = work/'classes', work/'dex', work/'input.jar'
    classes.mkdir()
    dex.mkdir()
    run(JAVAC, '-source', '8', '-target', '8', '-encoding', 'UTF-8', '-g:source,lines',
        '-sourcepath', '', '-proc:none', '-XDstringConcat=inline', *opts['bootClasspath'],
        '-classpath', str(parent)+':'+opts['classpath'][1], '-d', classes, main)
    replace_classes(parent, classes, STEM, combined)
    with zipfile.ZipFile(parent) as before, zipfile.ZipFile(combined) as after:
        names = {n for n in before.namelist() if n.endswith('.class')}
        changed = {n for n in names if before.read(n)!=after.read(n)}
        require(names==set(after.namelist()) and STEM+'.class' in changed and
                all(n.startswith(STEM) for n in changed), 'Unrelated service changed')
    run(HOST/'bin/d8','-JXmx2048M','-JXX:TieredStopAtLevel=1','--output',dex,*opts['d8Flags'],combined)
    require({f.name for f in dex.glob('*.dex')}==set(DEX_NAMES), 'New multi-dex layout')
    raw, aligned = work/'services.zip', work/'services.rocsource.jar'
    with zipfile.ZipFile(raw,'x') as z, zipfile.ZipFile(original) as parent_jar:
        for name in DEX_NAMES:
            z.writestr(zipfile.ZipInfo(name), normalize_dex((dex/name).read_bytes()))
        z.writestr(zipfile.ZipInfo(MANIFEST), parent_jar.read(MANIFEST))
    run(SDK/'bin/zipalign','-p','4',raw,aligned)
    run(SDK/'bin/zipalign','-c','4',aligned)
    require(inventory(original, False)==inventory(aligned,True), 'System service classes drifted')
    return aligned, sorted(changed)


def hdmi_board(prefix):
    from package_h700_five_panel_test20 import parts
    data = regular(prefix).read_bytes()
    toc = data[TOC_OFFSET:TOC_OFFSET+TOC_BYTES]
    entry, = [e for e in read_toc(toc)['items'] if e['name']=='dtb']
    control = toc[entry['offset']:entry['offset']+entry['bytes']]
    for tree in (control, parts(data[BOOT_OFFSET:])['dtb']['data']):
        props = fdt_properties(tree)[1]
        for name, value in [('status','okay'), ('compatible','allwinner,sunxi-snd-mach'),
                            ('soundcard-mach,name','ahubhdmi')]:
            require(props['/soc@03000000/ahub1_mach/'+name]['data']==value.encode()+b'\0',
                    'Unexpected ALSA card in device tree')


def routing(vendor, patched):
    policy = vendor/'etc/audio_policy_configuration.xml'
    require(sha(regular(policy))==POLICY_HASH, 'Wrong audio policy')
    ports = ET.parse(policy)
    require(ports.find('.//devicePort[@tagName="HDMI Out"][@type="AUDIO_DEVICE_OUT_AUX_DIGITAL"]'
                       '[@role="sink"]') is not None and
            ports.find('.//route[@sink="HDMI Out"][@sources="primary output"]') is not None,
            'No HDMI media path')
    blob = regular(vendor/CONFIG[1:]).read_bytes()
    orig = blob.replace(NEW,OLD) if patched else blob
    require(hashlib.sha256(orig).hexdigest()==CONFIG_HASH and orig.count(OLD)==1 and
            blob==(orig.replace(OLD,NEW) if patched else orig), 'Unexpected audio platform configuration')
    xml = ET.fromstring(blob)
    profile, = [node for node in xml.iter('platform_devices_profile')
                if node.find('platform_devices[@devices="OUT_HDMI"]') is not None]
    card, = profile.findall('snd_card_config')
    for key, value in dict(card_name='ahubhdmi' if patched else 'sndhdmi',
                           type='frontend', device='0', channels='2', rate='48000').items():
        require(card.get(key)==value, 'HDMI card '+key)
    return orig.replace(OLD,NEW)


def prepare(work, system, vendor):
    hdmi_board(work/'prefix.raw')
    config = work/'audio_platform_info.xml'
    config.write_bytes(routing(vendor, False))
    source = render()
    info = test_java(work, source)
    print('Compiling WiredAccessoryManager and checking system server class sets', flush=True)
    archive, changed = build_services(work, source, system/JAR[1:])
    info.update(device_trees=2, classes_replaced=changed, source=hashlib.sha256(source.encode()).hexdigest())
    return dict(system={JAR:archive}, vendor={CONFIG:config}), info


def audit(system, vendor):
    require('export SYSTEMSERVERCLASSPATH '+JAR+':' in (system/'init.environ.rc').read_text(),
            'Unexpected system server classpath')
    require(not any((system/name[1:]).exists() for name in HDMI_PREOPT), 'Stale service preopt')
    routing(vendor, True)
    file = regular(system/JAR[1:])
    run(SDK/'bin/zipalign', '-c', '4', file)
    require(sha(OBJ/'javalib.jar')==STOCK and inventory(OBJ/'javalib.jar',False)==inventory(file,True),
            'Unexpected installed services')
    return dict(card='ahubhdmi', rate_hz=48000, channels=2, services=sha(file),
                unchanged_class_set=6077, observed_nodes=MATCH, physical_output_verified=False)
