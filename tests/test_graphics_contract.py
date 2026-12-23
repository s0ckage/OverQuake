# SPDX-License-Identifier: GPL-2.0-or-later
"""Regression checks for graphics and desktop settings."""
from pathlib import Path
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class GraphicsContract(unittest.TestCase):
    def test_competitive_keeps_effect_strength(self):
        code = (ROOT / "code/qcommon/graphics_profile.inc").read_text()
        competitive = code.split("if (id==GFX_COMPETITIVE) {", 1)[1].split("return o->competitive;", 1)[0]
        self.assertNotIn('Q_stristr(o->name,"Strength")', competitive)
        self.assertNotIn('"r_bloomIntensity"', competitive)
        ui = (ROOT / "code/ui/ui_settings.c").read_text()
        self.assertIn("trap_Cvar_VariableValue(strength)==0", ui)
        self.assertIn("trap_Cvar_Reset(strength)", ui)

    def test_presets_do_not_capture_input(self):
        code = (ROOT / "code/qcommon/graphics_profile.inc").read_text()
        options = code.split("gfxOptions[] = {", 1)[1].split("};", 1)[0]
        for name in ("sensitivity", "cl_mouseAccel", "rate", "com_maxfps", "cg_fov"):
            self.assertNotIn('"' + name + '"', options)
        for slot in ("_customVK", "_customGL1", "_customGL2"):
            self.assertIn(slot, code)

    def test_crlf_import(self):
        importer = runpy.run_path(str(ROOT / "overquake/import_cfg.py"))["LegacyImport"]
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "custom.cfg"
            cfg.write_bytes(b'seta r_gamma "1.28"\r\nseta r_picmip "6"\r\n')
            text, _ = importer([cfg]).run()
            self.assertRegex(text.splitlines()[0], r"^// OQCFG2 [0-9a-f]{16} 6$")
            self.assertIn("// oqg r_gamma 1.28", text.lower())
            code = (ROOT / "code/qcommon/common.c").read_text()
            self.assertIn(r"next[-1]=='\r'", code)


if __name__ == "__main__":
    unittest.main()
