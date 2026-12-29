"""Exercise the pinned ARM64 H700 radio driver, with peripheral I/O mocked."""
import struct

from check_feedback_kernel import BASE, RAM, Machine
from feedback_review import (BOOT_OFFSET, COMBO2_PREFIX, GENERAL_PREFIX, TOC_BYTES, TOC_OFFSET,
                             digest, parts, read_toc, regular, require)
from rg35xxh_display import fdt_properties

KERNEL = '62c4feb1650f1c311e79ebfe75a979bac89f3da77f1ab6e46ad46a8924fdb6e6'
SOC = '/soc@03000000'
RADIO = SOC+'/bt'
UART = SOC+'/uart@05000400'
PINS = SOC+'/pinctrl@0300b000/uart1@'
RF_PARENT = '/sys/devices/platform/soc/soc@03000000:bt/rfkill/rfkill'
RF_RULE = (RF_PARENT+'* state 0660 root bluetooth\n').encode('ascii')


def bus_id(kernel, props, path):
    """of_device_make_bus_id. Model only DT string properties and dev_set_name."""
    t = Machine(kernel)
    dev, buf = RAM, RAM+0x1000
    nodes = {RAM+0x2000:RADIO, RAM+0x3000:SOC, RAM+0x4000:'/'}
    addresses = {name:addr for addr,name in nodes.items()}
    t.pointer(dev+584, addresses[path])
    for addr, name in nodes.items():
        t.pointer(addr+24, addr+128)
        t.m.mem_write(addr+128, name.encode()+b'\0')
        if name != '/':
            t.pointer(addr+64, addr+0x1000)

    def prop(*_):
        key = nodes[t.get(0)]+'/'+t.string(t.get(1))
        if key in props:
            t.m.mem_write(buf+256, props[key]['data']+b'\0')
            t.ret(buf+256)
        else:
            t.ret(0)

    def set_name(*_):
        fmt = t.string(t.get(1))
        require(t.get(0) == dev and fmt in ('%s', '%s:%s'), 'Unexpected bus ID format')
        name = t.string(t.get(2))
        if fmt == '%s:%s':
            name += ':'+t.string(t.get(3))
        t.m.mem_write(buf, name.encode()+b'\0')
        t.pointer(dev+16, buf)
        t.ret(0)

    def last_slash(*_):
        require(t.get(1) == ord('/'), 'Unexpected pathname separator')
        t.ret(t.get(0)+t.string(t.get(0)).rindex('/'))

    t.hook(0x654408, prop)
    t.hook(0x427fc8, set_name)
    t.hook(0x327b70, last_slash)
    t.put(0, dev)
    t.run(0x65740c)
    return t.string(buf)


def power(kernel):
    t = Machine(kernel)
    events = []
    t.word(RAM+32, 6*32+19)
    t.pointer(RAM+72, RAM+0x1000)

    def rail(_m, addr, *_):
        require(t.get(0) == 1, 'Must not toggle WLAN')
        events.append(('power' if addr == BASE+0x48bc88 else 'chip', t.get(1)))
        t.ret(0)

    def gpio(*_):
        require(t.get(0) == 6*32+19, 'Wrong reset pin')
        t.ret(RAM+0x2000)

    def reset(*_):
        require(t.get(0) == RAM+0x2000, 'Wrong GPIO descriptor')
        events.append(('reset', t.get(1)))
        t.ret(0)

    for offset in (0x428d90,0x428ea0,0x326ea8):
        t.hook(offset, lambda *_: t.ret(0))
    t.hook(0x48bc88, rail)
    t.hook(0x48bc0c, rail)
    t.hook(0x3659d4, gpio)
    t.hook(0x365e54, reset)
    for block in (1,0,0,1,1,0,1):
        previous, = t.read('<I', RAM+56)
        events.clear()
        t.put(0, RAM)
        t.put(1, block)
        t.run(0x48b7c4)
        on = 1-block
        expected = [] if previous == on else [('power',on),('reset',on),('chip',on)]
        require(t.get(0) == 0 and events == expected and t.read('<I', RAM+56) == (on,),
                'Unexpected sunxi-bt power sequence '+repr(events))
    # Exercise the rfkill_alloc call site and its soft/hard initial state.
    def alloc(*_):
        require(t.string(t.get(0)) == 'sunxi-bt' and t.get(2) == 2 and t.get(4) == RAM,
                'Not the built-in Bluetooth rfkill')
        t.ret(RAM+0x3000)

    t.hook(0x8fd5e4, alloc)
    t.put(19, RAM+0x1000)
    t.put(20, RAM)
    t.run(0x48bb38, BASE+0x48bb68)
    require([t.get(i) for i in range(3)] == [RAM+0x3000, 1, 0], 'Incorrect initial rfkill state')


def rts(kernel):
    t = Machine(kernel)
    t.pointer(RAM+16, RAM+0x800)
    for modem in (0,1,2,3):
        t.m.mem_write(RAM+419, bytes([0x20 | modem]))
        t.put(0, RAM)
        # sw_uart_set_mctrl sees the merged DTR and RTS bits after TIOCMBIS.
        t.put(1, 4 | (2 if modem & 1 else 0))
        t.run(0x411b68)
        for addr in (RAM+419,RAM+0x810):
            require(t.read('B', addr) == (0x22 | (modem & 1),), 'Wrong RTS or DTR')


def inspect(prefix):
    data = regular(prefix).read_bytes()
    # Both exact images ship this kernel and DTB. Combo2 changes the grow script.
    prefix_sha = digest(data)
    require(prefix_sha in (GENERAL_PREFIX, COMBO2_PREFIX), 'Unexpected radio boot image')
    kernel = parts(data[BOOT_OFFSET:])['kernel']['data']
    require(digest(kernel) == KERNEL, 'Unrecognized radio kernel')
    toc = data[TOC_OFFSET:TOC_OFFSET+TOC_BYTES]
    entry, = [p for p in read_toc(toc)['items'] if p['name'] == 'dtb']
    _, props = fdt_properties(toc[entry['offset']:entry['offset']+entry['bytes']])
    def value(key):
        return props[key]['data']
    require(value(UART+'/status') == value(RADIO+'/status') == b'okay\0' and
            value(RADIO+'/compatible') == b'allwinner,sunxi-bt\0' and
            struct.unpack('>7I', value(RADIO+'/bt_rst_n'))[1:4] == (6,19,1) and
            value(UART+'/uart1_port') == struct.pack('>I',1) and
            value(UART+'/uart1_type') == struct.pack('>I',4) and
            value(UART+'/pinctrl-0') == value(PINS+'0/phandle') and
            value(UART+'/pinctrl-1') == value(PINS+'1/phandle') and
            value(PINS+'0/allwinner,pins') == value(PINS+'1/allwinner,pins') == b'PG6\0PG7\0PG8\0PG9\0' and
            value(PINS+'0/allwinner,pname') == b'uart1_tx\0uart1_rx\0uart1_rts\0uart1_cts\0' and
            value(PINS+'1/allwinner,function') == b'io_disabled\0', 'Unexpected radio DT')
    platform = '/sys/devices/platform/'+bus_id(kernel, props, SOC)+'/'+bus_id(kernel, props, RADIO)
    require(platform+'/rfkill/rfkill' == RF_PARENT, 'Unexpected rfkill path '+platform)
    power(kernel)
    rts(kernel)
    return dict(kernel_sha256=KERNEL, prefix_sha256=prefix_sha,
                uart='ttyS1', reset='PG19', pins='PG6-PG9',
                power_cases=7, modem_cases=4, rfkill_bus=platform, peripherals_mocked=True)
