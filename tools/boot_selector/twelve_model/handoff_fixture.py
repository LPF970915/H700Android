"""Bounded U-Boot parser, libfdt and final handoff emulation fixtures.

Derived from the reviewed probe.py, real_fdt_probe.py and audit.py fixtures.
See docs/H700_STAGE1_RECOVERY_20261229.md for the original source identities.
The caller supplies all boot payloads. No historical CLI or path lookup is used.
"""
from collections import Counter
import hashlib
import struct
import time

BASE = 0x4a000000
RELOC_START, RELOC_END = 0xe6450, 0xfdaa0
RELOC_SHA = 'e19623a7c601d7501d5edb167554c3c611d5871d939294d3f7c389d4fb8d3c7d'
FUNC = {'run_command': 0x12a98, 'simple_run': 0x10d74,
        'process_macros': 0x10c4c, 'parse_line': 0x10bfc,
        'cmd_process': 0x130ec, 'find_cmd': 0x12c30, 'do_run': 0x12b00,
        'cmd_usage': 0x12c4c}
MODELED = {'env_get': 0xe8f8, 'printf': 0x6a7bc, 'puts': 0x110fa,
           'putc': 0x11074}
ARENA, STACK, RETURN, GD = 0x46000000, 0x42000000, 0x41000000, 0x44000000


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def cstring(blob, address):
    start = address - BASE
    require(0 <= start < len(blob), 'Command table string pointer bounds')
    return blob[start:blob.index(0, start)].decode('ascii')


def command_table(blob):
    begin, end = struct.unpack_from('<II', blob, 0x12c40)
    require((begin, end) == (BASE + 0xe5b2c, BASE + 0xe62d4), 'Actual table literals')
    result = {}
    for address in range(begin, end, 28):
        words = struct.unpack_from('<7I', blob, address - BASE)
        name = cstring(blob, words[0])
        require(name not in result, 'Unique command table names')
        result[name] = {'offset': address - BASE, 'maxargs': words[1],
                        'repeatable': words[2], 'handler': words[3] - BASE,
                        'raw_words': list(words)}
    require(result['run']['handler'] == 0x12b01, 'Actual do_run table entry')
    require(result['sunxi_flash']['maxargs'] == 6, 'Actual sunxi_flash maxargs')
    return result


def relocate(blob, slide):
    table = blob[RELOC_START:RELOC_END]
    require(digest(table) == RELOC_SHA and len(table) == 11978 * 8,
            'Original complete relocation table SHA/count')
    result = bytearray(blob)
    last = -1
    for target, kind in struct.iter_unpack('<II', table):
        off = target - BASE
        require(kind == 23 and off % 4 == 0 and 0 <= off < len(blob) - 3 and off > last,
                'Ordered unique R_ARM_RELATIVE targets')
        require(not RELOC_START <= off < RELOC_END, 'Relocation table unchanged')
        value = struct.unpack_from('<I', blob, off)[0]
        struct.pack_into('<I', result, off, value + slide)
        last = off
    return bytes(result)


