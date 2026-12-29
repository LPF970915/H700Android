"""Verify retained ROC panel programs in the actual candidate boot binaries.

Only the decoded command/data/wait stream, control flow and simulated reset
accesses are covered. GPIO, DSI, FDT getters and physical timing are not run.
"""
from itertools import product

from package_h700_five_panel_test20 import REPO, digest, regular, require, sha
import build_panel_programs as programs
from models import MODEL_PROFILE

ELFS = REPO / 'out/twelve-model-panel-programs-20261117-v7'
PINS = {
    'uboot': ('2154daec6b3379eb30155d5b68912d8c65ea4b082e0157bad9d47e8f95e0f413',
              '747fd9a2d66d34c78e1b212ad3b04ca464d375b05b8832624f018229ccfa28e6'),
    'kernel': ('62c4feb1650f1c311e79ebfe75a979bac89f3da77f1ab6e46ad46a8924fdb6e6',
               '93f07fa1aa3c31ad31181c64f788d97accd0d8da8a4a9f27fd85c0453c0e0822'),
}
RG28_EVENTS = '16737826b3f220410c78a6466cb91a295a65cde7823e953a20dfef32b4b9828e'
SLIDES = (0, 0x01000000)
BITS = (0, 1)


def check_panels(uboot, kernel):
    rg28 = MODEL_PROFILE['rg28xx']
    streams = programs.load_streams()
    require(rg28 == 5 and streams[rg28]['old'] == streams[rg28]['boe'],
            'Unexpected RG28XX profile or branch data')
    counts = dict(dispatch=0, fallback=0, corrupted_event=0, rg28_uboot=0, rg28_kernel=0)
    for arch, blob in (('uboot', uboot), ('kernel', kernel)):
        binary_pin, elf_pin = PINS[arch]
        elf = regular(ELFS / (arch + '.panel.elf'))
        require(digest(blob) == binary_pin and sha(elf) == elf_pin, 'Unknown panel code or symbols')
        sections, symbols = programs.elf_sections(elf, arch)
        for section in sections:
            start = section['offset']
            data = section['data']
            require(blob[start:start+len(data)] == data, 'Panel ELF does not match ' + arch)
        args = (blob, sections, symbols, streams)
        for profile, branch, slide in product(range(10), BITS, SLIDES):
            result = programs.execute(arch, *args, profile, branch, slide)
            if profile == rg28:
                require(result['events'] == 253 and result['event_sha256'] == RG28_EVENTS,
                        'RG28XX command/data/delay events differ')
            counts['dispatch'] += 1
        for branch in BITS:
            programs.execute(arch, *args, rg28, branch, getter_ok=False)
            programs.execute(arch, *args, 10, branch)
            counts['fallback'] += 2
        try:
            programs.execute(arch, *args, rg28, 0, wrong_event=True)
        except ValueError as exc:
            require(str(exc) == 'Complete event stream mismatch', 'Unexpected negative control')
            counts['corrupted_event'] += 1
        else:
            raise ValueError('Failed to detect a wrong ' + arch + ' initialization event')
        if arch == 'uboot':
            # Both possible PE6 strap values should leave RG28XX on the
            # 'old' route, without reading PE6. Use final U-Boot relocations.
            for strap, slide, once in product(BITS, SLIDES, BITS):
                result = programs.execute(arch, *args, rg28, strap, slide,
                                          full=True, once=once, final_uboot=True)
                require(result['events'] == 256 and
                        all(int(row['address'], 16) != 0x0300b0a0 for row in result['mmio_reads']),
                        'Unexpected RG28XX probe or reset')
                counts['rg28_uboot'] += 1
        else:
            for argument, slide, once in product(('old', 'boe', None), SLIDES, BITS):
                result = programs.execute_kernel_parser_outer(*args, rg28, argument, slide, once)
                require(result['events'] == 256 and result['PI14_sequence'] == [16384, 0, 16384],
                        'Unexpected kernel reset or RG28XX init')
                counts['rg28_kernel'] += 1
    return dict(counts, rg28_profile=rg28, rg28_events=253, rg28_event_sha256=RG28_EVENTS,
                trace_sha256=programs.TRACE_SHA, hardware_verified=False)
