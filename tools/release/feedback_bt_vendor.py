"""Build the isolated RTL8821CS H5 adapter from retained BSP sources.

Run via H700FeedbackBtVendor. No device I/O. Keep the stock library sources
untouched, including their notices. This is a Plus-only experiment.
"""
import hashlib
from pathlib import Path
import re
import shlex
import struct

from feedback_android import CC, KATI, NATIVE, PRODUCT, run
from feedback_bt_build import mapped
from feedback_review import json_write, regular, require, sha, workspace

VENDOR = NATIVE/'hardware/realtek/bluetooth/libbt-vendor'
HCI = NATIVE/'system/bt/hci/include'
INPUTS = (51, '5c1d7b19557dd493113af02f4bf23485eeacdb790444805a3fe35725b03cfc2e')
HEADER = '5534d626961f9b0a8c7fdc0087492b792bafd1fdb521bcb750a3f4c8f53d098b'
FIRMWARE = {
    'rtl8821cs_fw': '1aa63714336ee665e85b56e02227c58ff0d568ef654f79c3f284c19b7ad38e96',
    'rtl8821cs_config': '30642bc57010f0be2a3676d7fbae4151408ab8e4e8450f6d061d6d313806e792',
}
RTK = b"""BtDeviceNode=/dev/ttyS1
RtkBtsnoopDump=false
BtSnoopSaveLog=false
RtkbtLogFilter=1
H5LogOutput=0
BtCoexLogOutput=0
RtkBtsnoopNetDump=false
RtkBtAutoRestart=false
"""
# Explicitly assert RTS after the final termios update. Other modem lines
# (especially DTR), the tty driver and system-wide assertion handling stay
# unchanged. An unsuccessful ioctl must not be mistaken for an open H5 link.
SET_RTS = """    int rts = TIOCM_RTS;
    if (ioctl(vnd_userial.fd, TIOCMBIS, &rts) < 0) {
        ALOGE("Cannot assert RTS for the Plus Bluetooth UART");
        close(vnd_userial.fd);
        vnd_userial.fd = -1;
        return -1;
    }
"""
CHECK_NODE = """    if (strcmp(rtkbt_device_node, "/dev/ttyS1") != 0 ||
        rtkbt_transtype != (RTKBT_TRANS_UART | RTKBT_TRANS_H5)) {
        ALOGE("Missing Plus Bluetooth UART configuration");
        return -1;
    }
"""


def fingerprint(root):
    value = hashlib.sha256()
    files = [f for f in sorted(root.rglob('*')) if f.is_file() and f.suffix in ('.mk', '.h', '.c')]
    for path in files:
        value.update(path.relative_to(root).as_posix().encode()+b'\0'+bytes.fromhex(sha(regular(path))))
    return len(files), value.hexdigest()


