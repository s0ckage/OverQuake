#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Audit IBSP and material dependencies against an ordered OVA PK3 search path."""

from argparse import ArgumentParser
from collections import defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import re
from struct import Struct, error as StructError
from zipfile import BadZipFile, ZipFile


TOKENS = re.compile(r'//[^\n]*|/\*.*?\*/|"[^"\n]*"|[{}]|[^\s{}"]+', re.S)
IMAGE_SUFFIXES = (".tga", ".jpg", ".jpeg", ".png", ".pcx", ".bmp", ".dds", ".webp")
SOUND_SUFFIXES = (".wav", ".ogg", ".opus", ".mp3")
SKY_SIDES = ("rt", "lf", "bk", "ft", "up", "dn")
LAYERS = ("baseoa", "openvamparena")
BSP_HEADER = Struct("<4si34I")
BSP_SHADER = Struct("<64sii")
BSP_FOG = Struct("<64sii")
BSP_SURFACE = Struct("<12i12f2i")
LIGHTMAP_BYTES = 128 * 128 * 3
SURF_NODRAW = 0x80
IMAGE_COMMANDS = frozenset(("map", "clampmap", "mapcomp", "mapnocomp", "normalmap", "diffusemap",
                            "specularmap", "bumpmap", "glowmap", "implicitmap", "implicitblend", "implicitmask"))
ANIM_COMMANDS = frozenset(("animmap", "clampanimmap", "onetimeanimmap", "animmapcomp", "animmapnocomp"))
BUILTINS = frozenset(("$lightmap", "$deluxemap", "$whiteimage", "*white", "-"))


def normalized(path):
    return path.replace("\\", "/").casefold()


def cstring(data):
    return data.partition(b"\0")[0].decode("latin1")


@dataclass(frozen=True)
class Entry:
    archive: ZipFile
    member: object

    def read(self):
        return self.archive.read(self.member)

    def location(self):
        return f"{Path(self.archive.filename).name}!/{self.member.filename}"


class PakIndex:
    def __init__(self, archives, *, prefix=""):
        self.paths = defaultdict(list)
        for archive in archives:  # Highest priority first, as in FS_ListFiles.
            for entry in archive.infolist():
                path = normalized(entry.filename)
                if not entry.is_dir() and path.startswith(prefix):
                    self.paths[path[len(prefix):]].append(Entry(archive, entry))

    def entry(self, path):
        entries = self.paths.get(normalized(path))
        return entries[0] if entries else None

    def image(self, path):
        entry = self.entry(path)
        if entry:
            return entry
        suffix = PurePosixPath(path).suffix.casefold()
        base = path[:-len(suffix)] if suffix in IMAGE_SUFFIXES else path
        return next((entry for ext in IMAGE_SUFFIXES if (entry := self.entry(base + ext))), None)


def scan_tokens(data):
    text = data.decode("latin1").rstrip("\0")
    line, previous = 1, 0
    for match in TOKENS.finditer(text):
        line += text.count("\n", previous, match.start())
        value = match[0]
        if not value.startswith(("//", "/*")):
            yield value.strip('"'), line
        previous = match.end()
        line += value.count("\n")


def braced_records(data):
    tokens = iter(scan_tokens(data))
    for name, line in tokens:
        opening, _ = next(tokens, (None, line))
        if opening != "{":
            raise ValueError(f"expected '{{' for {name!r} at line {line}")
        depth, body = 1, []
        for token, at in tokens:
            if token == "{":
                depth += 1
            elif token == "}":
                depth -= 1
                if not depth:
                    break
            body.append((token, at))
        if depth:
            raise ValueError(f"unclosed material {name!r} at line {line}")
        yield name, body


