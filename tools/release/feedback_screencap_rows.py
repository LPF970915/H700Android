"""Read Android 10 raw screencap frames of ROC Offline Check from stdin.

No ADB commands, image files, layer names or pixel data in the output. Use
the test application's window rectangle (right and bottom exclusive).
The app and the compositor sample independently, never in frame lockstep.
"""
import argparse
from collections import Counter
import json
import struct
import sys

BACKGROUND = (32, 54, 82)
STRIPE = (108, 229, 206)


def near(pixel, rgb):
    return all(abs(pixel[i] - c) <= 5 for i, c in enumerate(rgb))


def inspect(stream, page, rect, count):
    if page not in ('bars', 'web') or not 1 <= count <= 64:
        raise ValueError('Unexpected sample request')
    left, top, right, bottom = rect
    totals = dict(frames=count, black_frames=0, black_pixels=0, split=0,
                  invalid=0, distinct_positions=0)
    positions = set()
    first = None
    for _ in range(count):
        header = stream.read(16)
        if len(header) != 16 or (first is not None and first != header):
            raise ValueError('Truncated or changing capture')
        first = header
        width, height, fmt, _ = struct.unpack('<4I', header)
        if (fmt not in (1, 2) or not 0 <= left < right <= width <= 1280
                or not 0 <= top < bottom <= height <= 1280
                or right-left < 16 or bottom-top < 8):
            raise ValueError('Expected a bounded RGBA/RGBX test area')
        data = stream.read(width * height * 4)
        if len(data) != width * height * 4:
            raise ValueError('Incomplete capture')
        rows = Counter(data[4*(width*y+left):4*(width*y+right)] for y in range(top, bottom))
        bits = set()
        black = 0
        invalid = False
        for row, copies in rows.items():
            mask = bytearray()
            for i in range(0, len(row), 4):
                pixel = row[i:i+3]
                if pixel == b'\0\0\0':
                    black += copies
                if page == 'bars':
                    bright = near(pixel, STRIPE)
                    if not bright and not near(pixel, BACKGROUND):
                        invalid = True
                    mask.append(bright)
            if page == 'bars':
                bits.add(bytes(mask))
        totals['black_frames'] += bool(black)
        totals['black_pixels'] += black
        if page == 'bars':
            if invalid or any(not any(row) or all(row) for row in bits):
                totals['invalid'] += 1
            elif len(bits) > 1:
                totals['split'] += 1
            else:
                positions.update(bits)
    if stream.read(1):
        raise ValueError('Trailing bytes after last frame')
    totals['distinct_positions'] = len(positions)
    return totals


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('page', choices=('bars', 'web'))
    parser.add_argument('count', type=int)
    parser.add_argument('rect', type=int, nargs=4, metavar='EDGE')
    args = parser.parse_args()
    print(json.dumps(inspect(sys.stdin.buffer, args.page, args.rect, args.count), sort_keys=True))