class Execution:
    instruction_budget = 3_000_000
    def __init__(self, blob, table, env, slide=0, fail_leaf=None):
        import unicorn as uc
        from unicorn import arm_const as a
        self.ucmod, self.a = uc, a
        self.uc = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_LITTLE_ENDIAN)
        self.base = BASE + slide
        self.uc.mem_map(self.base, 0x100000)
        self.uc.mem_write(self.base, relocate(blob, slide))
        for start, size in ((ARENA, 0x100000), (STACK, 0x100000), (RETURN, 0x1000), (GD, 0x1000)):
            self.uc.mem_map(start, size)
        self.uc.mem_write(RETURN, bytes.fromhex('00be'))
        self.env = dict(env)
        self.arena_next = ARENA
        self.env_pointers = {k: self.allocate(v) for k, v in self.env.items()}
        self.fail_leaf = fail_leaf
        self.leaves, self.processed, self.env_reads, self.console = [], [], [], []
        self.entries = Counter()
        self.table = table
        self.returned = False
        self.invalid_memory = []
        self.initial_regs = {getattr(a, 'UC_ARM_REG_R' + str(i)): 0x70000000 + i * 0x1111
                             for i in range(4, 12)}
        self.initial_regs[a.UC_ARM_REG_R9] = GD
        self.sp = STACK + 0xfff00
        for name, off in FUNC.items():
            self.uc.hook_add(uc.UC_HOOK_CODE, self.on_entry, name,
                             begin=self.base + off, end=self.base + off)
        for name, off in MODELED.items():
            self.uc.hook_add(uc.UC_HOOK_CODE, self.on_api, name,
                             begin=self.base + off, end=self.base + off)
        for name in ('sunxi_flash', 'fdt', 'bootm', 'setenv'):
            off = table[name]['handler'] & ~1
            self.uc.hook_add(uc.UC_HOOK_CODE, self.on_leaf, name,
                             begin=self.base + off, end=self.base + off)
        self.uc.hook_add(uc.UC_HOOK_CODE, self.on_return, begin=RETURN, end=RETURN)
        self.uc.hook_add(uc.UC_HOOK_MEM_INVALID, self.on_invalid)

    def allocate(self, value):
        value = value.encode('ascii') + b'\0'
        ptr = self.arena_next
        self.arena_next += (len(value) + 3) & ~3
        require(self.arena_next < ARENA + 0x100000, 'Bounded env arena')
        self.uc.mem_write(ptr, value)
        return ptr

    def read(self, address, maximum=4096):
        result = bytearray()
        for i in range(maximum):
            n = self.uc.mem_read(address + i, 1)[0]
            if n == 0:
                return result.decode('ascii')
            result.append(n)
        raise AssertionError('Bounded API string missing terminator')

    def argv(self, count, pointer):
        require(0 <= count <= 100, 'Actual argc bound')
        return [self.read(struct.unpack('<I', self.uc.mem_read(pointer + i * 4, 4))[0])
                for i in range(count)]

    def ret(self, value):
        self.uc.reg_write(self.a.UC_ARM_REG_R0, value & 0xffffffff)
        self.uc.reg_write(self.a.UC_ARM_REG_PC, self.uc.reg_read(self.a.UC_ARM_REG_LR))

    def on_entry(self, uc, address, size, name):
        self.entries[name] += 1
        if name == 'cmd_process':
            argc = uc.reg_read(self.a.UC_ARM_REG_R1)
            argv = self.argv(argc, uc.reg_read(self.a.UC_ARM_REG_R2))
            self.processed.append({'argc': argc, 'argv': argv})

    def on_api(self, uc, address, size, name):
        if name == 'env_get':
            key = self.read(uc.reg_read(self.a.UC_ARM_REG_R0))
            self.env_reads.append(key)
            self.ret(self.env_pointers.get(key, 0))
        else:
            if name != 'putc':
                self.console.append({'api': name, 'format': self.read(uc.reg_read(self.a.UC_ARM_REG_R0))})
            else:
                self.console.append({'api': name, 'char': uc.reg_read(self.a.UC_ARM_REG_R0)})
            self.ret(0)

    def on_leaf(self, uc, address, size, name):
        argc = uc.reg_read(self.a.UC_ARM_REG_R2)
        argv = self.argv(argc, uc.reg_read(self.a.UC_ARM_REG_R3))
        require(argv[0] == name, 'Actual command handler matches argv')
        require(uc.reg_read(self.a.UC_ARM_REG_R0) == self.base + self.table[name]['offset'],
                'Actual cmdtp points into relocated table')
        index = len(self.leaves)
        result = 1 if index == self.fail_leaf else 0
        self.leaves.append({'index': index, 'command': name, 'argc': argc,
                            'argv': argv, 'result': result})
        if name == 'setenv' and result == 0:
            require(argc >= 2, 'Modeled setenv syntax')
            key = argv[1]
            if argc == 2:
                self.env.pop(key, None)
                self.env_pointers.pop(key, None)
            else:
                value = ' '.join(argv[2:])
                self.env[key] = value
                self.env_pointers[key] = self.allocate(value)
        self.ret(result)

    def on_return(self, uc, address, size, unused):
        self.returned = True
        uc.emu_stop()

    def on_invalid(self, uc, access, address, size, value, unused):
        self.invalid_memory.append({'access': access, 'address': hex(address), 'size': size,
                                    'pc': hex(uc.reg_read(self.a.UC_ARM_REG_PC))})
        return False

    def execute(self, command):
        start = time.monotonic()
        self.uc.reg_write(self.a.UC_ARM_REG_SP, self.sp)
        for register, value in self.initial_regs.items():
            self.uc.reg_write(register, value)
        self.uc.reg_write(self.a.UC_ARM_REG_R0, self.allocate(command))
        self.uc.reg_write(self.a.UC_ARM_REG_R1, 0)
        self.uc.reg_write(self.a.UC_ARM_REG_LR, RETURN | 1)
        try:
            self.uc.emu_start((self.base + FUNC['run_command']) | 1, RETURN + 2,
                              timeout=10_000_000, count=self.instruction_budget)
        except Exception as error:
            raise RuntimeError(f'Actual Thumb exception: {error}; invalid={self.invalid_memory}; '
                               f'pc={self.uc.reg_read(self.a.UC_ARM_REG_PC):x}; '
                               f'leaves={self.leaves}; processed={self.processed[-3:]}') from error
        require(self.returned, 'Instruction/time budget reached without normal return')
        require(not self.invalid_memory, 'No unmodeled memory accesses')
        require(self.uc.reg_read(self.a.UC_ARM_REG_SP) == self.sp, 'Actual parser SP restoration')
        require(all(self.uc.reg_read(r) == v for r, v in self.initial_regs.items()),
                'Actual parser preserves r4-r11 including r9')
        return {'rc': self.uc.reg_read(self.a.UC_ARM_REG_R0), 'seconds': time.monotonic() - start,
                'entries': dict(self.entries), 'processed': self.processed, 'leaves': self.leaves,
                'env_reads': self.env_reads, 'console': self.console,
                'env_after': self.env, 'abi_preserved': True, 'normal_return': True}


