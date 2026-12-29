#!/usr/bin/env python3
"""Read-only H700 boot provenance for #5 and #13. Never source U-Boot text."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import stat
import struct
import sys

from rg35xxh_display import (BOOT_OFFSET, PANEL, PREFIX_BYTES, TOC_BYTES, TOC_OFFSET,
                             fdt_properties, read_toc, require, sha)
from h700_panel_boot import ENV_OFFSET, ENV_SIZE, decode_env

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools/boot_selector/twelve_model'))
from models import ALL_MODEL_IDS, MODEL_PROFILE, PROPERTIES, VALUES

CONFIG = ROOT/'android/h700-android10/device/roc/rgsp/input/kernel/h700-4.9.170.config'
INPUTS = {
    '0.0.1': ('e72580e8c4e4afc8b08b50570ad6beebf46a435ee6e8b32b7a943f21786a6346',
              'dddb456725f6ae0b0e3977c50747a23a8c91b66c55140959b9a58ab4f7ff425a',
              '3328c2fab9f19f7ea6a80e34b0a76238cf594bc631f77e05fec32f8adabad042'),
    '0.0.4': ('4a4e9fd4e980b7d9effd3d23f4d423bedd8a615705de3175d6bb333b4df0e53e',
              '5184f01ed3b1d7e765c3ed1c87a3ce247c10201bffdaad143dd0e1ded16af9d7',
              '62c4feb1650f1c311e79ebfe75a979bac89f3da77f1ab6e46ad46a8924fdb6e6'),
}
DISPLAY = '/soc@03000000/disp@01000000'
USB = '/soc@03000000/usbc0@0/usb_port_type'


def describe(dtb):
    total, props = fdt_properties(dtb)
    def cell(key):
        data = props[key]['data']
        require(len(data) == 4, 'Expected one cell at '+key)
        return int.from_bytes(data, 'big')
    return dict(bytes=total, sha256=sha(dtb[:total]), usb_port_type=cell(USB),
                fb0=[cell(DISPLAY+'/fb0_'+k) for k in ['width', 'height']],
                lcd=[cell(PANEL+'/lcd_'+k) for k in ('x', 'y')])


def dispatch(env, model):
    # Limit interpretation to the pinned, direct, flat 0.0.4 panel tables.
    entries = dict(decode_env(env))
    words = entries['roc_apply_'+model].split()
    require(words[:2] == ['run', 'roc_fdt_addr'] and words[-1] in ('roc_lid0','roc_lid1') and
            entries['roc_fdt_addr'] == 'fdt addr $'+'{fdtcontroladdr}', 'Unexpected panel dispatch')
    cells = {}
    for name in words[2:-1]:
        match = re.fullmatch(r"fdt set "+re.escape(PANEL)+r" (\w+) '<(0x[a-fA-F0-9]+|\d+)>'", entries[name])
        require(match and match[1] not in cells, 'Unexpected LCD property '+name)
        cells[match[1]] = int(match[2], 0)
    profile = MODEL_PROFILE[model]
    values = VALUES[profile]
    if profile == 2:
        values = (*values[:-1], 0)  # Test20 keeps the tested horizontal RG34XX setting.
    require(cells == dict(zip(PROPERTIES, values)), 'Unexpected panel settings')
    fields = dict(re.findall(r'androidboot\.roc_(\w+)=([a-z0-9_]+)', entries['roc_boot_args_'+model]))
    require(fields.get('model') == model and fields.get('panel_profile') == str(profile),
            'Wrong bootargs for '+model)
    return dict(source='control DTB plus the selected 0.0.4 U-Boot commands',
                static_only=True, panel=cells, androidboot=fields)


def inspect(image, model=None, destination=None):
    require(__debug__, 'Run with assertions enabled')
    require(stat.S_ISREG(image.lstat().st_mode), 'Supply an ordinary .img.gz file')
    with image.open('rb') as raw:
        digest = hashlib.file_digest(raw, 'sha256').hexdigest()
        version = next((v for v, pins in INPUTS.items() if digest == pins[0]), None)
        require(version, 'Unknown gzip SHA-256. Use an unmodified release image.')
        raw.seek(0)
        with gzip.GzipFile(fileobj=raw) as reader:
            prefix = reader.read(PREFIX_BYTES)
    require(sha(prefix) == INPUTS[version][1], 'Unexpected boot prefix')
    toc = prefix[TOC_OFFSET:TOC_OFFSET+TOC_BYTES]
    item, = [e for e in read_toc(toc)['items'] if e['name'] == 'dtb']
    control = toc[item['offset']:item['offset']+item['bytes']]
    boot = prefix[BOOT_OFFSET:]
    require(boot[:8] == b'ANDROID!' and struct.unpack_from('<II', boot, 36) == (2048, 2),
            'Expected Android v2')
    offset = 2048
    for field in (8, 16, 24):
        length, = struct.unpack_from('<I', boot, field)
        if field == 8:
            kernel = boot[offset:offset+length]
        offset += (length+2047)//2048*2048
    dtb_size, = struct.unpack_from('<I', boot, 1648)
    loaded = boot[offset:offset+dtb_size]
    require(sha(kernel) == INPUTS[version][2], 'Kernel mismatch')
    start = kernel.index(b'IKCFG_ST') + 8
    config = gzip.decompress(kernel[start:kernel.index(b'IKCFG_ED', start)])
    require(config == CONFIG.read_bytes(), 'Unexpected kernel configuration')
    result = dict(version=version, gzip_sha256=digest, kernel_bytes=len(kernel),
                  kernel_sha256=sha(kernel), config_sha256=sha(config),
                  control=describe(control), boot=describe(loaded))
    if model:
        require(version == '0.0.4', '0.0.1 has no twelve-model selector')
        result['selected'] = dispatch(prefix[ENV_OFFSET:ENV_OFFSET+ENV_SIZE], model)
    if destination:
        destination.mkdir(exist_ok=False)
        for name, data in [('kernel.config', config), ('control.dtb', control[:result['control']['bytes']]),
                           ('boot.dtb', loaded[:result['boot']['bytes']])]:
            with (destination/name).open('xb') as target:
                target.write(data)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('--model', choices=ALL_MODEL_IDS, help='Print 0.0.4 static panel settings')
    parser.add_argument('--extract-dir', type=Path, help='New local directory for two static DTBs and IKCONFIG')
    args = parser.parse_args()
    try:
        print(json.dumps(inspect(args.image, args.model, args.extract_dir), indent=2))
    except (ValueError, OSError) as error:
        parser.error(str(error))
