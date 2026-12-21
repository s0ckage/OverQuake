#!/usr/bin/env python3
"""Prepare private HQ MD3 companions from the owner-supplied model archives."""
from argparse import ArgumentParser
from collections import Counter
from contextlib import ExitStack
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import struct
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HEADER = struct.Struct("<4si64s9i")
SURFACE = struct.Struct("<4s64s10i")
FACE = struct.Struct("<3i")
FRAME_BYTES, TAG_BYTES, UV_BYTES, POINT_BYTES = 56, 112, 8, 8
MAX_MODEL_BYTES = 64 * 1024 * 1024
MAX_SURFACE_VERTS, MAX_SURFACE_TRIANGLES = 999, 1999
MODEL_PATH = re.compile(r"models/(players|weapons2)/[a-z0-9_-]+/[a-z0-9_-]+\.md3")


@dataclass(frozen=True)
class Model:
    header: tuple
    frames: bytes
    tags: bytes
    surfaces: list


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_model(raw):
    require(HEADER.size <= len(raw) <= MAX_MODEL_BYTES, "MD3 size outside bounds")
    header = HEADER.unpack_from(raw)
    ident, version, _, _, frames, tags, count, _, frame, tag, start, end = header
    require(ident == b"IDP3" and version == 15 and end == len(raw), "Invalid MD3 header")
    require(1 <= frames <= 1024 and 0 <= tags <= 16 and 0 <= count <= 32, "MD3 limits exceeded")
    require(HEADER.size <= frame <= tag <= start <= end, "Invalid MD3 section offsets")
    require(frame + frames * FRAME_BYTES <= tag and tag + frames * tags * TAG_BYTES <= start,
            "Truncated MD3 frame or tag table")
    surfaces = []
    cursor = start
    for _ in range(count):
        require(cursor + SURFACE.size <= end, "Truncated MD3 surface")
        item = SURFACE.unpack_from(raw, cursor)
        magic, name, _, frame_count, shaders, vertices, triangles, tri, shader, st, xyz, length = item
        require(magic == b"IDP3" and b"\0" in name and frames == frame_count,
                "Invalid MD3 surface header")
        require(0 <= shaders <= 256 and 0 <= vertices <= 65536 and 0 <= triangles <= 65536,
                "Invalid MD3 surface count")
        tables = sorted(
            (offset, offset + size) for offset, size in (
                (tri, FACE.size * triangles), (shader, 68 * shaders),
                (st, UV_BYTES * vertices), (xyz, POINT_BYTES * vertices * frames),
            ) if size
        )
        require(SURFACE.size <= length <= end - cursor
                and all(SURFACE.size <= left <= right <= length for left, right in tables)
                and all(first[1] <= second[0] for first, second in zip(tables, tables[1:])),
                "Invalid or overlapping MD3 surface tables")
        surface = raw[cursor:cursor + length]
        faces = tuple(FACE.iter_unpack(surface[tri:tri + FACE.size * triangles]))
        require(all(0 <= min(face) <= max(face) < vertices for face in faces), "Bad MD3 triangle index")
        surfaces.append((item, surface, faces))
        cursor += length
    require(cursor == end, "MD3 surface end mismatch")
    return Model(header, raw[frame:frame + frames * FRAME_BYTES],
                 raw[tag:tag + frames * tags * TAG_BYTES], surfaces)


def partitions(faces):
    mapping, remapped = {}, []
    for face in faces:
        required = len(set(face).difference(mapping))
        if (len(remapped) == MAX_SURFACE_TRIANGLES
                or len(mapping) + required > MAX_SURFACE_VERTS):
            yield tuple(mapping), remapped
            mapping, remapped = {}, []
        remapped.append(tuple(mapping.setdefault(vertex, len(mapping)) for vertex in face))
    if remapped:
        yield tuple(mapping), remapped


def subset(data, start, size, indices):
    return b"".join(data[start + vertex * size:start + (vertex + 1) * size] for vertex in indices)


def split_surface(header, raw, faces):
    magic, name, flags, frames, shaders, count, triangles, _, shader, st, xyz, _ = header
    require(count > 0 and triangles > 0, "HQ surface must have renderable geometry")
    if count <= MAX_SURFACE_VERTS and triangles <= MAX_SURFACE_TRIANGLES:
        groups = ((range(count), faces),)
    else:
        groups = partitions(faces)
    material = raw[shader:shader + shaders * 68]
    parts = []
    for indices, remapped in groups:
        triangle_bytes = b"".join(FACE.pack(*face) for face in remapped)
        texcoords = subset(raw, st, UV_BYTES, indices)
        points = b"".join(
            subset(raw, xyz + frame * count * POINT_BYTES, POINT_BYTES, indices)
            for frame in range(frames)
        )
        shader_offset = SURFACE.size + len(triangle_bytes)
        st_offset = shader_offset + len(material)
        xyz_offset = st_offset + len(texcoords)
        part = SURFACE.pack(
            magic, name, flags, frames, shaders, len(indices), len(remapped),
            SURFACE.size, shader_offset, st_offset, xyz_offset, xyz_offset + len(points),
        )
        parts.append(part + triangle_bytes + material + texcoords + points)
    return parts


