"""Execute the exact 0.0.4 HWC, SurfaceFlinger and libui projection code offline.

Only the SHA-pinned builds below have these offsets (matched against their
unstripped symbols). Model fb0 and the composition-engine boundary, never
perform guest syscalls or map a physical display.
"""
import hashlib
import struct

from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import (UC_ARM64_REG_PC as PC, UC_ARM64_REG_SP as SP,
                                 UC_ARM64_REG_TPIDR_EL0 as TP, UC_ARM64_REG_X0 as X0,
                                 UC_ARM64_REG_X30 as LR)

from models import MODEL_METADATA


HWC, SF, UI, RAM, STOP = (0x1000000, 0x2000000, 0x3000000, 0x4000000, 0x5000000)
PROP = 0x6000000
ORIENTATION = b'ro.surface_flinger.primary_display_orientation'
LIBRARIES = (
    (PROP, 'system/lib64/libSurfaceFlingerProp.so',
     '19f00474b67c6a09d2d22e189002af4449632b00b8e3b047ebe821873516645f'),
    (HWC, 'lib64/hw/hwcomposer.cupid.so',
     'f2f616af7c7330d3e11d5fcbd0fab32f8f059e21e706393da0c49ad41b1540e2'),
    (SF, 'system/lib64/libsurfaceflinger.so',
     'e46d83a884ec6c2a42072105679415fd1806fca79484f32c63c217e5eb5b7505'),
    (UI, 'system/lib64/libui.so',
     '71f3f6c42ed78c2196e38b1451c24a143bf76e7001d4d967bb97dcad449597d3'),
)
# Resolve the calls through the PLT to the real ui::Transform functions.
LINKS = {
    SF+0x164360: PROP+0xf510, PROP+0x17400: PROP+0x16578,
    SF+0x1633a0: UI+0x28088, SF+0x1633b0: UI+0x280f0,
    SF+0x162a90: UI+0x28ce8, SF+0x1633c0: UI+0x28470,
    SF+0x163170: UI+0x28440, SF+0x1633d0: UI+0x28288,
    SF+0x162aa0: UI+0x28258, SF+0x1633e0: UI+0x28cd0,
    SF+0x1633f0: UI+0x28bf8, SF+0x163400: UI+0x285c0,
    UI+0x29ce0: UI+0x28288, UI+0x29d10: UI+0x28a88,
}


def check(condition, message):
    if not condition:
        raise ValueError('display projection: ' + message)


