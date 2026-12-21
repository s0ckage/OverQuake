# SPDX-License-Identifier: GPL-2.0-or-later
"""Build the original, circular impact falloff used by the client shaders."""
import struct
from pathlib import Path


def kernel():
    side = 64
    data = bytearray(struct.pack("<BBB9xHHBB", 0, 0, 2, side, side, 24, 32))
    for y in range(side):
        for x in range(side):
            r2 = ((2*x+1-side)**2 + (2*y+1-side)**2) / side**2
            t = max(0.0, 1.0 - r2)
            data.extend([round(255 * t*t * (0.56 + 0.44*t**10))] * 3)
    return bytes(data)


if __name__ == "__main__":
    output = Path(__file__).parents[1] / "content/pak01/gfx/oq/contact.tga"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(kernel())
