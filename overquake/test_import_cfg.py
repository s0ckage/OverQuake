# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline regression cases for settings-only import."""
from pathlib import Path
from tempfile import TemporaryDirectory
from import_cfg import LegacyImport

with TemporaryDirectory() as work:
    root = Path(work)
    source = root / "config.cfg"
    secondary = root / "local.cfg"
    secondary.write_text('seta cg_zoomFov 41;exec config;com_maxfps 999;seta cg_hudFiles unrelated\n')
    raw = """bind MOUSE1 "+attack;exec ext;set r_gamma 2"
alias rail "weapon 7;quit;bind F1 disconnect"
bind MOUSE4 "rail";set gun "weapon 5;seta cg_marks 1";bind F7 "vstr gun"
unbindall;seta cl_maxpackets 10;set sensitivity 2.735;set m_pitch -0.022
seta cg_fov 108;setu name "^5Player";set cg_fov 999
seta r_picmip 16; set r_picmip 18; bind x "r_picmip 9; rate 3000;weapon 4"
set cg_screenDamage 0x700000C8; set cg_screenDamage_self 0;cg_kickScale .25;cg_bob 0
cg_drawItemPickups 7;cg_drawAmmoWarning 2;cg_useItemWarning 1;cg_lowAmmoWarningPercentile 0.2
cg_drawTeamOverlay 2; cg_drawFPS 1; cg_lagometer 1;cg_gunX -4;cg_lightningImpact 0
cl_packetdup 2;cl_timeNudge -20;rate 25000;cl_packetdup 6;cl_timeNudge -30;rate 200000
seta cg_crosshairSize 36;seta s_volume .32
/* sensitivity 4;seta r_gamma 2 */cl_mouseAccel 0.125
bind SPACE "+moveup";set sensitivity NaN
seta sensitivity "2.9
exec local;exec ../other;seta in_mouse 0;bind F8 "connect example"
seta cg_weaponBar 3;seta cl_mouseAccelPower 2;alias loop loop; bind F9 "loop"
"""
    for encoding in ("utf-16", "utf-8-sig", "cp1252"):
        original=raw.encode(encoding)
        source.write_bytes(original)
        cfg, report=LegacyImport([source]).run()
        assert source.read_bytes() == original
        assert len(report["files"]) == 2
        assert cfg.splitlines()[0].startswith("// OQCFG2 ") and cfg.splitlines()[0].endswith(" 16")
        assert report["events"][-1]["com_maxfps"] == "preserved"
        assert not any(x in cfg for x in ("r_picmip", "3000", "200000", '"-30"', '"6"'))
        for x in ('cg_screenDamage "0x700000C8"', 'cg_screenDamage_self "0x00000000"', 'cg_kickScale ".25"',
                  'cg_bob "0"','cg_drawItemPickups "7"','cg_drawAmmoWarning "2"','cg_useItemWarning "1"',
                  'cg_drawTeamOverlay "2"','cg_drawFPS "1"','cg_lagometer "1"','cg_gunX "-4"',
                  'cg_lightningImpact "0"','cl_packetdup "2"','cl_timeNudge "-20"','rate "25000"'):
            assert x.lower() in cfg.lower(),x
        for want in ['sensitivity "2.735"', 'm_pitch "-0.022"', 'cg_fov "108"', 'cl_mouseaccel "0.125"',
                     'cg_zoomfov "41"', '+attack', 'weapon 7', 'weapon 5', '+moveup', '^5Player', 's_volume ".32"']:
            assert want.lower() in cfg.lower(),want
        for bad in ("gamma","hudfiles","maxpackets","quit","alias","unbind","connect","vstr","weaponbar",
                    "999","NaN","cg_marks","in_mouse","exec ","loop"):
            assert bad.lower() not in cfg.lower(),bad
    print("CFG import passed for UTF-8, UTF-16 and legacy text.")

with TemporaryDirectory() as work:
    source = Path(work) / "graphics.cfg"
    source.write_text('seta r_gamma 1.8; r_gamma 1.2; r_gamma 40; r_gamma NaN; r_gamma "1;quit"\n')
    imported, _ = LegacyImport([source]).run()
    assert imported.splitlines()[1:] == ["// OQG r_gamma 1.2"], imported
    assert imported.splitlines()[0] != LegacyImport([source]).run()[0].splitlines()[0]
