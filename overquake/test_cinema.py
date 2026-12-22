# SPDX-License-Identifier: GPL-2.0-or-later
"""Check material continuity and the named Vulkan profile without game data."""
import math
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "overquake/weapons"))
from prepare_local_hq import lathe_normal, rocket_fin_normal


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

    def test_rocket_fin_normals(self):
        for side, points in ((1, [(1498,160,91), (1561,252,95), (1720,275,95)]),
                             (-1, [(1496,-203,86), (1559,-295,87), (1717,-320,87)])):
            for p in points:
                with self.subTest(point=p):
                    top = rocket_fin_normal(p, (-.45, side*.30, .84))
                    bottom = rocket_fin_normal(p, (-.26, side*.55, -.79))
                    self.assertIsNotNone(top)
                    self.assertEqual(top, bottom)
                    self.assertAlmostEqual(math.hypot(*top), 1)
                    self.assertIsNone(rocket_fin_normal(p, (.94, side*.34, .05)))
                    self.assertIsNone(rocket_fin_normal(p, (0, -side, 0)))
        self.assertIsNone(rocket_fin_normal((1600,146,154), (0,.93,.36)))

    def test_sky_survives_dynamic_light_passes(self):
        backend = (ROOT / "code/renderervk/tr_backend.c").read_text()
        resets = re.findall(r'backEnd\.skyRenderedThisView\s*=\s*qfalse', backend)
        self.assertEqual(len(resets), 1)
        begin = backend.split("void RB_BeginDrawingView(", 1)[1].split("\n}", 1)[0]
        self.assertIn(resets[0], begin)

    def test_lamp_interface(self):
        vk = ROOT / "code/renderervk"
        defs = (vk / "shaders/scene_effects_params.glsl").read_text()
        count = int(re.search(r'SCENE_LAMPS\s*=\s*(\d+)', defs)[1])
        self.assertGreaterEqual(count, 12)  # Two rows on Overkill.
        self.assertLessEqual(count + 2, 16)  # Also UV and solar coverage.
        self.assertRegex((vk / "vk_lamps.h").read_text(), rf'#define VK_SCENE_LAMPS {count}\b')
        for stage in ("vert", "frag"):
            code = (vk / f"shaders/scene_effects.{stage}").read_text()
            self.assertIn("uvec4 screenLights[SCENE_LAMPS]", code)
            self.assertRegex(code, rf'location\s*=\s*{count+1}\).*float sunCoverage;')

    def test_barrel_seams(self):
        a = lathe_normal("rocketl", (1600, 146, 154), (0, .93, .36))
        b = lathe_normal("rocketl", (1600, 146, 154), (0, .24, .97))
        self.assertIsNotNone(a)
        self.assertEqual(a, b)
        self.assertAlmostEqual(math.sqrt(sum(x*x for x in a)), 1)
        self.assertEqual(lathe_normal("shotgun", (950, -21, 180), (0, .2, .98)), (0, 0, 1))


if __name__ == "__main__":
    unittest.main()