class Display:
    def __init__(self, system, vendor):
        self.cpu = cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        for base, name, expected in LIBRARIES:
            data = ((vendor if base == HWC else system)/name).read_bytes()
            check(hashlib.sha256(data).hexdigest() == expected, 'unexpected ' + name)
            # These exact ELFs have matching PT_LOAD file and virtual offsets.
            cpu.mem_map(base, (len(data) + 0xffff) & ~0xffff)
            cpu.mem_write(base, data)
        cpu.mem_map(RAM, 0x10000)
        cpu.hook_add(UC_HOOK_CODE, self.hook)

    def put(self, address, fmt, *values):
        self.cpu.mem_write(address, struct.pack('<'+fmt, *values))

    def get(self, address, fmt):
        return struct.unpack('<'+fmt, self.cpu.mem_read(address, struct.calcsize('<'+fmt)))

    def call(self, entry, *args, end=STOP):
        cpu = self.cpu
        for i, arg in enumerate(args):
            cpu.reg_write(X0+i, arg)
        cpu.reg_write(LR, STOP)
        cpu.reg_write(SP, RAM+0xff00)
        cpu.reg_write(TP, RAM+0x800)
        try:
            cpu.emu_start(entry, end, count=10000)
        except Exception as exc:
            raise RuntimeError(f'projection at {cpu.reg_read(PC):#x}, lr={cpu.reg_read(LR):#x}') from exc
        check(cpu.reg_read(PC) == end, 'function did not return')
        return cpu.reg_read(X0) & 0xffffffff

    def hook(self, cpu, pc, size, context):
        if pc in LINKS:
            cpu.reg_write(PC, LINKS[pc])
            return
        if pc not in (HWC+0x20da0, HWC+0x20db0, HWC+0x20d40, HWC+0x20900,
                      HWC+0x20fc0, HWC+0x20fd0, SF+0x163390, SF+0x163410,
                      PROP+0x177f0, PROP+0x17800, PROP+0x17850, PROP+0x17410):
            return
        args = [cpu.reg_read(X0+i) for i in range(7)]
        value = 0
        if pc == PROP+0x177f0:  # __system_property_find
            check(self.string(args[0]) == ORIENTATION, 'wrong property queried')
            self.found = True
            value = RAM+0x1000 if self.property is not None else 0
        elif pc == PROP+0x17800:  # __system_property_read_callback
            check(args[0] == RAM+0x1000 and args[1] == PROP+0x16d00, 'property callback')
            self.cpu.mem_write(RAM+0x1100, ORIENTATION+b'\0')
            self.cpu.mem_write(RAM+0x1200, self.property+b'\0')
            cpu.reg_write(X0, args[2])
            cpu.reg_write(X0+1, RAM+0x1100)
            cpu.reg_write(X0+2, RAM+0x1200)
            cpu.reg_write(X0+3, 1)
            cpu.reg_write(PC, args[1])
            return
        elif pc == PROP+0x17850:  # strcmp
            a, b = self.string(args[0]), self.string(args[1])
            value = (a > b) - (a < b)
        elif pc == PROP+0x17410:  # model the configstore returning the requested default
            self.fallback = True
            value, = self.get(args[0], 'B')
        elif pc == HWC+0x20da0:
            check(cpu.mem_read(args[0], 18) == b'/dev/graphics/fb0\0' and args[1] == 2, 'open fb0')
            value = -1 if self.fail == 'open' else 7
        elif pc == HWC+0x20db0:
            check(args[:2] == [7, 0x4600], 'FBIOGET_VSCREENINFO')
            self.put(args[2], '40I', *self.fb_var)
            value = -1 if self.fail == 'ioctl' else 0
        elif pc == HWC+0x20d40:
            value = {44: RAM+0x2000, 8: RAM+0x2100}[args[0]]
        elif pc in (HWC+0x20fc0, HWC+0x20fd0):
            value = RAM+0x500
        elif pc == SF+0x163390:
            value = RAM+0x4100  # compositionengine::Output::getState()
        elif pc == SF+0x163410:
            self.result.append((self.get(args[1], '9f'), args[2] & 255,
                                *(self.get(a, '4i') for a in args[3:6]), args[6] & 1))
        cpu.reg_write(X0, value & 0xffffffffffffffff)
        cpu.reg_write(PC, cpu.reg_read(LR))

    def string(self, ptr):
        return bytes(self.cpu.mem_read(ptr, 128)).split(b'\0', 1)[0]

    def parse_orientation(self, value, fallback=False):
        # Execute the orientation block from SurfaceFlinger's constructor.
        self.property = value
        self.found = self.fallback = False
        self.put(SF+0x17f15c, 'I', 0xffffffff)
        self.call(SF+0xcdd74, 0, end=SF+0xcdd8c)
        check(self.found and fallback == self.fallback, 'unanticipated configstore path')
        return self.get(SF+0x17f15c, 'I')[0]

    def hwc(self, bounds, fb_var, fail=None):
        self.cpu.mem_write(RAM, bytes(0x10000))
        disp, client = RAM+0x1000, RAM+0x1800
        self.put(disp+104, 'Q', client)
        check(len(fb_var) == 40 and fb_var[:2] == bounds, 'kernel fb0 dimensions')
        self.fb_var, self.fail = fb_var, fail
        status = self.call(HWC+0x16530, disp)  # initPermanentDisplay
        table, = self.get(disp+64, 'Q')
        if fail:
            check(status == 0xffffffff and table == 0, 'error ignored by HWC')
            return
        cfg, = self.get(table, 'Q')
        active = self.get(cfg, '2i')
        check(status == 0 and active == bounds == self.get(cfg+20, '2i') ==
              self.get(disp+188, '2i'), 'HWC config')
        check(self.get(client+60, '4i') == self.get(client+88, '4f') ==
              (0, 0, *bounds), 'HWC crop or frame')
        return active

    def project(self, bounds, install, logical=None, primary=True, orientation=0):
        self.cpu.mem_write(RAM, bytes(0x10000))
        dev, output, state, rect = RAM+0x3000, RAM+0x4000, RAM+0x4100, RAM+0x4200
        self.put(dev+44, 'IQ', install, output)
        self.put(dev+188, 'B', primary)
        self.put(output, 'Q', RAM+0x4800)
        self.put(state+8, '4i', 0, 0, *bounds)
        self.put(rect, '4i', 0, 0, *(logical or (-1, -1)))
        self.result = []
        self.call(SF+0x89a58, dev, orientation, rect, rect)  # DisplayDevice::setProjection
        check(len(self.result) == 1, 'missing or repeated projection')
        return self.result[0]


def expected_projection(logical, native, rotated):
    matrix = ((0, 1, 0, -1, 0, 0, 480, 0, 1) if rotated else
              (1, 0, 0, 0, 1, 0, 0, 0, 1))
    rect = (0, 0, *logical)
    return matrix, 4 if rotated else 0, rect, rect, (0, 0, *native), 0


