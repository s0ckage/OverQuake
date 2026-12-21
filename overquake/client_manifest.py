# SPDX-License-Identifier: GPL-2.0-or-later
"""Run on a clean staging tree before archive creation and any outer checksums."""
import argparse
import hashlib
import json
from pathlib import Path
from update_client import PROJECT, VERSION, MANIFEST


def write_manifest(root, platform):
    files = {}
    for file in sorted(root.rglob("*")):
        if file.is_symlink():
            raise ValueError(f"Link in staging tree: {file}")
        if not file.is_file():
            continue
        name = file.relative_to(root).as_posix()
        if name == MANIFEST:
            continue
        if name.split("/")[0].lower() in {"profiles", ".git", "__pycache__"} or file.name.lower() == "pak00.pk3":
            raise ValueError(f"Unexpected local file: {name}")
        digest = hashlib.sha256()
        with file.open("rb") as data:
            for block in iter(lambda: data.read(524288), b""):
                digest.update(block)
        files[name] = digest.hexdigest()
    if not files:
        raise ValueError("Empty staging tree")
    result = dict(project=PROJECT, platform=platform, version=VERSION, files=files)
    path = root / MANIFEST
    path.parent.mkdir(exist_ok=True)
    path.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("platform", choices=["Windows", "Linux"])
    args = parser.parse_args()
    write_manifest(args.root, args.platform)