def compile_companion(authored, stock, align_weapon_tags):
    require(authored.header[4] == stock.header[4], "Animation frame count differs from stock")
    require(align_weapon_tags or authored.tags == stock.tags, "Player attachment frames differ from stock")
    compiled = [part for surface in authored.surfaces for part in split_surface(*surface)]
    require(0 < len(compiled) <= 32, "MD3 output surface limit exceeded")
    header = list(authored.header)
    header[5:7] = [stock.header[5], len(compiled)]
    header[8] = HEADER.size
    header[9] = header[8] + len(authored.frames)
    header[10] = header[9] + len(stock.tags)
    header[11] = header[10] + sum(map(len, compiled))
    return HEADER.pack(*header) + authored.frames + stock.tags + b"".join(compiled)


def index_base(stack, base, provider):
    if provider == "quake-live":
        paths = [base / "baseq3" / "pak00.pk3"]
        require(paths[0].is_file(), "Expected baseq3/pak00.pk3 under the local base game installation")
    else:
        paths = [
            path for directory in ("baseoa", "openvamparena")
            for path in sorted((base / directory).glob("*.pk3"), key=lambda name: name.name.casefold())
        ]
    index = {}
    for path in paths:
        package = stack.enter_context(ZipFile(path))
        index.update({
            entry.filename.casefold(): (package, entry)
            for entry in package.infolist()
            if MODEL_PATH.fullmatch(entry.filename.casefold())
        })
    return index


def read_entry(package, entry):
    require(entry.file_size <= MAX_MODEL_BYTES, "MD3 entry exceeds the byte limit")
    with package.open(entry) as data:
        return data.read(MAX_MODEL_BYTES + 1)


def write_entry(package, name, data, binding=b""):
    entry = ZipInfo(name)
    entry.comment = binding
    entry.compress_type = ZIP_DEFLATED
    package.writestr(entry, data)


def prepare(args):
    records, seen = [], set()
    with ExitStack() as stack:
        base = index_base(stack, args.base, args.provider)
        with tempfile.NamedTemporaryFile(dir=args.output.parent, prefix=".ova-hq-", delete=False) as handle:
            pending = Path(handle.name)
        try:
            with ZipFile(pending, "w") as output:
                for archive, family in ((args.players, "players"), (args.weapons, "weapons2")):
                    if archive is None:
                        continue
                    with ZipFile(archive) as authored:
                        for entry in sorted(authored.infolist(), key=lambda item: item.filename.casefold()):
                            source_path = entry.filename.casefold()
                            if not MODEL_PATH.fullmatch(source_path) or not source_path.startswith(f"models/{family}/"):
                                continue
                            if source_path.endswith(("_1.md3", "_2.md3")):
                                continue
                            stock_path = source_path
                            if family == "players":
                                stock_path = re.sub(r"_hq/", "/", stock_path, count=1)
                            record = {"archive": archive.name, "source": source_path, "stock": stock_path}
                            records.append(record)
                            try:
                                require(stock_path not in seen, "Duplicate companion route")
                                require(stock_path in base, "No matching model in the base install")
                                authored_data = read_entry(authored, entry)
                                stock_package, stock_entry = base[stock_path]
                                stock_data = read_entry(stock_package, stock_entry)
                                original = load_model(authored_data)
                                stock = load_model(stock_data)
                                companion = compile_companion(original, stock, family == "weapons2")
                                name = stock_path.removesuffix(".md3") + "_hq.md3"
                                if args.provider == "quake-live" and family == "weapons2":
                                    name = "ova/ql/" + name
                                require(len(name) < 64, "Companion path exceeds MAX_QPATH")
                                binding = b""
                                if args.provider == "quake-live":
                                    binding = f"ova-hq-v1:{stock_entry.CRC:08x}:{stock_entry.file_size}".encode("ascii")
                                write_entry(output, name, companion, binding)
                                seen.add(stock_path)
                                record.update({
                                    "result": "prepared", "path": name,
                                    "tag_table_replaced": original.tags != stock.tags,
                                    "source_sha256": sha256(authored_data).hexdigest(),
                                    "stock_sha256": sha256(stock_data).hexdigest(),
                                    "sha256": sha256(companion).hexdigest(),
                                    "stock_archive": Path(base[stock_path][0].filename).name,
                                    "frames": stock.header[4],
                                    "tags": stock.header[5],
                                    "stock_surfaces": len(stock.surfaces),
                                    "output_surfaces": HEADER.unpack_from(companion)[6],
                                })
                            except ValueError as error:
                                record.update(result="excluded", reason=str(error))
                if not seen:
                    print(json.dumps(dict(Counter(item.get("reason") for item in records)), sort_keys=True))
                    raise ValueError("No compatible HQ companions")
                manifest = {
                    "schema": 1, "scope": "private owner-model QA",
                    "provider": args.provider, "models": records,
                }
                write_entry(output, "ova-hq-models.json", json.dumps(manifest, indent=2))
            with ZipFile(pending) as check:
                require(check.testzip() is None, "Prepared package CRC check failed")
            os.link(pending, args.output)
        finally:
            pending.unlink()
    print(json.dumps(dict(Counter(item["result"] for item in records)), sort_keys=True))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="Base install to supply the stock MD3s")
    parser.add_argument("output", type=Path, help="New private PK3 path")
    parser.add_argument("--provider", choices=("openarena", "quake-live"), default="openarena",
                        help="Stock provider. Use quake-live only for local derived assets.")
    parser.add_argument("--players", type=Path)
    parser.add_argument("--weapons", type=Path)
    options = parser.parse_args()
    if not options.players and not options.weapons:
        parser.error("Supply at least one owner model archive.")
    prepare(options)

