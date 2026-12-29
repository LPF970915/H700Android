"""Build and exercise the H700 Realtek UART adapter in a private work dir."""
from pathlib import Path

import feedback_bt_vendor as bsp
from feedback_android import run
from feedback_review import json_write, regular, require, sha, workspace

CONFIG = Path(__file__).resolve().with_name('feedback_bt')


def fragment(name):
    src = regular(CONFIG/('h700_'+name+'.inc'))
    require(b'\r' not in src.read_bytes(), 'C fragment must use LF')
    return src.read_text()


def replace(text, start, stop, value):
    require(text.count(start) == 1, 'Vendor anchor changed: '+start)
    left = text.index(start)
    right = text.index(stop, left+len(start))
    return text[:left]+value+'\n'+text[right:]


def serial(text):
    # Delay creating H5 threads until both TTY and socket descriptors exist.
    text = text.replace('    char value[100];\n    snprintf(vnd_userial.port_name,',
                        '    snprintf(vnd_userial.port_name,')
    point = '            bt_device_node);\n'
    require(text.count(point) == 1, 'UART name changed')
    text = text.replace(point, point+'}\n\nstatic void roc_start_protocol(void) {\n    char value[100];\n')
    text = text.replace('open(vnd_userial.port_name, O_RDWR)',
                        'open(vnd_userial.port_name, O_RDWR | O_CLOEXEC | O_NOCTTY | O_NOFOLLOW)')
    first = '    tcgetattr(vnd_userial.fd, &vnd_userial.termios);'
    text = text.replace(first, '''    if (tcgetattr(vnd_userial.fd, &vnd_userial.termios) < 0) {
        close(vnd_userial.fd);
        vnd_userial.fd = -1;
        return -1;
    }''')
    # Apply raw mode, flow control and speed atomically before asserting RTS.
    text = replace(text, '    tcsetattr(vnd_userial.fd, TCSANOW, &vnd_userial.termios);\n'
                   '    tcflush(vnd_userial.fd, TCIOFLUSH);\n\n', '    int rts = TIOCM_RTS;', '''
    if (cfsetospeed(&vnd_userial.termios, baud) < 0 ||
        cfsetispeed(&vnd_userial.termios, baud) < 0 ||
        tcsetattr(vnd_userial.fd, TCSANOW, &vnd_userial.termios) < 0 ||
        tcflush(vnd_userial.fd, TCIOFLUSH) < 0) {
        close(vnd_userial.fd);
        vnd_userial.fd = -1;
        return -1;
    }''')
    point = '    userial_socket_close();\n'
    tail = text.index(point)+len(point)
    end = text.index('    ALOGD( "%s finish", __func__);', tail)
    cleanup = text[tail:end].replace('    vnd_userial.fd = -1;\n', '')
    cleanup += '''    RtbQueueFree(vnd_userial.data_order);
    RtbQueueFree(vnd_userial.recv_data);
    RtbQueueFree(vnd_userial.send_data);
#ifdef CONFIG_SCO_OVER_HCI
    RtbQueueFree(sco_cb.recv_sco_data);
    RtbQueueFree(sco_cb.send_sco_data);
    pthread_mutex_destroy(&sco_cb.sco_recv_mutex);
    pthread_cond_destroy(&sco_cb.sco_recv_cond);
    pthread_mutex_destroy(&sco_cb.sco_send_mutex);
#endif
'''
    text = text[:tail]+'    vnd_userial.fd = -1;\n    roc_stop_protocol();\n'+text[end:]
    text = text.replace('void userial_vendor_close(void)\n{',
                        'static void roc_stop_protocol(void) {\n'+cleanup+'}\n\nvoid userial_vendor_close(void)\n{')
    return replace(text, 'int userial_socket_open()\n{', 'int userial_vendor_usb_ioctl(', fragment('socket'))