def shader_dependencies(tokens):
    for position, (word, line) in enumerate(tokens):
        word = word.lower()
        after = position + 1
        if word in IMAGE_COMMANDS and after < len(tokens):
            yield "image", tokens[after][0]
        elif word in ANIM_COMMANDS:
            for image, at in tokens[after + 1:]:
                if at != line or image in ("{", "}"):
                    break
                yield "image", image
        elif word == "videomap" and after < len(tokens):
            yield "file", tokens[after][0]
        elif word == "skyparms" and after + 2 < len(tokens):
            for basename in (tokens[after][0], tokens[after + 2][0]):
                if basename not in BUILTINS:
                    for side in SKY_SIDES:
                        yield "image", f"{basename}_{side}"


def shader_index(paks):
    shaders, problems = defaultdict(list), []
    # The renderer gives .shaderx definitions precedence over .shader definitions.
    for extension in (".shaderx", ".shader"):
        for name, sources in paks.paths.items():
            if not name.startswith("scripts/") or not name.endswith(extension) or "/" in name[8:]:
                continue
            source = sources[0]
            try:
                for material, body in braced_records(source.read()):
                    shaders[normalized(material)].append((source, tuple(shader_dependencies(body)),
                                                          tuple(token for token, _ in body)))
            except ValueError as exc:
                problems.append(f"{source.location()}: {exc}")
    return shaders, problems


def map_world_index(archive):
    index = PakIndex([archive], prefix="mw/")
    shader = index.entry("world.shader")
    table = defaultdict(list)
    if shader:
        for name, body in braced_records(shader.read()):
            table[normalized(name)].append((shader, tuple(shader_dependencies(body)),
                                             tuple(token for token, _ in body)))
    return index, table


def read_bsp(data):
    magic, version, *table = BSP_HEADER.unpack_from(data)
    if magic != b"IBSP" or version not in (46, 47):
        raise ValueError(f"unsupported map format {magic!r} v{version}")
    if any(offset + size > len(data) or size and offset < BSP_HEADER.size
           for offset, size in zip(table[::2], table[1::2])):
        raise ValueError("IBSP lump extends outside the map")
    lumps = [memoryview(data)[o:o + n] for o, n in zip(table[::2], table[1::2])]
    shaders = list(BSP_SHADER.iter_unpack(lumps[1]))
    faults = []
    if len(lumps[14]) % LIGHTMAP_BYTES:
        faults.append("lightmap lump has an incomplete image")
    lightmaps, used, invalid = len(lumps[14]) // LIGHTMAP_BYTES, set(), set()
    for row in BSP_SURFACE.iter_unpack(lumps[13]):
        shader, _, surface = row[:3]
        if not 0 <= shader < len(shaders) or surface not in (1, 2, 3, 4):
            invalid.add((shader, surface))
            continue
        if not shaders[shader][1] & SURF_NODRAW:
            used.add(cstring(shaders[shader][0]))
            lightmap = row[7]
            if surface in (1, 2) and lightmap >= lightmaps:
                faults.append(f"invalid lightmap index {lightmap} in {cstring(shaders[shader][0])}")
    faults.extend(f"invalid surface material/type {shader}/{surface}" for shader, surface in sorted(invalid))
    used.update(cstring(fog[0]) for fog in BSP_FOG.iter_unpack(lumps[12]))
    entities = [token for token, _ in scan_tokens(lumps[0].tobytes())]
    assets = set()
    for position, token in enumerate(entities[:-1]):
        value = entities[position + 1]
        if value.startswith("*"):
            continue
        if token in ("model", "model2") and value.lower().startswith("models/"):
            assets.add(("model", value))
        elif token in ("noise", "sound", "music") and value:
            for name in value.split():
                if name not in ("0", "1", "{", "}"):
                    assets.add(("audio", name))
        elif token in ("targetShaderName", "targetShaderNewName") and value:
            used.add(value)
    return used, assets, lightmaps, sorted(set(faults))


