"""Negative angles, rotated pixels, blind keys and fresh/saved menu regressions."""

import hashlib
import json
import subprocess

from portrait_menu import GROUPS, REPS
from test_five_panel_menu import picker_tests, state_tests, hook_tests


def rotation_tests(work, binary):
    command = ['/usr/bin/qemu-aarch64', binary]
    checks = []

    def frame(name, model, size, rotation, keys='', expected=0, extra=()):
        path = work / (name + '.ppm')
        output = work / (name + '.json')
        args = [*command, '--simulate', size, '--initial-model', model, '--ppm', path,
                '--script', keys, *extra]
        if rotation is not None:
            args += ['--rotation', str(rotation)]
        if expected or keys:
            args += ['--output', output]
        result = subprocess.run(args, capture_output=True, timeout=15)
        assert result.returncode == expected, (name, result.stderr)
        checks.append(name)
        if expected == 2:
            assert not path.exists() and not output.exists()
            return
        if expected == 3:
            assert not output.exists()
            return
        if keys:
            info = json.loads(output.read_bytes())
            assert info['save_default'] is False
            if expected == 4:
                return info['model_id']
        data = path.read_bytes()
        header = b'P6\n' + size.replace('x', ' ').encode() + b'\n255\n'
        assert data.startswith(header) and len(data) == len(header) + 480 * 640 * 3
        return data[len(header):]

    portrait, landscape = 'rg28xx', 'rg35xxh'
    for model, size, angle in ((portrait, '480x640', 0), (landscape, '640x480', 90),
                               (portrait, '640x480', 90), (landscape, '480x640', 0),
                               (portrait, '720x720', 90), (portrait, '480x640', 180)):
        frame(f'reject-{model}-{size}-{angle}', model, size, angle, 'DDA', 2)
    frame('two-angles', portrait, '480x640', 90, 'DDA', 2, ['--rotation', '0'])
    frame('cross-panel-mask', portrait, '480x640', 90, 'DDA', 2, ['--available-models', landscape])
    frame('blind-no-confirm', portrait, '480x640', 90, 'DADA', 3, ['--blind'])
    menu = frame('portrait-menu', portrait, '480x640', 90)
    assert menu == frame('portrait-derived', portrait, '480x640', None)
    assert menu.count(b'\xff') > 2000 and menu.count(b'\0') > 2000
    # Compare every RGB triplet of the common loading screen against the
    # landscape reference, independently of the selector's C selftests.
    a = frame('loading-0', landscape, '640x480', 0, extra=['--loading-only'])
    b = frame('loading-90', portrait, '480x640', 90, extra=['--loading-only'])
    assert b == frame('start-90', portrait, '480x640', 90, 'DDA')
    assert b != menu and b != a and any(a)
    for y in range(480):
        for x in range(640):
            src = (640*y + x)*3
            dst = (480*x + 479-y)*3
            assert a[src:src+3] == b[dst:dst+3], (x, y)
    # The two previous two-press shortcuts must still reach their original models.
    for key, expected in [('N', ('rg40xxv', 'rg34xxsp', portrait)),
                          ('P', ('rgcubexx', 'rg34xx', portrait))]:
        model = landscape
        for i, target in enumerate(expected):
            from models import MODEL_METADATA
            size = 'x'.join(map(str, MODEL_METADATA[model]['native_size']))
            model = frame(f'blind-{key}-{i}', model, size, 0, key, 4, ['--blind'])
            assert model == target
    return {'cases': checks, 'rotated_pixels': 480*640, 'menu_rgb_sha256': hashlib.sha256(menu).hexdigest()}


def run_menu_tests(work, seed):
    assert __debug__ and REPS[3] == 'rg28xx' and GROUPS[3] == ('rg28xx',)
    result = {'rotation': rotation_tests(work, work / 'selector')}
    result.update(picker_tests(work, work / 'selector', GROUPS))
    result['state'] = state_tests(work, work / 'state', seed, GROUPS)
    result['hook'] = hook_tests(work, GROUPS)
    return result