def control(text):
    # This kernel has sunxi-bt rfkill but no /proc/bluetooth/sleep driver.
    # Leave wake signalling to the BSP. Do not advertise a fabricated wakeup.
    text = text.replace('        ALOGE("bt_wake_up_host_mode_set(1)");\n', '')
    for v in (0, 1):
        text = text.replace(f'        bt_wake_up_host_mode_set({v});\n', '')
    point = 'static int op(bt_vendor_opcode_t opcode, void *param)\n{'
    text = text.replace(point+'\n    static int roc_power_ready = 0;',
                        'extern void roc_abort_open(void);\n'+fragment('power')+'\n'+point)
    text = replace(text, '        case BT_VND_OP_POWER_CTRL:', '        case BT_VND_OP_FW_CFG:',
                   '''        case BT_VND_OP_POWER_CTRL:
            return param ? roc_power(*(int *)param) : -1;
''')
    text = replace(text, '        case BT_VND_OP_USERIAL_OPEN:', '        case BT_VND_OP_LPM_SET_MODE:',
                   '''        case BT_VND_OP_USERIAL_OPEN:
            return roc_open_h5((int *)param);
        case BT_VND_OP_USERIAL_CLOSE:
            roc_close_h5();
            return 0;
        case BT_VND_OP_GET_LPM_IDLE_TIMEOUT:
            if (!param) return -1;
            *(uint32_t *)param = 1000;
            return 0;
''')
    require('bt_wake_up_host_mode_set(' not in text and 'roc_power(int state)' in text
            and 'userial_vendor_usb_open()' not in text, 'Unexpected transport')
    return text


def render(src, work):
    rendered = bsp.render(src, work)
    text = rendered.read_text().replace('Plus Bluetooth UART', 'H700 Bluetooth UART')
    if src.name == 'upio.c':
        text = replace(text, 'static int rfkill_id = -1;', '/**********', '')
        text = replace(text, 'static int is_emulator_context(void)', '#if (BT_WAKE_VIA_PROC == TRUE)', '')
        text = replace(text, 'int upio_set_bluetooth_power(int on)', '/**********', fragment('rfkill'))
        require('rfkill_state_path' not in text and 'init_rfkill' not in text, 'Stale rfkill path')
    elif src.name == 'userial_vendor.c':
        text = serial(text)
    elif src.name == 'bt_vendor_rtk.c':
        text = control(text)
    elif src.name == 'hci_h5.c':
        point = '    RtbQueueFree(rtk_h5.unrel);'
        require(text.count(point) == 1, 'H5 queue changed')
        text = text.replace(point, point+'\n    RtbQueueFree(rtk_h5.recv_data);')
    elif src.name != 'hardware_uart.c':
        return rendered
    changed = work/src.name
    changed.write_text(text)
    return changed


def host_tests(work):
    bsp.test_uart(work)
    for name in ('power', 'socket'):
        binary = work/('test_'+name)
        run('/usr/bin/cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-pthread',
            CONFIG/('test_'+name+'.c'), '-o', binary, extra={'TMPDIR': str(work)})
        run(binary, work)


def main():
    work, output = workspace()
    work = work/'rtk'
    work.mkdir()
    require(bsp.fingerprint(bsp.VENDOR) == bsp.INPUTS and
            sha(regular(bsp.HCI/'bt_vendor_lib.h')) == bsp.HEADER, 'Wrong Realtek sources')
    patches = bsp.firmware_patches(bsp.VENDOR.parent/'firmware')
    host_tests(work)
    lib = bsp.compile_vendor(work, render)
    json_write(output/'bluetooth-radio.json', {
        'source': bsp.INPUTS[1], 'vendor_library': sha(lib), 'patch_segments': patches,
        'uart_simulations': 6, 'power_and_socket_tests': True, 'installed': False,
    })
    print('H700 H5 vendor library built. Power, socket and UART host fixtures passed.')


if __name__ == '__main__':
    main()