def compare_pixels(matrix):
    # Compare pixel centres (twice the value, to retain exact half pixels) to
    # the opposite edge of each row used by the native menu's rotation test.
    a, b, c, d, e, f, tx, ty, scale = map(int, matrix)
    check((c, f, scale) == (0, 0, 1), 'unexpected perspective')
    seen = bytearray(480*640)
    for y in range(480):
        for x in range(640):
            u = a*(2*x+1) + d*(2*y+1) + 2*tx
            v = b*(2*x+1) + e*(2*y+1) + 2*ty
            check(0 < u < 960 and 0 < v < 1280 and u%2 and v%2, 'pixel clipped')
            pixel = v//2 * 480 + u//2
            check(pixel == 480*x + 479-y and not seen[pixel], 'rotation mismatch')
            seen[pixel] = 1
    check(all(seen), 'unpainted native pixels')
    return len(seen)


def check_display(system, vendor, prefix):
    from check_feedback_kernel import prefix_vars
    variables = prefix_vars(prefix)
    target = system/'system/etc/init/roc-model-display.rc'
    rule = target.read_text().strip().splitlines()
    # A read-only property set earlier (even to zero) would block early-init.
    key = b'ro.surface_flinger.primary_display_orientation'
    context = (system/'system/etc/selinux/plat_property_contexts').read_bytes().splitlines()
    check(key + b' u:object_r:exported_default_prop:s0 exact string' in context,
          'unexpected orientation property context or type')
    assignments = []
    for root in (system, vendor):
        for pattern in ('*.prop', '*.rc'):
            for path in root.rglob(pattern):
                if path.is_symlink() or not path.is_file():
                    continue
                for line in path.read_bytes().splitlines():
                    code = line.partition(b'#')[0].strip()
                    if (code.partition(b'=')[0].strip() == key or
                            code.split(None, 2)[:2] == [b'setprop', key]):
                        assignments.append(path)
    check(assignments == [target], 'conflicting primary display orientation assignments')
    check([s.strip() for s in rule if s.strip() and not s.lstrip().startswith('#')] ==
          ['on early-init && property:ro.boot.roc_model=rg28xx',
           'setprop ro.surface_flinger.primary_display_orientation ORIENTATION_90'],
          'expected only the RG28XX initial orientation rule')
    startup = (system/'init.rc').read_text()
    check(startup.index('on early-init\n') < startup.index('on boot\n') <
          startup.index('    class_start core\n'), 'unexpected init trigger order')
    check('    class core animation' in (system/'system/etc/init/surfaceflinger.rc').read_text(),
          'unexpected SurfaceFlinger service class')
    cpu = Display(system, vendor)
    token = rule[-1].split()[-1].encode()
    for value, wanted in ((b'ORIENTATION_0', 0), (token, 1), (b'ORIENTATION_180', 2),
                          (b'ORIENTATION_270', 3), (None, 0), (b'90', 0)):
        check(cpu.parse_orientation(value, value in (None, b'90')) == wanted, 'orientation enum')
    check(len(MODEL_METADATA) == 12 and 'rg28xx' in MODEL_METADATA, 'incomplete model list')
    for name, model in MODEL_METADATA.items():
        logical = tuple(map(int, model['geometry'].split('x')))
        native = tuple(model['native_size'])
        use_rule = name == 'rg28xx'
        install = cpu.parse_orientation(token if use_rule else None, fallback=not use_rule)
        check(model['display_rotation'] == install*90, 'model orientation ' + name)
        bounds = cpu.hwc(native, variables[name])
        expected = expected_projection(logical, native, install)
        for requested in (None, logical):
            result = cpu.project(bounds, install, requested)
            check(result == expected, 'incorrect primary projection ' + name)
    native = (480, 640)
    correct = expected_projection((640, 480), native, True)
    pixels = compare_pixels(cpu.project(native, 1)[0])
    for wrong in [cpu.project(native, 0), cpu.project(native, 3),
                  cpu.project(native, 1, orientation=1), cpu.project(cpu.hwc((640, 480), variables['rg35xxh']), 1)]:
        check(wrong != correct, 'rotation/dimension fault was missed')
    external = (1280, 720)
    check(cpu.project(external, 1, primary=False) == expected_projection(external, external, False),
          'internal installation rotation leaked to external output')
    for failure in ('open', 'ioctl'):
        cpu.hwc(native, variables['rg28xx'], failure)
    return dict(arm64_libraries=len(LIBRARIES), orientation_cases=6,
                primary_projections=2*len(MODEL_METADATA),
                portrait_pixels=pixels, external_projections=1, negative_cases=6,
                fb0_simulated=True, kernel_fb_vars=len(variables), hardware_verified=False)
