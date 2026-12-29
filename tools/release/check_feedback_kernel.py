"""Run the pinned H700 kernel's boot option, LCD and fbdev code in memory.

Offsets refer to the SHA-locked 0.0.4 ARM64 Image (kallsyms). No real kernel
or peripheral is started. The display manager, OF getters, memory allocation,
registration, sync and boot logo are modeled. Stop before DMA or layer commit.
"""
import hashlib
import json
import struct

import unicorn as uc
from unicorn import arm64_const as arm

from check_feedback_panel import PINS
from models import MODEL_METADATA, MODEL_PROFILE, PROPERTIES
from package_h700_five_panel_test20 import require
from rg35xxh_display import fdt_properties

BASE = 0x4000000
RAM = 0x6000000
LCD_PRIVATE = RAM + 0x8000
STACK = RAM + 0xf0000
STOP = RAM + 0xff000


class Machine:
    """Isolated ARM64 kernel Image, including zeroed BSS and a private heap."""

    def __init__(self, kernel):
        self.m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        self.m.mem_map(BASE, 0x1400000)
        self.m.mem_write(BASE, kernel)
        self.m.mem_map(RAM, 0x100000)

    def word(self, addr, val):
        self.m.mem_write(addr, struct.pack('<I', val))

    def pointer(self, addr, val):
        self.m.mem_write(addr, struct.pack('<Q', val))

    def read(self, fmt, addr):
        return struct.unpack(fmt, self.m.mem_read(addr, struct.calcsize(fmt)))

    def string(self, addr):
        return bytes(self.m.mem_read(addr, 64)).split(b'\0', 1)[0].decode('ascii')

    def get(self, n):
        return self.m.reg_read(arm.UC_ARM64_REG_X0 + n)

    def put(self, n, value):
        self.m.reg_write(arm.UC_ARM64_REG_X0 + n, value)

    def hook(self, offset, f):
        return self.m.hook_add(uc.UC_HOOK_CODE, f, begin=BASE + offset, end=BASE + offset)

    def ret(self, value):
        self.put(0, value & 0xffffffffffffffff)
        self.m.reg_write(arm.UC_ARM64_REG_PC, self.m.reg_read(arm.UC_ARM64_REG_LR))

    def run(self, offset, stop=STOP):
        self.m.reg_write(arm.UC_ARM64_REG_SP, STACK)
        self.m.reg_write(arm.UC_ARM64_REG_FP, STACK)
        self.m.reg_write(arm.UC_ARM64_REG_LR, STOP)
        try:
            self.m.emu_start(BASE + offset, stop, count=500000, timeout=2000000)
        except uc.UcError as exc:
            raise ValueError(f'Kernel fixture fault at {self.m.reg_read(arm.UC_ARM64_REG_PC) - BASE:#x}, '
                             f'LR {self.m.reg_read(arm.UC_ARM64_REG_LR) - BASE:#x}') from exc
        require(self.m.reg_read(arm.UC_ARM64_REG_PC) == stop, 'Kernel fixture did not reach stop')


def kernel_options(kernel, command):
    """Execute parse_args and the selected __setup callbacks, no Linux boot."""
    t = Machine(kernel)
    # Only the __setup pointer table needs R_AARCH64_RELATIVE for these calls.
    virtual = 0xffffff8008080000
    start, end = 0xd08230, 0xd08db8
    for dest, typ, addend in struct.iter_unpack('<3Q', kernel[0xd38568:0xebe880]):
        offset = dest - virtual
        if start <= offset < end:
            require(typ == 1027 and 0 <= addend - virtual < len(kernel), 'Kernel option relocation')
            t.pointer(BASE + offset, BASE + addend - virtual)
    require(all(t.read('<Q', BASE + i)[0] for i in range(start, end, 24)), 'Empty __setup name')
    events = []

    def interest(m, address, size, unused):
        # Skip unrelated handlers (e.g. clock/console drivers). Keep the full
        # buffer to exercise ordering and the actual tokenizer.
        if t.string(t.get(0)) not in ('selinux', 'enforcing'):
            t.ret(0)

    def note(m, address, size, unused):
        key = 'selinux' if address == BASE + 0xcd68c0 else 'enforcing'
        events.append(key + '=' + t.string(t.get(0)))

    t.hook(0xcc05d0, interest)
    t.hook(0xcd68c0, note)
    t.hook(0xcd6854, note)
    require(len(command) < 2048 and '\0' not in command, 'ARM64 command line capacity')
    t.m.mem_write(RAM, b'Booting kernel\0')
    t.m.mem_write(RAM + 0x1000, command.encode('ascii') + b'\0')
    for i, value in enumerate((RAM, RAM + 0x1000, 0, 0, -1, -1, 0, BASE + 0xcc05d0)):
        t.put(i, value)
    t.run(0x4022c)
    require(t.get(0) == 0, 'Kernel option parser returned an error')
    return events, t.read('<I', BASE + 0xf9d900)[0], t.read('<I', BASE + 0x112caec)[0]