FDT_ADDRESS = 0x465c2000


class RealFdtExecution(Execution):
    instruction_budget = 30_000_000
    def __init__(self, blob, table, env, fdt, slide=0):
        super().__init__(blob, table, env, slide)
        uc = self.ucmod
        self.fdt_before = bytes(fdt)
        self.uc.mem_map(FDT_ADDRESS, 0x30000)
        self.uc.mem_write(FDT_ADDRESS, fdt)
        self.pending_fdt = None
        self.fdt_env_sets = []
        self.actual_fdt_counts = {}
        for name, off in {'do_fdt': 0x8694, 'fdt_check_header': 0x66ba8,
                          'fdt_path_offset': 0x67fdc, 'fdt_getprop': 0x67e7c,
                          'fdt_setprop': 0x6722e, 'simple_strtoul': 0x6a8b8}.items():
            self.uc.hook_add(uc.UC_HOOK_CODE, self.on_fdt_entry, name,
                             begin=self.base + off, end=self.base + off)
        self.uc.hook_add(uc.UC_HOOK_CODE, self.on_after_handler,
                         begin=self.base + 0x13154, end=self.base + 0x13154)
        for name, off in (('env_set', 0xe620), ('env_set_hex', 0xe674)):
            self.uc.hook_add(uc.UC_HOOK_CODE, self.on_env_set, name,
                             begin=self.base + off, end=self.base + off)

    def on_fdt_entry(self, uc, address, size, name):
        self.actual_fdt_counts[name] = self.actual_fdt_counts.get(name, 0) + 1

    def on_leaf(self, uc, address, size, name):
        if name != 'fdt':
            return super().on_leaf(uc, address, size, name)
        argc = uc.reg_read(self.a.UC_ARM_REG_R2)
        argv = self.argv(argc, uc.reg_read(self.a.UC_ARM_REG_R3))
        require(self.pending_fdt is None and argv[0] == 'fdt', 'Nonreentrant actual do_fdt')
        record = {'index': len(self.leaves), 'command': 'fdt', 'argc': argc,
                  'argv': argv, 'result': None, 'actual_handler': True}
        self.leaves.append(record)
        self.pending_fdt = record
        # Deliberately leave PC untouched. The actual handler executes.

    def on_after_handler(self, uc, address, size, unused):
        if self.pending_fdt is not None:
            self.pending_fdt['result'] = uc.reg_read(self.a.UC_ARM_REG_R0)
            self.pending_fdt = None

    def on_env_set(self, uc, address, size, name):
        key = self.read(uc.reg_read(self.a.UC_ARM_REG_R0))
        arg = uc.reg_read(self.a.UC_ARM_REG_R1)
        value = format(arg, 'x') if name == 'env_set_hex' else (self.read(arg) if arg else None)
        self.fdt_env_sets.append({'api': name, 'key': key, 'value': value})
        if value is None:
            self.env.pop(key, None)
            self.env_pointers.pop(key, None)
        else:
            self.env[key] = value
            self.env_pointers[key] = self.allocate(value)
        self.ret(0)

    def execute(self, command):
        try:
            record = super().execute(command)
        except Exception as error:
            raise RuntimeError(f'{error}; pc={self.uc.reg_read(self.a.UC_ARM_REG_PC):x}; '
                               f'lr={self.uc.reg_read(self.a.UC_ARM_REG_LR):x}; '
                               f'pending={self.pending_fdt}; actual={self.actual_fdt_counts}; '
                               f'envsets={self.fdt_env_sets}; leaves={self.leaves[-3:]}') from error
        require(self.pending_fdt is None, 'Actual FDT handler returned through cmd_process')
        self.fdt_after = bytes(self.uc.mem_read(FDT_ADDRESS, len(self.fdt_before)))
        record['actual_fdt_functions'] = self.actual_fdt_counts
        record['fdt_environment_api_calls'] = self.fdt_env_sets
        record['fdt_before_sha256'] = digest(self.fdt_before)
        record['fdt_after_sha256'] = digest(self.fdt_after)
        record['fdt_changed_byte_count'] = sum(a != b for a, b in zip(self.fdt_before, self.fdt_after))
        record['working_fdt_cell'] = hex(struct.unpack('<I',
            self.uc.mem_read(self.base + 0x9d874, 4))[0])
        return record


