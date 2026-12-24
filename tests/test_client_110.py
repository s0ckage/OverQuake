# SPDX-License-Identifier: GPL-2.0-or-later
"""Local model and graphics checks, no Steam installation required."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "overquake/weapons"))
import prepare_local_hq as hq


class Graphics(unittest.TestCase):
    def test_duplicate_uv_edges(self):
        points = [(0,0,0,0), (0,8,0,0), (8,0,0,0),
                  (8,0,0,6), (0,8,0,6), (8,8,0,6)]
        buf = b"".join(hq.VERTEX.pack(*p) for p in points)
        header = [0] * 11 + [len(buf)]
        triangles = [(0,1,2), (3,4,5)]
        out = hq.join_weapon_panels([(header, buf, triangles)])
        result = list(hq.VERTEX.iter_unpack(out[0][1]))
        self.assertEqual([p[:3] for p in result], [p[:3] for p in points])
        self.assertEqual(result[1], result[4])
        self.assertEqual(result[2], result[3])
        self.assertEqual(hq.join_weapon_panels(out), out)

    def test_rocket_fin_symmetry(self):
        for y, side in ((144, 1), (-194, -1)):
            p = (1600, y, 150)
            fin = hq.lathe_normal("rocketl", p, (-.46, side*.33, .82))
            bore = hq.lathe_normal("rocketl", p, (0, side*.93, .36))
            self.assertIsNotNone(fin)
            self.assertEqual(fin, bore)
            self.assertIsNone(hq.rocket_fin_normal(p, (1,0,0)))
        left = hq.rocket_fin_normal((1610,-282,125), (-.46,-.33,.82))
        right = hq.rocket_fin_normal((1610,232,125), (-.46,.33,.82))
        self.assertEqual(left, (right[0], -right[1], right[2]))

    def test_cinema(self):
        source = (ROOT / "code/qcommon/graphics_profiles.def").read_text()
        for name, value in (("r_lodbias", "-2"), ("r_specularMapping", "1"),
                            ("r_normalMapping", "1"), ("r_dofFocusDistance", "340")):
            self.assertRegex(source, r'"'+name+r'", [^\n]*GFX_VK[^\n]*"'+value+r'" *\}' if name != "r_lodbias"
                             else r'"r_lodbias", GFX_ALL[^\n]*"'+value+r'" *\}')

    def test_scores_only(self):
        code = (ROOT / "code/cgame/oq_arena_boards.inc").read_text("utf8")
        self.assertIn("#define OQ_BOARD_PAGES 2", code)
        self.assertIn("YOUR SCORE", code)
        self.assertIn("LIVE SCORE", code)
        self.assertNotIn("page == 2", code)
        self.assertNotIn("ova_replay", code)

    def test_board_glyphs(self):
        from PIL import Image
        with Image.open(ROOT / "content/pak01/gfx/oq/board.png") as atlas:
            self.assertEqual(atlas.size, (1024,512))
            alpha = atlas.getchannel("A")
            for code in range(33,127):
                x, y = (code % 16) * 64, (code // 16) * 64
                self.assertIsNotNone(alpha.crop((x,y,x+64,y+64)).getbbox(), chr(code))


if __name__ == "__main__":
    unittest.main()