def lcd_init(t, dev, lcd):
    """Execute disp_lcd_init up to the backlight stage, OF calls in memory."""
    node, name, private = RAM + 0x6000, RAM + 0x7000, LCD_PRIVATE
    t.pointer(dev + 208, private)
    reads = []

    def of(m, address, size, unused):
        offset = address - BASE
        if offset == 0x655998:
            require(t.string(t.get(2)) == 'allwinner,sunxi-lcd0', 'Unexpected LCD compatible')
            t.ret(node)
        elif offset == 0x6546fc:
            key = t.string(t.get(1))
            require(t.get(0) == node and t.get(3) == 1, 'LCD property read')
            reads.append(key)
            if key in lcd:
                t.word(t.get(2), lcd[key])
                t.ret(1)
            else:
                t.ret(-22)
        elif offset == 0x6551fc:
            if t.string(t.get(1)) == 'lcd_driver_name':
                m.mem_write(name, b'rg34xxsp_v1\0')
                t.pointer(t.get(2), name)
                t.ret(0)
            else:
                t.ret(-22)
        else:
            t.ret(-22 if offset == 0x368518 else 0)

    hooks = [t.hook(offset, of) for offset in (0x655998, 0x6546fc, 0x6551fc, 0x368518,
                                               0x69058, 0x38249c, 0xda2b0)]
    t.put(0, dev)
    t.run(0x38400c, BASE + 0x384df4)
    for h in hooks:
        t.m.hook_del(h)
    require(set(('lcd_used', 'lcd_x', 'lcd_y', 'lcd_dclk_freq', 'lcd_ht', 'lcd_vt')) <= set(reads),
            'Incomplete LCD parsing')
    timing = t.read('<12I', dev + 80)
    expected = (lcd['lcd_dclk_freq'] * 1000, 0, lcd['lcd_x'], lcd['lcd_y'])
    for key, dimension in (('h', lcd['lcd_x']), ('v', lcd['lcd_y'])):
        total, back, sync = (lcd['lcd_' + key + p] for p in ('t', 'bp', 'spw'))
        expected += (total, back - sync, total - back - dimension, sync)
    require(timing == expected, 'Kernel failed to apply LCD timings')
    return timing