CONTROL = 0x48000000
NEW_GD = 0x43000000
BD = NEW_GD + 0x1000
DEST = 0x44000000
# Synthetic identifiers for the emulated environment only.
RUNTIME = {
    'partitions': 'special@mmcblk0p1:boot-resource@mmcblk0p2:env@mmcblk0p3:boot@mmcblk0p4:'
                  'system@mmcblk0p5:vendor@mmcblk0p6:userdata@mmcblk0p7',
    'snum': '0123456789abcdef012', 'mac': '02:00:00:00:00:01',
    'wifi_mac': '02:00:00:00:00:02', 'bt_mac': '02:00:00:00:00:03'}


class FinalExecution(RealFdtExecution):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The fixture GD conflicts with the real final DTB copy. Move only GD.
        self.uc.mem_map(NEW_GD, 0x10000)
        self.uc.mem_write(NEW_GD, bytes(self.uc.mem_read(GD, 0x1000)))
        self.initial_regs[self.a.UC_ARM_REG_R9] = NEW_GD
        self.uc.mem_unmap(GD, 0x1000)
        self.uc.mem_map(DEST, 0x30000)
        self.uc.mem_write(NEW_GD, struct.pack('<I', BD))
        self.uc.mem_write(BD+72, struct.pack('<I', 0xFFFFFFFF))
        self.uc.mem_write(BD+80, struct.pack('<QQ', 0x40000000, 0x40000000))
        self.actual_counts = {}
        self.modeled_calls = []
        self.handoff = None
        self.initrd_calls = []
        for name, off in {'fdt_initrd': 0xfda4, 'bootm_find_images': 0xf348,
                          'boot_relocate_fdt': 0x126d4, 'boot_prep_linux': 0x13fc,
                          'image_setup_linux': 0x123da, 'image_setup_libfdt': 0x12818,
                          'arch_fixup_fdt': 0x13d4, 'boot_jump_linux': 0x1470,
                          'memcpy': 0x1080, 'is_arm64': 0x27dc, 'board_fdt_setup': 0x2740}.items():
            self.uc.hook_add(self.ucmod.UC_HOOK_CODE, self.on_actual, name,
                             begin=self.base+off, end=self.base+off)
        for name, off in {'boot_console': 0x6a750, 'hardware_cleanup': 0x2bc0,
                          'cleanup_before_linux': 0xc7c}.items():
            self.uc.hook_add(self.ucmod.UC_HOOK_CODE, self.on_boundary, name,
                             begin=self.base+off, end=self.base+off)
        self.uc.hook_add(self.ucmod.UC_HOOK_CODE, self.on_handoff,
                         begin=self.base+0xb58, end=self.base+0xb58)
        self.uc.mem_map(0x40080000, 0x1000)
        self.uc.hook_add(self.ucmod.UC_HOOK_CODE, self.on_handoff, begin=0x40080000, end=0x40080000)

    def on_actual(self, uc, address, size, name):
        self.actual_counts[name] = self.actual_counts.get(name, 0) + 1
        if name == 'fdt_initrd':
            self.initrd_calls.append([uc.reg_read(getattr(self.a, 'UC_ARM_REG_R'+str(i))) for i in range(3)])

    def on_boundary(self, uc, address, size, name):
        self.modeled_calls.append({'name': name, 'address': hex(address)})
        self.ret(0)

    def on_handoff(self, uc, address, size, unused):
        self.handoff = {'address': hex(address),
                        'branch': 'arm64-trampoline' if address == self.base+0xb58 else 'arm32-entry',
                        'args': {f'r{i}': hex(uc.reg_read(getattr(self.a, 'UC_ARM_REG_R'+str(i))))
                                 for i in range(4)}}
        uc.emu_stop()


