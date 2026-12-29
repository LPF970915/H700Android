"""Synthetic color rectangles only. No shell, handset or saved screenshot."""
from io import BytesIO
import struct
import unittest

from feedback_screencap_rows import BACKGROUND, STRIPE, inspect

RECT = (2, 1, 34, 13)
HEAD = struct.pack('<4I', 36, 14, 1, 1)


def capture(first=0, second=0, black=0):
    pixels = bytearray(HEAD)
    for y in range(14):
        phase = first if y < 6 else second
        for x in range(36):
            color = STRIPE if (x + phase) % 12 < 3 else BACKGROUND
            if y in (0, 13) or x < 2 or x >= 34 or (y == 7 and x < 2 + black):
                color = (0, 0, 0)
            pixels.extend((*color, 255))
    return bytes(pixels)


class CaptureRows(unittest.TestCase):
    def test_motion_and_line(self):
        total = inspect(BytesIO(capture()+capture(2, 2)+capture(2, 3)+capture(black=5)),
                        'bars', RECT, 4)
        self.assertEqual(total, dict(frames=4, distinct_positions=2, black_frames=1,
                                     black_pixels=5, invalid=1, split=1))

    def test_static_ignores_outside(self):
        total = inspect(BytesIO(capture(black=7)+capture()), 'web', RECT, 2)
        self.assertEqual(total, dict(frames=2, distinct_positions=0, black_frames=1,
                                     black_pixels=7, invalid=0, split=0))

    def test_wrong_input(self):
        for raw in (b'', HEAD, capture()[:-1], capture()+b'a', bytes(16)):
            with self.assertRaises(ValueError):
                inspect(BytesIO(raw), 'web', RECT, 1)
        with self.assertRaises(ValueError):
            inspect(BytesIO(capture()), 'web', (0, 0, 40, 12), 1)
        with self.assertRaises(ValueError):
            inspect(BytesIO(capture()+HEAD[:8]+bytes(8)), 'bars', RECT, 2)


if __name__ == '__main__':
    unittest.main()
