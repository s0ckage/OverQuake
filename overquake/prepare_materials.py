# SPDX-License-Identifier: GPL-2.0-or-later
"""Build local, versioned auxiliary maps from selected base game textures."""
import argparse
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
from zipfile import ZipFile

from PIL import Image, ImageChops, ImageFilter, __version__ as pillow_version

SCHEMA = 3
MATERIALS = {
    "metal": (0.45, 0.9),
    "stone": (0.82, 0.0),
    "wood": (0.72, 0.0),
    "concrete": (0.88, 0.0),
    "unclassified": (0.65, 0.0),
}


def material_for(member, overrides):
    terms = set(re.split(r"[^a-z]+", member.lower()))
    stem = PurePosixPath(member).stem.lower()
    category = next((name for name in MATERIALS if name in terms or stem.startswith(name)), "unclassified")
    rule = overrides.get(member, {})
    category = rule.get("class", category)
    if category not in MATERIALS:
        raise ValueError(f"Unknown material class {category}")
    roughness, metallic = MATERIALS[category]
    value = {"class": category, "roughness": rule.get("roughness", roughness),
             "metallic": rule.get("metallic", metallic),
             "dielectric_f0": rule.get("dielectric_f0", 0.04),
             "normal_strength": rule.get("normal_strength", 1.0)}
    for name, limit in (("roughness", 1), ("metallic", 1), ("dielectric_f0", 0.16), ("normal_strength", 4)):
        number = value[name]
        if type(number) not in (int, float) or not 0 <= number <= limit:
            raise ValueError(f"{member}: {name} must be in [0, {limit}]")
    return value


def tangent_normals(height, strength):
    width, rows = height.size
    samples = height.tobytes()
    output = bytearray(3 * len(samples))
    for y in range(rows):
        upper = ((y - 1) % rows) * width
        lower = ((y + 1) % rows) * width
        row = y * width
        for x in range(width):
            dx = (samples[row + (x - 1) % width] - samples[row + (x + 1) % width]) * strength / 255
            dy = (samples[lower + x] - samples[upper + x]) * strength / 255
            inv = 1 / math.sqrt(dx * dx + dy * dy + 1)
            index = 3 * (row + x)
            output[index] = round((dx * inv + 1) * 127.5)
            output[index + 1] = round((dy * inv + 1) * 127.5)
            output[index + 2] = round((inv + 1) * 127.5)
    return Image.frombytes("RGB", height.size, bytes(output))


def write_maps(output, source, rule):
    with Image.open(BytesIO(source)) as original:
        if original.width * original.height > 4096 * 4096:
            raise ValueError("Texture exceeds the local processing size limit")
        height = original.convert("L").filter(ImageFilter.GaussianBlur(1.0))
    detail = ImageChops.subtract(height.filter(ImageFilter.GaussianBlur(4.0)), height)
    ao = detail.point(lambda value: max(160, 255 - value))
    levels = []
    size = height.size
    while True:
        index = len(levels)
        level_height = height.resize(size, Image.Resampling.LANCZOS)
        level_ao = ao.resize(size, Image.Resampling.LANCZOS)
        normal = tangent_normals(level_height, rule["normal_strength"])
        orm = Image.merge("RGBA", (level_ao, Image.new("L", size, round(255 * rule["roughness"])),
                                   Image.new("L", size, round(255 * rule["metallic"])), level_height))
        normal_name = f"normal-{index}.dds"
        orm_name = f"ormh-{index}.dds"
        normal.save(output / normal_name, pixel_format="BC5")
        orm.save(output / orm_name, pixel_format="DXT5")
        if index == 0:
            normal.save(output / "normal-preview.png")
            # Opaque alpha is the legacy 0.04 F0. Alpha 0 is reserved for
            # the renderer fallback. The remaining range encodes 0..0.16.
            packed_normal = normal.convert("RGBA")
            alpha = 128 + round(126 * rule["dielectric_f0"] / 0.16)
            packed_normal.putalpha(alpha)
            packed_normal.save(output / "normal-runtime.png")
            orm.save(output / "ormh-runtime.png")
            height.save(output / "height-preview.png")
        levels.append({"width": size[0], "height": size[1], "normal": normal_name, "ormh": orm_name})
        if size == (1, 1):
            return levels
        size = tuple(max(1, length // 2) for length in size)


def process(archive, member, cache, overrides):
    name = PurePosixPath(member)
    if (name.as_posix() != member or not member.startswith("textures/") or ".." in name.parts
            or name.suffix.lower() not in {".tga", ".jpg", ".jpeg", ".png"}):
        raise ValueError(f"Unsupported texture path: {member}")
    info = archive.getinfo(member)
    if info.file_size > 32 * 1024 * 1024:
        raise ValueError(f"Archive entry too large: {member}")
    source = archive.read(info)
    rule = material_for(member, overrides)
    material = {"schema": SCHEMA, "source": member, "sha256": hashlib.sha256(source).hexdigest(),
                "parameters": rule, "pillow": pillow_version, "heuristic": True}
    key = hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()
    destination = cache / key
    if (destination / "material.json").is_file():
        return {"cache_hit": True, "path": str(destination), **material}

    with tempfile.TemporaryDirectory(prefix="oq-material-", dir=cache) as scratch:
        entry = Path(scratch) / "entry"
        entry.mkdir()
        material["mips"] = write_maps(entry, source, rule)
        (entry / "material.json").write_text(json.dumps(material, indent=2), encoding="utf-8")
        try:
            entry.rename(destination)
        except FileExistsError:
            if not (destination / "material.json").is_file():
                raise
    return {"cache_hit": False, "path": str(destination), **material}


def publish(entry, profile):
    """Stage lossless upload inputs for the Vulkan preview into one local profile."""
    source = Path(entry["path"])
    relative = PurePosixPath(entry["source"]).relative_to("textures")
    base = profile / "baseqz" / "oqmat"
    destination = (base / Path(*relative.parts)).resolve()
    if not destination.is_relative_to(base.resolve()):
        raise ValueError("Material target escapes the local profile")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="oq-publish-", dir=destination.parent) as scratch:
        for name, suffix in (("normal-runtime.png", ".n.png"), ("ormh-runtime.png", ".m.png")):
            temporary = Path(scratch) / name
            shutil.copyfile(source / name, temporary)
            temporary.replace(destination.with_name(destination.name + suffix))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("retail", type=Path, help="Local base game installation")
    parser.add_argument("textures", nargs="+", help="Exact archive names beginning with textures/")
    parser.add_argument("--overrides", type=Path, help="JSON object keyed by archive texture names")
    parser.add_argument("--bind-profile", type=Path, help="Stage preview maps into an OVERQUAKE profile")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    profile = args.bind_profile.resolve() if args.bind_profile else None
    if profile and not any(profile.is_relative_to(root / directory) for directory in ("profiles", "tests")):
        parser.error("The bind profile must be inside OVERQUAKE profiles or tests.")
    overrides = json.loads(args.overrides.read_text(encoding="utf-8")) if args.overrides else {}
    cache = root / "cache" / "materials"
    cache.mkdir(parents=True, exist_ok=True)
    with ZipFile(args.retail / "baseq3" / "pak00.pk3") as archive:
        for member in args.textures:
            result = process(archive, member, cache, overrides)
            if profile:
                publish(result, profile)
            print(json.dumps(result))


if __name__ == "__main__":
    main()