def framebuffer(kernel, display, lcd, reported=None):
    """Run the fb0 cells of disp_probe, then fb_init up to hardware use."""
    t = Machine(kernel)
    dev, mgr, info, pdev, node = (RAM + n * 0x1000 for n in range(1, 6))
    drv = BASE + 0x11355f8
    reads, calls = [], []

    def property_u32(m, address, size, unused):
        key = t.string(t.get(1))
        reads.append(key)
        require(t.get(0) == node and t.get(3) == 1, 'Unexpected OF property request')
        if key in display:
            t.word(t.get(2), display[key])
            t.ret(1)
        else:
            t.ret(-22)

    get_cells = t.hook(0x6546fc, property_u32)
    t.put(19, BASE + 0x1135000)
    t.put(21, node)
    t.run(0x377f58, BASE + 0x3780e4)
    fb = tuple(t.read('<I', drv + off)[0] for off in (460, 468, 476, 484))
    t.m.hook_del(get_cells)
    require(reads == ['fb0_buffer_num', 'fb0_format', 'fb0_width', 'fb0_height']
            and fb == (2, 0, display['fb0_width'], display['fb0_height']),
            'Kernel interpreted different framebuffer parameters')
    for off, key in ((312, 'disp_init_enable'), (316, 'disp_mode'),
                     (320, 'screen0_output_type'), (352, 'screen0_output_mode')):
        t.word(drv + off, display[key])

    timing = lcd_init(t, dev, lcd)
    if reported != 'unavailable':
        t.pointer(drv + 496, mgr)
        t.pointer(mgr + 48, dev)
        t.pointer(dev + 304, BASE + 0x383600)
        t.pointer(dev + 328, BASE + 0x383658)
        if reported:
            t.word(dev + 88, reported[0])
            t.word(dev + 92, reported[1])

    # Board registration and allocation, with one LCD and no boot logo.
    responses = {
        0x3833c8: 1, 0x38249c: 0, 0x374a88: 0, 0x606a4: 0, 0x37affc: 0,
        0x371888: info, 0x3713ec: 0, 0x3886f8: mgr if reported != 'unavailable' else 0,
        0x3824a8: 0, 0x382518: 0, 0x37cfcc: 0, 0x37bdb0: 0,
    }

    def boundary(m, address, size, unused):
        offset = address - BASE
        calls.append(offset)
        if offset in (0x327480, 0x327180):
            dest, val, n = (t.get(i) for i in range(3))
            require(n <= 0x10000, 'Kernel memory helper length')
            data = bytes([val & 255]) * n if offset == 0x327480 else bytes(m.mem_read(val, n))
            if n:
                m.mem_write(dest, data)
            t.ret(dest)
        else:
            t.ret(responses[offset])

    for offset in (*responses, 0x327480, 0x327180):
        t.hook(offset, boundary)
    t.put(0, pdev)
    t.run(0x37e4a0, BASE + 0x37dce4)
    fp = t.m.reg_read(arm.UC_ARM64_REG_FP)
    require(calls.count(0x371888) == 1 and calls.count(0x37bdb0) == 1
            and calls.count(0x3886f8) >= 2, 'Missing LCD manager or fb allocation')
    return dict(timing=timing, var=t.read('<40I', info + 96), smem=t.read('<I', info + 280)[0],
                stride=t.read('<I', info + 304)[0], screen=t.read('<2I', fp + 384),
                planes=t.read('<6I', fp + 424), crop=t.read('<2Q', fp + 504))


def display_inputs(props):
    """Collect actual final scalar properties used by the in-memory OF getters."""
    disp = '/soc@03000000/disp@01000000/'
    panel = '/soc@03000000/lcd0@01c0c000/'
    fields = ('disp_init_enable', 'disp_mode', 'screen0_output_type',
              'screen0_output_mode', 'fb0_format', 'fb0_width', 'fb0_height')
    display = {key: int.from_bytes(props[disp + key]['data'], 'big') for key in fields}
    require(all(len(props[disp + key]['data']) == 4 for key in fields)
            and disp + 'fb0_buffer_num' not in props
            and [display[name] for name in fields[:5]] == [1, 0, 1, 0, 0],
            'Unexpected display configuration or buffer override')
    require(props[panel + 'compatible']['data'] == b'allwinner,sunxi-lcd0\0'
            and props[panel + 'status']['data'] == b'okay\0'
            and props[panel + 'lcd_driver_name']['data'] == b'rg34xxsp_v1\0',
            'Unexpected LCD binding')
    lcd = {key[len(panel):]: int.from_bytes(val['data'], 'big') for key, val in props.items()
           if key.startswith(panel) and len(val['data']) == 4}
    require(lcd['lcd_used'] == 1 and lcd['lcd_if'] == lcd['lcd_hv_if'] == 0, 'Unexpected panel mode')
    return dict(display=display, lcd=lcd)


