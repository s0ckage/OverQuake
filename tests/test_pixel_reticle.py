# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
HEADERS = ROOT / "code/qcommon"


class PixelContract(unittest.TestCase):
    def test_slots_and_wire_format(self):
        schema = (HEADERS / "reticle.h").read_text(encoding="utf-8")
        names = re.findall(r'^    \{"(cg_\w+)"', schema, re.M)
        self.assertEqual(len(names), 20)
        self.assertEqual(len(set(names)), 20)
        self.assertIn("#define AIM_BITS 196", schema)
        self.assertIn("#define AIM_BYTES (2+3*A_COUNT)", schema)
        self.assertIn("drawn.count>=280", schema)
        self.assertIn("cg_aimProfile%d", schema)
        self.assertIn("cg_aimFill%d", schema)
        self.assertIn("cg_aimFrame%d", schema)
        self.assertNotIn("cg_crosshairSize", schema)

    def test_view_and_menu_draw_whole_cells(self):
        code = (HEADERS / "aim_draw.h").read_text(encoding="utf-8")
        self.assertIn("x=floor(x);y=floor(y);", code)
        self.assertIn("Aim_Stencil(weapon)", code)
        self.assertIn("trap_R_SetColor(NULL)", code)
        self.assertNotIn("RegisterShader", code)


if __name__ == "__main__":
    unittest.main()
