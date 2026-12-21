# SPDX-License-Identifier: GPL-2.0-or-later
"""Pack the tracked client resources for an OverQuake build."""
import argparse
from pathlib import Path
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    resources = Path(__file__).resolve().parents[1] / "content/pak01"
    with zipfile.ZipFile(args.output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(resources.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(resources).as_posix())


if __name__ == "__main__":
    main()