def map_result(bsp, paks, shader_tables):
    used, assets, lightmaps, faults = read_bsp(bsp.read())
    missing, spelling, overlaps, models = set(), set(), {}, []
    for name in sorted(used - {""}):
        selected = next((items for table in shader_tables if (items := table.get(normalized(name)))), ())
        if selected:
            if len(selected) > 1 and any(row[2] != selected[0][2] for row in selected[1:]):
                overlaps[name] = list(dict.fromkeys(row[0].location() for row in selected))
            assets.update(selected[0][1])
        elif name not in BUILTINS:
            assets.add(("image", name))
    for kind, path in sorted(assets):
        if path in BUILTINS:
            continue
        if kind == "image":
            entry = next((row for index in paks if (row := index.image(path))), None)
        else:
            entry = next((row for index in paks if (row := index.entry(path))), None)
            if kind == "audio" and entry is None:
                base = str(PurePosixPath(path).with_suffix(""))
                entry = next((row for index in paks for suffix in SOUND_SUFFIXES
                              if (row := index.entry(base + suffix))), None)
        if entry is None:
            missing.add(f"{kind}: {path}")
        elif normalized(path) == normalized(entry.member.filename) and path != entry.member.filename:
            spelling.add(f"{path} -> {entry.location()}")
        if kind == "model" and entry is not None:
            models.append(entry.location())
    return {"bsp": bsp.location(), "materials": len(used), "lightmaps": lightmaps,
            "models": sorted(models), "invalid": faults, "missing": sorted(missing),
            "case": sorted(spelling), "overridden_shaders": overlaps}


def audit(roots, maps, *, ql=None):
    with ExitStack() as stack:
        packs = []
        for game in reversed(LAYERS):
            for root in reversed(roots):
                packs.extend(sorted((root / game).glob("*.pk3"), key=lambda p: p.name.casefold(), reverse=True))
        index = PakIndex([stack.enter_context(ZipFile(path)) for path in packs])
        stock = PakIndex([stack.enter_context(ZipFile(ql))]) if ql else PakIndex([])
        normal_shaders, parse_errors = shader_index(index)
        stock_shaders, stock_errors = shader_index(stock)
        world_materials = {}
        results = {}
        for name in maps:
            path = f"maps/{name}.bsp"
            try:
                bsp, local = index.entry(path), stock.entry(path)
                layers, tables = (index,), (normal_shaders,)
                if bsp and Path(bsp.archive.filename).name.casefold().startswith("map_qlstock_"):
                    if bsp.archive not in world_materials:
                        world_materials[bsp.archive] = map_world_index(bsp.archive)
                    world, definitions = world_materials[bsp.archive]
                    if definitions:
                        layers, tables = (world, index), (definitions, normal_shaders)
                published = None if bsp is None else map_result(bsp, layers, tables)
                use_stock = ql and local and (bsp is None or (bsp.member.CRC, bsp.member.file_size) ==
                                               (local.member.CRC, local.member.file_size))
                prepared = (map_result(bsp or local, (stock, index), (stock_shaders, normal_shaders))
                            if use_stock and len(layers) == 1 else published)
                results[name] = {"oa": published, "ql_map_materials": prepared}
            except (BadZipFile, StructError, ValueError, OSError) as exc:
                results[name] = {"error": str(exc)}
        return {"pk3s": len(packs), "shader_parse_errors": parse_errors,
                "ql_shader_parse_errors": stock_errors, "maps": results}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--layer", type=Path, action="append", required=True, help="Install roots, lowest priority first")
    parser.add_argument("--vote-list", type=Path, required=True)
    parser.add_argument("--local-ql", type=Path, help="Installed base game stock PK3, used only locally")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    names = dict.fromkeys(line.split("//", 1)[0].strip() for line in args.vote_list.read_text(encoding="utf-8-sig").splitlines())
    names.pop("", None)
    if not names or any(not re.fullmatch(r"[A-Za-z0-9_.+\-]+", name) for name in names):
        parser.error("expected a vote list with one map ID per line")
    result = audit(args.layer, names, ql=args.local_ql)
    with args.report.open("x", encoding="utf-8") as report:
        json.dump(result, report, indent=2, ensure_ascii=False)
        report.write("\n")


if __name__ == "__main__":
    main()