def invoke(e, offset, args=(), handoff=False):
    e.returned = False
    e.handoff = None
    for r, v in e.initial_regs.items():
        e.uc.reg_write(r, v)
    e.uc.reg_write(e.a.UC_ARM_REG_SP, e.sp)
    for i, v in enumerate(args):
        e.uc.reg_write(getattr(e.a, 'UC_ARM_REG_R'+str(i)), v)
    e.uc.reg_write(e.a.UC_ARM_REG_LR, RETURN | 1)
    try:
        e.uc.emu_start((e.base+offset) | 1, RETURN+2, timeout=40000000, count=150000000)
    except Exception as err:
        raise RuntimeError(f'{err};pc={e.uc.reg_read(e.a.UC_ARM_REG_PC):x};'
                           f'lr={e.uc.reg_read(e.a.UC_ARM_REG_LR):x};invalid={e.invalid_memory};'
                           f'counts={e.actual_counts}') from err
    require(not e.invalid_memory, 'No unmodeled memory access')
    if handoff:
        require(e.handoff is not None and not e.returned, 'Actual final handoff boundary reached')
        return e.handoff
    require(e.returned, 'Actual function normal return within budgets')
    require(e.uc.reg_read(e.a.UC_ARM_REG_SP) == e.sp and all(
        e.uc.reg_read(r) == v for r, v in e.initial_regs.items()), 'Actual function ABI/SP preservation')
    raw = e.uc.reg_read(e.a.UC_ARM_REG_R0)
    return raw if raw < 0x80000000 else raw - 0x100000000