def firmware_patches(directory):
    for name, digest in FIRMWARE.items():
        require(sha(regular(directory/name)) == digest, f'Wrong Realtek input {name}')
    fw = (directory/'rtl8821cs_fw').read_bytes()
    cfg = (directory/'rtl8821cs_config').read_bytes()
    require(fw[:8] == b'Realtech' and len(fw) == 46996 and fw[-7:-4] == b'\x0a\x01\x00'
            and fw[-4:] == b'\x51\x04\xfd\x77', 'Wrong epatch project')
    require(len(cfg) == 79 and struct.unpack_from('<IH', cfg) == (0x8723ab55, len(cfg)-6),
            'Invalid Realtek configuration')
    count, *table = struct.unpack_from('<5H2I', fw, 12)
    require(count == 2 and table == [1, 2, 13720, 33036, 48, 13888], 'Unexpected epatch table')
    return [(size+len(cfg)+251)//252 for size in table[2:4]]


def render(src, work):
    text = src.read_text()
    if src.name == 'userial_vendor.c':
        point = ('    cfsetispeed(&vnd_userial.termios, baud);\n'
                 '    tcsetattr(vnd_userial.fd, TCSANOW, &vnd_userial.termios);\n')
        require(text.count(point) == text.count('#include <termios.h>') == 1, 'UART source drift')
        text = text.replace('#include <termios.h>', '#include <termios.h>\n#include <sys/ioctl.h>')
        text = text.replace(point, point+SET_RTS)
    elif src.name == 'bt_vendor_rtk.c':
        key = '        strcpy(rtkbt_device_node, rtk_trim(split + 1));'
        point = '    load_rtkbt_conf();\n'
        require(text.count(point) == text.count(key) == 1, 'Configuration source drift')
        text = text.replace(key, '''        if (strcmp(rtk_trim(split + 1), "/dev/ttyS1") != 0) {
            rtkbt_device_node[0] = '\\0';
            fclose(fp);
            return;
        }
        strcpy(rtkbt_device_node, "/dev/ttyS1");''')
        text = text.replace(point, point+CHECK_NODE)
        # The Android Q HAL tests the returned descriptor count, but does
        # not check the result of POWER_CTRL. Do not open a socket (or
        # start its threads) when rfkill or the underlying port failed.
        power = 'upio_set_bluetooth_power(UPIO_BT_POWER_ON);'
        port = '''if(userial_vendor_open((tUSERIAL_CFG *) &userial_H5_cfg) != -1){
                        retval = 1;
                    }'''
        require(text.count(power) == text.count(port) == text.count('int *state = (int *) param;') == 1,
                'Vendor control path changed')
        text = text.replace('int *state = (int *) param;', 'int *state = (int *) param;\n'
                            '                    roc_power_ready = 0;')
        text = text.replace('static int op(bt_vendor_opcode_t opcode, void *param)\n{',
                            'static int op(bt_vendor_opcode_t opcode, void *param)\n{\n'
                            '    static int roc_power_ready = 0;')
        text = text.replace(power, 'roc_power_ready = upio_set_bluetooth_power(UPIO_BT_POWER_ON) == 0;')
        text = text.replace(port, '''if (!roc_power_ready ||
                        userial_vendor_open((tUSERIAL_CFG *) &userial_H5_cfg) == -1)
                        return 0;
                    retval = 1;''')
    elif src.name == 'hardware_uart.c':
        # Report a failed H5 handshake even with auto-restart disabled.
        # This isolated service must not kill itself for a retry.
        old = '''if(rtkbt_auto_restart) {
              if(bt_vendor_cbacks)
                  bt_vendor_cbacks->fwcfg_cb(BT_VND_OP_RESULT_FAIL);
              kill(getpid(), SIGKILL);
          }'''
        require(text.count(old) == 1, 'Unexpected H5 failure handling')
        text = text.replace(old, '''if (bt_vendor_cbacks && bt_vendor_cbacks->fwcfg_cb)
              bt_vendor_cbacks->fwcfg_cb(BT_VND_OP_RESULT_FAIL);''')
    else:
        return src
    modified = work/src.name
    modified.write_text(text)
    return modified


def test_uart(work):
    # Exercise the same C fragments with mocked operations. Never use a TTY.
    test = work/'uart_test.c'
    test.write_text(r'''#include <assert.h>
#include <string.h>
#include <sys/ioctl.h>
#define ALOGE(...)
#define RTKBT_TRANS_H5 2
#define RTKBT_TRANS_UART 4
static struct { int fd; } vnd_userial;
static int fails, calls, closes;
static int fake_ioctl(int fd, unsigned long request, const int *rts) {
    assert(fd == 23 && request == TIOCMBIS && *rts == TIOCM_RTS);
    ++calls;
    return fails ? -1 : 0;
}
static void fake_close(int fd) { assert(fd == 23); ++closes; }
#define ioctl fake_ioctl
#define close fake_close
static int start(const char *rtkbt_device_node, int rtkbt_transtype) {
''' + CHECK_NODE + SET_RTS + r'''
    return vnd_userial.fd;
}
int main(void) {
    vnd_userial.fd = 23;
    assert(start("", 6) == -1);
    assert(start("/dev/ttyS0", 6) == -1);
    assert(start("/dev/ttyS1", 4) == -1);
    assert(start("/dev/ttyS1", 7) == -1);
    assert(!calls && !closes);
    assert(start("/dev/ttyS1", 6) == 23 && calls == 1 && !closes);
    fails = 1;
    assert(start("/dev/ttyS1", 6) == -1 && vnd_userial.fd == -1 && calls == 2 && closes == 1);
    return 0;
}
''')
    run('/usr/bin/cc', '-Wall', '-Werror', test, '-o', work/'uart_test', extra={'TMPDIR': str(work)})
    run(work/'uart_test')


def command(graph, description):
    pos = graph.find(b'\n description = target '+description)
    end = graph.find(b'\nbuild ', pos)
    require(0 < pos < end, 'Missing retained vendor command')
    script = shlex.split(graph[pos:end].split(b' command = ', 1)[1].decode())[2]
    return shlex.split(script)


def compile_vendor(work, renderer=render):
    # Reuse the Cortex-A53 vendor C ABI and linker settings, never the source
    # lists or local warning policies of those independent modules.
    with mapped(KATI) as graph:
        cc = command(graph, b' C: libbt-sprd_suite ')
        ld = command(graph, b'SharedLib: hdmi_cec.cupid ')
    args = [s for s in cc[cc.index('-c'):cc.index('-MD')] if s not in ('-Werror', '-std=c99')]
    require({'-fPIC', 'aarch64-linux-android', '-mcpu=cortex-a53', '-D__ANDROID_API__=29',
             '-D__ANDROID_VNDK__', '-std=gnu99'} <= set(args), 'Unexpected vendor ABI')
    for folder in (VENDOR/'include', VENDOR/'codec/sbc', VENDOR/'codec/plc', HCI):
        args.append('-I'+str(folder))
    for lib in ('libutils', 'libcutils', 'liblog', 'libc', 'libm', 'libdl'):
        inc = PRODUCT/f'obj/SHARED_LIBRARIES/{lib}.vendor_intermediates/export_includes'
        args.extend(shlex.split(regular(inc).read_text()))
    objs = []
    env = {'TMPDIR': str(work)}
    for group, count in [('src', 15), ('codec', 5)]:
        mk = (VENDOR/group/'Android.mk').read_text()
        sources = re.findall(r'^[ \t]+(?:\./)?([./_a-zA-Z0-9]+\.c)\b', mk, re.M)
        require(len(sources) == count, 'Changed source list')
        for name in sources:
            src = renderer(regular(VENDOR/group/name), work)
            obj = work/(src.stem+'.o')
            require(not obj.exists(), 'Duplicate object')
            run(CC/'clang', *args, src, '-o', obj, extra=env)
            objs.append(obj)
    lib = work/'libbt-vendor.so'
    ld[ld.index('-o')+1] = str(work/'linked.so')
    link = []
    for item in ld[1:]:
        if item.endswith('/HdmiCecHal.o'):
            link.extend(objs)
        elif item.endswith(('/hdmi2x-cec-device.o', '/libhardware.vendor.so',
                            '/libsysutils.vendor.so', '/libc++.vendor.so')):
            continue
        else:
            link.append(item.replace('-Wl,-soname,hdmi_cec.cupid.so', '-Wl,-soname,'+lib.name))
    require({'-Wl,--no-undefined', '-Wl,-soname,'+lib.name, '-shared', *objs} <= set(link)
            and not any('hdmi' in str(s) for s in link), 'Unexpected link command')
    run(CC/'clang++', *link, extra=env)
    run(CC/'llvm-strip', '--strip-unneeded', '-o', lib, work/'linked.so', extra=env)
    info = run('/usr/bin/readelf', '-Whds', lib, capture=True)
    require('AArch64' in info and 'BLUETOOTH_VENDOR_LIB_INTERFACE' in info
            and 'Library soname: [libbt-vendor.so]' in info, 'Missing vendor interface')
    return lib


def main():
    work, output = workspace()
    work = work/'rtk'
    work.mkdir()
    require(fingerprint(VENDOR) == INPUTS and sha(regular(HCI/'bt_vendor_lib.h')) == HEADER,
            'Wrong Realtek sources')
    patches = firmware_patches(VENDOR.parent/'firmware')
    test_uart(work)
    lib = compile_vendor(work)
    json_write(output/'bluetooth-vendor.json', {'source': INPUTS[1], 'vendor_library': sha(lib),
                                                'patch_segments': patches, 'uart_simulations': 6,
                                                'installed': False})
    print('Realtek Plus vendor adapter built. Six simulated UART checks passed.')


if __name__ == '__main__':
    main()
