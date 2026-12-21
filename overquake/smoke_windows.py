# SPDX-License-Identifier: GPL-2.0-or-later
"""Run short Windows startup checks against a staged OVERQUAKE client."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from import_cfg import LegacyImport


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("retail", type=Path)
    args = parser.parse_args()
    retail = args.retail.resolve(strict=True)
    if not (retail / "baseq3" / "pak00.pk3").is_file():
        parser.error("The retail path must contain baseq3/pak00.pk3.")
    root = Path(__file__).resolve().parents[2]
    engine = root / "engines" / "quakezero"
    output = Path(tempfile.mkdtemp(prefix="windows-smoke-", dir=root / "tests"))
    profile = output / "profile"
    game = profile / "baseqz"
    game.mkdir(parents=True)
    imported = output / "legacy.cfg"
    imported.write_text('seta com_maxfps 125; seta r_swapInterval 1\n'
                        'seta sensitivity 7\nbind SPACE "+moveup"\n', encoding="utf-8")
    contents, import_evidence = LegacyImport([imported]).run()
    (game / "oq-import.cfg").write_text(contents, encoding="utf-8")
    assert contents.startswith("// OQCFG2 ") and "com_maxfps" not in contents and "r_swapInterval" not in contents
    assert 'seta sensitivity "7"' in contents and 'bind "SPACE" "+moveup"' in contents

    cases = [
        ("fresh-vulkan", "vulkan", "0", []),
        ("legacy-import", "vulkan", "0", ["+exec", "oq-import.cfg"]),
        ("legacy-250x", "opengl2", "250x", ["+set", "com_maxfps", "250x"]),
        ("set-360", "opengl1", "360", ["+seta", "com_maxfps", "360"]),
        ("persist-360", "opengl1", "360", []),
        ("import-with-saved-360", "opengl1", "360", ["+exec", "oq-import.cfg"]),
        ("reset-unlimited", "vulkan", "0", ["+seta", "com_maxfps", "0"]),
    ]
    results = []
    for name, renderer, expected, settings in cases:
        log = game / "qconsole.log"
        log.unlink(missing_ok=True)
        command = [
            str(engine / "quakezero.x86_64.exe"),
            "+set", "fs_basepath", str(engine), "+set", "fs_homepath", str(profile),
            "+set", "fs_steampath", str(retail), "+set", "fs_skipWorkshop", "1",
            "+set", "net_enabled", "0", "+set", "com_ignoreCrash", "1",
            "+set", "r_fullscreen", "0", "+set", "r_mode", "3",
            "+set", "cl_renderer", renderer, "+set", "logfile", "2",
            *settings, "+wait", "10", "+echo", "OQ_BEGIN", "+com_maxfps",
            "+r_swapInterval", "+oq_usercmdStats", "+echo", "OQ_END", "+quit",
        ]
        try:
            code = subprocess.run(command, cwd=engine, timeout=20, check=False,
                                  env={**os.environ, "QUAKEZERO_LAUNCHER": "1"}).returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
        content = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        (output / f"{name}.log").write_text(content, encoding="utf-8")
        section = content.partition("OQ_BEGIN")[2].partition("OQ_END")[0]
        section = re.sub(r"\^[0-9]", "", section)
        fps = re.findall(r'com_maxfps" is:"([^"]+)"', section)
        swap = re.findall(r'r_swapInterval" is:"([^"]+)"', section)
        renderer_loaded = re.findall(r'Trying to load "(opengl[12]|vulkan)x86_64\.dll"', content)
        numeric = re.findall(r"OQ usercmd: com_maxfps=\S+ numeric=(\d+) ", section)
        expected_numeric = "0" if expected == "250x" else expected
        passed = (code == 0 and fps == [expected] and numeric == [expected_numeric]
                  and swap == ["0"] and renderer_loaded[-1:] == [renderer])
        results.append(dict(case=name, exit=code, renderer=renderer_loaded, fps=fps, numeric_fps=numeric, swap=swap, passed=passed))
        if code == "timeout":
            break
    (output / "results.json").write_text(
        json.dumps({"cases": results, "import": import_evidence}, indent=2), encoding="utf-8")
    print(output / "results.json")
    return 0 if len(results) == len(cases) and all(item["passed"] for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
