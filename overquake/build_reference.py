# SPDX-License-Identifier: GPL-2.0-or-later
"""Write a separate searchable command index from this engine's help tables."""
from pathlib import Path
import argparse
import json
import re

def commands(source):
    result = {}
    for stem, kind in (("cmd", "Command"), ("cvar", "CVAR")):
        text = (source / (stem + "_help.c")).read_text(encoding="utf-8")
        for match in re.finditer(r'^\s*\{"([+\-a-zA-Z_0-9]+)",\s*(.+)', text, re.M):
            name, rest = match.groups()
            message = " ".join(re.findall(r'"((?:[^"\\]|\\.)*)"', rest)).replace(r'\"', '"').strip()
            if message:
                result[name] = [kind, message[:260]]
    return dict(sorted(result.items(), key=lambda pair: pair[0].casefold()))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    ref = commands(Path(__file__).resolve().parents[1] / "code/qcommon")
    args.output.write_text(json.dumps(ref, ensure_ascii=False), encoding="utf-8")
