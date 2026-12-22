# SPDX-License-Identifier: GPL-2.0-or-later
"""Check material continuity and the named Vulkan profile without game data."""
import math
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "overquake/weapons"))
from prepare_local_hq import lathe_normal


class Cinema(unittest.TestCase):
    def test_profile(self):
        source = (ROOT / "code/qcommon/graphics_profile.inc").read_text()
        rows = {}
        for line in source.splitlines():
            if "GFX_VK" in line or "GFX_ALL" in line:
                fields = re.findall(r'"([^"]*)"', line)
                if len(fields) == 4:
                    rows[fields[0]] = fields[1:]
        self.assertEqual(rows["r_mapGreyScale"], ["", "", ""])
        for key, value in {
            "r_depthOfFieldStrength": "32",
            "r_dofFocusDistance": "768",
            "r_dofTransitionDistance": "960",
            "r_vkScreenSpaceReflections": "1",
            "r_screenSpaceReflectionStrength": "76",
            "r_adaptiveSharpening": "1",
            "r_lodbias": "-2",
            "r_bloom": "0",
            "r_enableBloom": "1",
            "r_oqMaterials": "1",
        }.items():
            with self.subTest(setting=key):
                self.assertEqual(rows[key][-1], value)

    def test_barrel_seams(self):
        a = lathe_normal("rocketl", (1600, 146, 154), (0, .93, .36))
        b = lathe_normal("rocketl", (1600, 146, 154), (0, .24, .97))
        self.assertIsNotNone(a)
        self.assertEqual(a, b)
        self.assertAlmostEqual(math.sqrt(sum(x*x for x in a)), 1)
        self.assertEqual(lathe_normal("shotgun", (950, -21, 180), (0, .2, .98)), (0, 0, 1))


if __name__ == "__main__":
    unittest.main()