def validate_state(state, frame, screen, timing=True):
    w, h = frame
    var, hw = state['var'], state['timing']
    require(var[:7] == (w, h, w, 2*h, 0, 0, 32)
            and var[8:20] == (16, 8, 0, 8, 8, 0, 0, 8, 0, 24, 8, 0)
            and state['stride'] == 4*w and 8*w*h <= state['smem'] == 0x708000,
            'Unexpected fb0 format, geometry, stride or memory size')
    require(state['screen'] == screen and state['planes'] == frame*3
            and state['crop'] == (w << 32, h << 32), 'Unexpected output, planes or 32.32 crop')
    if timing:
        require(var[25:32] == (10**9 // hw[0], hw[5], hw[6], hw[9], hw[10], hw[7], hw[11]),
                'Unexpected pixel period, margins or sync widths')


def check_state(kernel, name, display, lcd):
    native = tuple(MODEL_METADATA[name]['native_size'])
    require((lcd['lcd_x'], lcd['lcd_y']) == native
            and (display['fb0_width'], display['fb0_height']) ==
            (native if name == 'rg28xx' else (0, 0)), 'Model and fb0 inputs differ')
    state = framebuffer(kernel, display, lcd)
    validate_state(state, native, native)
    return state


def tcon_registers(kernel, lcd, previous=None):
    """Exercise this Image's TCON0 RGB timing writes against ordinary RAM."""
    t = Machine(kernel)
    top, regs, result = RAM + 0x20000, RAM + 0x21000, RAM + 0x23000
    if previous is not None:
        t.m.mem_write(regs, previous)
    timing = lcd_init(t, RAM + 0x1000, lcd)
    # The LCD driver's private panel_info begins 240 bytes into lcd_private.
    for entry, args in ((0x3b7178, (0, top)), (0x3b75bc, (0, regs)),
                        (0x3b8db4, (0, LCD_PRIVATE + 240)),   # tcon0_cfg
                        (0x3b745c, (0, 0, result))):          # tcon_get_timing
        for i, value in enumerate(args):
            t.put(i, value)
        t.run(entry)
        require(t.get(0) == 0, f'TCON fixture failed at {entry:#x}')

    x, y = lcd['lcd_x'] - 1, lcd['lcd_y'] - 1
    basic = ((x << 16) | y,
             ((lcd['lcd_ht'] - 1) << 16) | (lcd['lcd_hbp'] - 1),
             ((lcd['lcd_vt'] * 2) << 16) | (lcd['lcd_vbp'] - 1),
             ((lcd['lcd_hspw'] - 1) << 16) | (lcd['lcd_vspw'] - 1))
    require(t.read('<4I', regs + 0x48) == basic, 'TCON active area or porches changed')
    # The getter returns raw (size - 1) for active axes but decoded porches.
    require(t.read('<10I', result + 16) == (x, y) + timing[4:], 'TCON timing readback')
    phase = {0: 0, 1: 0x20, 2: 0x04}[lcd['lcd_hv_clk_phase']]
    require((t.read('<I', regs + 0x88)[0] >> 24) & 0x77 ==
            phase | lcd['lcd_hv_sync_polarity'], 'TCON polarity or phase changed')
    # Disabled FRM may retain old dither seeds. Only its enable bit matters here.
    require(t.read('<I', regs + 0x10)[0] >> 31 == lcd['lcd_frm'], 'TCON FRM enable')
    return bytes(t.m.mem_read(regs, 0x1000))


def check_kernel_handoffs(kernel, receipt):
    require(hashlib.sha256(kernel).hexdigest() == PINS['kernel'][0], 'Kernel Image changed')
    proof = json.loads(receipt.read_bytes())
    require(proof['passed'] and proof['inputs']['boot_components']['kernel']['sha256'] ==
            PINS['kernel'][0] and len(proof['cases']) == 30, 'Wrong handoff inputs')
    frames, lengths, body = {}, [], None
    panels = {}
    for case in proof['cases']:
        final, name = case['final_DTB'], case['model']
        cmd = final['bootargs']
        lengths.append(len(cmd))
        require(kernel_options(kernel, cmd) == (['selinux=0', 'selinux=1', 'enforcing=1'], 1, 1)
                and cmd.split()[-1] == 'androidboot.selinux=enforcing',
                'Kernel options lost, truncated or out of order')
        if case['mode'] != 'controladdr':
            continue
        display, lcd = final['display'], final['lcd']
        require(all(lcd[k] == v for k, v in final['panel'].items()), 'Mismatched panel data')
        require(panels.setdefault(name, lcd) == lcd, 'Inconsistent model LCD properties')
        state = check_state(kernel, name, display, lcd)
        key = (name, case['slide'], case['route'])
        require(key not in frames and state == next((s for k, s in frames.items()
                if k[0] == name), state), 'Duplicate route or inconsistent kernel geometry')
        frames[key] = state
        if name == 'rg28xx':
            body = display, lcd
    expected = {(m, s, r) for m in MODEL_METADATA for s in (0, 0x1000000) for r in
                (('selector', 'start_once', 'start_saved') if m == 'rg28xx' else ('selector',))}
    require(set(frames) == expected, 'Incomplete kernel coverage')
    # Repeat from an opposing orientation, using only simulated register contents.
    cold = {name: tcon_registers(kernel, lcd) for name, lcd in panels.items()}
    for name, panel in panels.items():
        previous = cold['rg35xxh' if name == 'rg28xx' else 'rg28xx']
        tcon_registers(kernel, panel, previous)
    # Preserve the distinction between the source buffer and output scanout.
    # One zero cell makes the real kernel derive BOTH axes from the device.
    display, lcd = body
    controls = []
    for dims in ((0, 0), (0, 640), (480, 0), (480, 640)):
        changed = dict(display, fb0_width=dims[0], fb0_height=dims[1])
        for response in (None, (640, 480), 'unavailable'):
            state = framebuffer(kernel, changed, lcd, response)
            screen = (800, 480) if response == 'unavailable' else (response or (480, 640))
            frame = dims if all(dims) else screen
            validate_state(state, frame, screen, timing=response is None)
            controls.append(dict(cells=dims, lcd=response or 'parsed', framebuffer=frame,
                                 stride=state['stride'], destination=screen))
    return dict(command_lines=len(lengths), byte_range=[min(lengths), max(lengths)],
                setup_callbacks_verified=True, framebuffer_cases=len(frames),
                timing_register_cases=2 * len(cold),
                rg28xx_tcon_basic=struct.unpack_from('<4I', cold['rg28xx'], 0x48),
                rg28xx=frames['rg28xx', 0, 'selector'], comparisons=controls,
                hardware_verified=False)


def model_vars(kernel, dtb, timings):
    """Re-evaluate all profiles from an extracted, normalized candidate prefix.

    The packaging test additionally uses the real U-Boot handoffs. For gzip
    review use their separately checked model matrix and a pinned prefix.
    """
    require(hashlib.sha256(kernel).hexdigest() == PINS['kernel'][0], 'Wrong kernel Image')
    prepared = display_inputs(fdt_properties(dtb)[1])
    require(prepared['display']['fb0_width'] == prepared['display']['fb0_height'] == 0,
            'Changed base display properties')
    results = {}
    for name, profile in MODEL_PROFILE.items():
        lcd = dict(prepared['lcd'], **dict(zip(PROPERTIES, timings[profile])))
        display = dict(prepared['display'])
        if name == 'rg28xx':
            display.update(fb0_width=480, fb0_height=640)
        results[name] = check_state(kernel, name, display, lcd)['var']
    require(set(results) == set(MODEL_METADATA), 'Missing fb0 inputs for HWC')
    return results


def prefix_vars(prefix):
    from package_h700_five_panel_test20 import MATRIX, parts, read_toc, regular
    from rg35xxh_display import BOOT_OFFSET, BOOT_BYTES, TOC_OFFSET, TOC_BYTES
    with regular(prefix).open('rb') as f:
        f.seek(TOC_OFFSET)
        toc = f.read(TOC_BYTES)
        f.seek(BOOT_OFFSET)
        boot = parts(f.read(BOOT_BYTES))
    cell = next(p for p in read_toc(toc)['items'] if p['name'] == 'dtb')
    dtb = toc[cell['offset']:cell['offset'] + cell['bytes']]
    return model_vars(boot['kernel']['data'], dtb, MATRIX)
