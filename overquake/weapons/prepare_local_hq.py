#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate private Steam HQ companions from the local MD3s."""

from argparse import ArgumentParser
from collections import Counter
from functools import lru_cache, partial
from hashlib import sha256
import json
import math
import re
from pathlib import Path
from struct import Struct
from zipfile import BadZipFile, ZipFile
from zlib import error as CompressionError

from prepare_hq_models import (
    FACE, HEADER, SURFACE, compile_companion, load_model, read_entry, require,
)


VERTEX = Struct("<3hH")
UV = Struct("<2f")
CACHE = "cache/ova/ql/hq-models-v1.pk3"
MANIFEST = "ova-hq-models.json"
MAX_CACHE_MEMBER = 32 * 1024 * 1024
# The QL core weapons selected by OVA_WeaponModelPath. The hand MD3s
# supply attachment transforms and have no visible geometry.
WEAPON_PARTS = (
    ("gauntlet", ""), ("gauntlet", "_barrel"), ("shotgun", ""),
    ("machinegun", ""), ("machinegun", "_barrel"), ("grenadel", ""),
    ("rocketl", ""), ("lightning", ""), ("railgun", ""), ("plasma", ""),
    ("bfg", ""), ("bfg", "_barrel"), ("grapple", ""),
)


@lru_cache(maxsize=65536)
def normal(value):
    angle = math.tau * (value >> 8) / 256
    polar = math.tau * (value & 255) / 256
    return math.cos(angle) * math.sin(polar), math.sin(angle) * math.sin(polar), math.cos(polar)


def midpoint(a, b, interior, bounds):
    first, second = normal(a[3]), normal(b[3])
    delta = tuple(b[i] - a[i] for i in range(3))
    center = [(a[i] + b[i]) * .5 for i in range(3)]
    direction = tuple(x + y for x, y in zip(first, second))
    if interior and sum(x * y for x, y in zip(first, second)) >= .75:
        # Smooth only shared, similarly shaded edges. UV seams and surface
        # boundaries retain the linear midpoint on every animation frame.
        distance_a = sum(d * n for d, n in zip(delta, first))
        distance_b = sum(d * n for d, n in zip(delta, second))
        for i, (low, high) in enumerate(bounds):
            correction = .125 * (distance_b * second[i] - distance_a * first[i])
            center[i] = min(high, max(low, center[i] + min(8, max(-8, correction))))
    x, y, z = direction
    if x*x + y*y + z*z < 1e-8:
        encoded = a[3]
    else:
        angle = round(math.atan2(y, x) * 256 / math.tau) & 255
        polar = round(math.atan2(math.hypot(x, y), z) * 256 / math.tau) & 255
        encoded = angle * 256 + polar
    return VERTEX.pack(*(round(v) for v in center), encoded)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def difference(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def unit(vector):
    size = math.sqrt(dot(vector, vector))
    return tuple(x / size for x in vector) if size else (0., 0., 0.)


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y*w-z*v, z*u-x*w, x*v-y*u


def face_normal(a, b, c):
    return unit(cross(difference(b, a), difference(c, a)))


def curvature_offset(a, b, weapon):
    # For radial normals the chord sagitta is r*(1-cos(theta/2)).
    # Project the chord onto the normal change to remove axial travel.
    left, right = normal(a[3]), normal(b[3])
    cosine = dot(left, right)
    if not .50 < cosine < .998:
        return (0., 0., 0.)
    change = difference(right, left)
    projected = dot(difference(b, a), unit(change))
    chord = math.dist(a[:3], b[:3])
    if weapon and abs(projected) < .92 * chord:
        return (0., 0., 0.)
    half_cos = math.sqrt((1 + cosine) * .5)
    distance = projected * math.sqrt((1 - cosine) * .5) / (2 * (1 + half_cos))
    return tuple(distance * n for n in unit(tuple(x+y for x, y in zip(left, right))))


def adaptive_edges(info, data, faces, weapon):
    count = info[5]
    stream = memoryview(data)[info[10]:info[11]]
    stride = count * VERTEX.size
    first = list(VERTEX.iter_unpack(stream[:stride]))
    # UV duplicates may share geometry only if position AND shading agree
    # throughout the animation. Keep their original indices and UVs separate.
    duplicate = Counter(first)
    identity = []
    for index, vertex in enumerate(first):
        if duplicate[vertex] == 1:
            identity.append(index)
        else:
            offset = index * VERTEX.size
            identity.append(b"".join(stream[f+offset:f+offset+VERTEX.size]
                                     for f in range(0, len(stream), stride)))
    sides = {}
    for face in faces:
        direction = face_normal(*(first[i] for i in face))
        for a, b in zip(face, face[1:]+face[:1]):
            key = frozenset((identity[a], identity[b]))
            sides.setdefault(key, []).append((min(a,b), max(a,b), direction))
    selected = set()
    for neighbors in sides.values():
        if len(neighbors) != 2:
            continue
        (a, b, na), (_, _, nb) = neighbors
        # Exclude hard folds, collapsed triangles and coplanar interior diagonals.
        alignment = dot(na, nb)
        if not .50 < alignment < .9998:
            continue
        offset = curvature_offset(first[a], first[b], weapon)
        if dot(offset, offset) >= 1.:  # one representable MD3 position increment
            selected.update((lo, hi) for lo, hi, _ in neighbors)
    return selected


def refined_faces(face, indices):
    a, b, c = face
    mids = [indices.get(tuple(sorted(pair))) for pair in ((a,b),(b,c),(c,a))]
    number = sum(i is not None for i in mids)
    if number == 0:
        return (face,)
    if number == 3:
        x, y, z = mids
        return ((a,x,z),(x,b,y),(z,y,c),(x,y,z))
    for rotation in range(3):
        a,b,c = face[rotation:] + face[:rotation]
        x,y,z = mids[rotation:] + mids[:rotation]
        if x is not None and z is None:
            if number == 1:
                return ((a,x,c),(x,b,c))
            return ((x,b,y),(a,x,y),(a,y,c))
    raise ValueError("Invalid adaptive edge mask")


def curvature_vertex(left, right, weapon):
    offset = curvature_offset(left, right, weapon)
    position = tuple(round((left[i] + right[i]) * .5 + offset[i]) for i in range(3))
    require(all(-32768 <= value <= 32767 for value in position), "HQ midpoint outside MD3 range")
    return position


def normal_curve(start, end, indices):
    """Quadratic Bernstein coefficients of the lerped triangle's area vector."""
    a, b, c = (start[i] for i in indices)
    d, e, f = (end[i] for i in indices)
    first, second = difference(b, a), difference(c, a)
    next_first, next_second = difference(e, d), difference(f, d)
    mixed = cross(first, next_second), cross(next_first, second)
    return cross(first, second), tuple((x + y) * .5 for x, y in zip(*mixed)), cross(next_first, next_second)


def positive_curve(coefficients, depth=4):
    if min(coefficients) > 0.:
        return True
    if depth == 0 or coefficients[0] <= 0. or coefficients[-1] <= 0.:
        return False
    left, right = [], []
    row = coefficients
    while row:
        left.append(row[0])
        right.append(row[-1])
        row = [(a + b) * .5 for a, b in zip(row, row[1:])]
    return positive_curve(left, depth - 1) and positive_curve(right[::-1], depth - 1)


def retains_winding(parent, child):
    # A subface must retain a positive projected area relative to its parent
    # throughout the same vertex lerp used by every renderer.
    adjusted = [tuple(x - .015*y for x,y in zip(face, base)) for face, base in zip(child, parent)]
    dot_at = [[dot(p, c) for c in adjusted] for p in parent]
    return positive_curve([dot_at[0][0], (dot_at[0][1] + dot_at[1][0]) * .5,
                           (dot_at[0][2] + 4*dot_at[1][1] + dot_at[2][0]) / 6.,
                           (dot_at[1][2] + dot_at[2][1]) * .5, dot_at[2][2]])


def animation_safe_edges(info, data, faces, selected, *, continuous=False, vertex_at=None):
    """Keep a stable topology wherever the native animation keeps a face."""
    vertex_count, frames = info[5], info[3]
    stride = vertex_count * VERTEX.size
    stock = [tuple(VERTEX.iter_unpack(data[start:start + stride]))
             for start in range(info[10], info[10] + frames * stride, stride)]
    # Keep matching UV-split edges synchronized after removing a split.
    endpoints = {i: tuple(pose[i] for pose in stock) for pair in selected for i in pair}
    groups = {}
    for a, b in selected:
        groups.setdefault(frozenset((endpoints[a], endpoints[b])), set()).add((a, b))
    corresponding = {pair: group for group in groups.values() for pair in group}
    while selected:
        pairs = sorted(selected)
        indices = {pair: vertex_count + i for i, pair in enumerate(pairs)}
        triangles = [(face, sub) for face in faces for sub in refined_faces(face, indices) if sub != face]
        refined = [tuple(point[:3] for point in pose) +
                   tuple(vertex_at(frame, pose, a, b) if vertex_at else
                         curvature_vertex(pose[a], pose[b], False) for a, b in pairs)
                   for frame, pose in enumerate(stock)]
        reject = set()
        for index, current in enumerate(refined):
            previous = refined[index - 1]
            if not continuous:
                # Keep the existing sampled guard for the approved Keel lower geometry.
                blended = [tuple((a + b) * .5 for a, b in zip(left, right))
                           for left, right in zip(previous, current)]
                for pose in (current, blended):
                    for face, sub in triangles:
                        parent = face_normal(*(pose[i] for i in face))
                        if dot(parent, parent) and dot(parent, face_normal(*(pose[i] for i in sub))) <= .05:
                            reject.update(pairs[i - vertex_count] for i in sub if i >= vertex_count)
                continue
            parent_curves = {}
            for face, sub in triangles:
                introduced = [pairs[i - vertex_count] for i in sub if i >= vertex_count]
                if any(pair in reject for pair in introduced):
                    continue
                if face not in parent_curves:
                    parent_curves[face] = normal_curve(previous, current, face)
                if not retains_winding(parent_curves[face], normal_curve(previous, current, sub)):
                    reject.update(introduced)
        if not reject:
            break
        for pair in reject:
            selected.difference_update(corresponding[pair])
    return selected


def subdivide(surface, sparse=False, weapon=False, *, legacy_full=False, guard_animation=False, vertex_at=None,
              selected_edges=None):
    info, data, faces = surface
    frames, shaders, count = info[3:6]
    require(count > 0 and faces, "Stock surface must have renderable geometry")
    edge_order = {}
    usage = Counter()
    triangles = bytearray()

    def edge(a, b):
        key = min(a, b), max(a, b)
        usage[key] += 1
        return edge_order.setdefault(key, count + len(edge_order))

    if sparse:
        # Integrated body gestures use a bounded pose atlas. Split shared
        # edges only, limit each face to one split and keep the choice fixed
        # across stock and authored poses.
        adjacent = {}
        for i, (a, b, c) in enumerate(faces):
            for x, y in ((a, b), (b, c), (c, a)):
                adjacent.setdefault((min(x, y), max(x, y)), []).append(i)
        split = {}
        for (a, b), pair in adjacent.items():
            if len(edge_order) >= max(1, count // 6):
                break
            if len(pair) != 2 or any(i in split for i in pair):
                continue
            vertex = edge(a, b)
            usage[a, b] = 2
            for i in pair:
                split[i] = (a, b), vertex
        for i, face in enumerate(faces):
            if i not in split:
                triangles += FACE.pack(*face)
                continue
            key, mid = split[i]
            for a, b, c in (face, face[1:] + face[:1], face[2:] + face[:2]):
                if (min(a, b), max(a, b)) == key:
                    triangles += FACE.pack(a, mid, c) + FACE.pack(mid, b, c)
                    break
    elif legacy_full:
        # Match the topology of previously shipped OpenArena player companions.
        for a,b,c in faces:
            ab,bc,ca=edge(a,b),edge(b,c),edge(c,a)
            triangles += FACE.pack(a,ab,ca) + FACE.pack(ab,b,bc)
            triangles += FACE.pack(ca,bc,c) + FACE.pack(ab,bc,ca)
    else:
        selected = adaptive_edges(info, data, faces, weapon) if selected_edges is None else set(selected_edges)
        if guard_animation:
            selected = animation_safe_edges(info, data, faces, selected,
                                            continuous=guard_animation == "continuous", vertex_at=vertex_at)
        for key in sorted(selected):
            edge_order[key] = count + len(edge_order)
        if not edge_order:
            return data
        for face in faces:
            for triangle in refined_faces(face, edge_order):
                triangles += FACE.pack(*triangle)
    triangle_count = len(triangles) // FACE.size
    edges = [(a, b, usage[a, b] == 2) for a, b in edge_order]
    require(count + len(edges) <= 65536 and triangle_count <= 65536, "HQ surface exceeds offline limits")
    require(frames * (count + len(edges)) * VERTEX.size <= MAX_CACHE_MEMBER,
            "HQ vertex stream exceeds local cache bounds")
    materials = data[info[8]:info[8] + 68 * shaders]
    texcoords = data[info[9]:info[9] + UV.size * count]
    uv = tuple(UV.iter_unpack(texcoords))
    require(all(math.isfinite(v) for pair in uv for v in pair), "Invalid stock texture coordinate")
    texcoords += b"".join(UV.pack(*((x + y) * .5 for x, y in zip(uv[a], uv[b]))) for a, b, _ in edges)
    vertices = bytearray()
    stride = count * VERTEX.size
    for frame, start in enumerate(range(info[10], info[10] + stride * frames, stride)):
        stream = data[start:start + stride]
        points = tuple(VERTEX.iter_unpack(stream))
        bounds = tuple((min(p[i] for p in points), max(p[i] for p in points)) for i in range(3)) if edges and (sparse or legacy_full) else ()
        vertices.extend(stream)
        for a, b, interior in edges:
            if sparse or legacy_full:
                vertices.extend(midpoint(points[a], points[b], interior, bounds))
            else:
                left, right = points[a], points[b]
                coords = vertex_at(frame, points, a, b) if vertex_at else curvature_vertex(left, right, weapon)
                encoded = VERTEX.unpack(midpoint(left, right, False, ()))[3]
                vertices.extend(VERTEX.pack(*coords, encoded))
    offsets = [SURFACE.size]
    for part in (triangles, materials, texcoords, vertices):
        offsets.append(offsets[-1] + len(part))
    header = (*info[:5], count + len(edges), triangle_count, *offsets)
    return SURFACE.pack(*header) + triangles + materials + texcoords + vertices


FRAME = Struct("<10f16s")


def expanded_frame_bounds(original, surfaces):
    """Extend culling bounds to include the quantized HQ vertices in each frame."""
    frames = [list(values) for values in FRAME.iter_unpack(original)]
    radius_squared = [frame[9] ** 2 for frame in frames]
    for surface in surfaces:
        header = SURFACE.unpack_from(surface)
        vertex_count, offset = header[5], header[10]
        stride = vertex_count * VERTEX.size
        for index, frame in enumerate(frames):
            start = offset + index * stride
            block = memoryview(surface)[start:start + stride]
            points = [(x / 64, y / 64, z / 64) for x, y, z, _ in VERTEX.iter_unpack(block)]
            if not points:
                continue
            for axis, column in enumerate(zip(*points)):
                frame[axis] = min(frame[axis], min(column))
                frame[axis + 3] = max(frame[axis + 3], max(column))
            cx, cy, cz = frame[6:9]
            radius_squared[index] = max(radius_squared[index],
                max((x-cx)**2 + (y-cy)**2 + (z-cz)**2 for x, y, z in points))
    for index, frame in enumerate(frames):
        frame[9] = math.sqrt(radius_squared[index])
    return b"".join(FRAME.pack(*frame) for frame in frames)


def generate(raw, *, sparse=False, legacy_full=False, guard_animation=False, vertex_factory=None,
             edge_plan=None):
    stock = load_model(raw)
    renderable = [surface for surface in stock.surfaces if surface[2]]
    require(edge_plan is None or len(edge_plan) == len(renderable), "HQ edge plan does not match stock surfaces")
    refined = [subdivide(surface, sparse, legacy_full=legacy_full,
                         guard_animation=guard_animation,
                         vertex_at=vertex_factory(surface) if vertex_factory else None,
                         selected_edges=edge_plan[i] if edge_plan is not None else None)
               for i, surface in enumerate(renderable)]
    frames = stock.frames if sparse else expanded_frame_bounds(stock.frames, refined)
    surfaces = b"".join(refined)
    header = list(stock.header)
    header[6] = len(renderable)
    header[8] = HEADER.size
    header[9] = header[8] + len(stock.frames)
    header[10] = header[9] + len(stock.tags)
    header[11] = header[10] + len(surfaces)
    authored = load_model(HEADER.pack(*header) + frames + stock.tags + surfaces)
    result = compile_companion(authored, stock, False)
    require(len(result) <= MAX_CACHE_MEMBER, "HQ model exceeds local cache bounds")
    return stock, result


def retain_weapons(previous, source):
    """Keep compatible owner-authored weapon companions in the shared cache."""
    if not previous.is_file():
        return {}
    result = {}
    try:
        archive = ZipFile(previous)
    except (BadZipFile, EOFError):
        print("Rebuilding unreadable HQ cache from local stock.")
        return result
    with archive:
        try:
            member = archive.getinfo(MANIFEST)
            require(member.file_size <= 1024 * 1024, "Invalid HQ manifest size")
            manifest = json.loads(archive.read(member))
            approved = {}
            if (manifest.get("schema") == 1 and manifest.get("scope") == "private owner-model QA"
                    and manifest.get("provider") == "quake-live"):
                for record in manifest["models"]:
                    if record.get("result") == "prepared":
                        approved[record["path"]] = record["sha256"]
            else:
                for record in manifest.get("assets", {}).values():
                    if record.get("detail", {}).get("authored") is not True:
                        continue
                    for path, entry in record["entries"].items():
                        if entry["sha256"] == record["inputs"].get("authored_sha256"):
                            approved[path] = entry["sha256"]
        except (BadZipFile, CompressionError, EOFError, ValueError, AttributeError, TypeError, KeyError):
            return result
        for path in sorted(set(archive.namelist()).intersection(approved)):
            if not re.fullmatch(r"ova/ql/models/weapons2/[a-z0-9_-]+/[a-z0-9_-]+_hq\.md3", path):
                continue
            candidate = archive.getinfo(path)
            stock_path = path[7:].removesuffix("_hq.md3") + ".md3"
            try:
                stock_entry = source.getinfo(stock_path)
                binding = f"ova-hq-v1:{stock_entry.CRC:08x}:{stock_entry.file_size}".encode("ascii")
                if candidate.comment != binding or not 0 < candidate.file_size <= MAX_CACHE_MEMBER:
                    continue
                model = read_entry(archive, candidate)
                if sha256(model).hexdigest() != approved[path]:
                    continue
                stock = load_model(read_entry(source, stock_entry))
                compiled = compile_companion(load_model(model), stock, False)
            except (BadZipFile, CompressionError, EOFError, KeyError, ValueError) as error:
                print(f"Skipping incompatible HQ weapon companion {path}: {error}")
                continue
            result[path] = (compiled, binding)
    return result

def main():
    from local_asset_cache import cache_lock
    from author_local_taunts import RECIPES

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("installation", type=Path, help="Local Steam installation")
    parser.add_argument("profile", type=Path, help="Private offline OVA profile")
    parser.add_argument("--model", choices=RECIPES, action="append")
    args = parser.parse_args()
    with cache_lock(args.profile / "cache/ova/ql"):
        prepare(args.installation, args.profile, sorted(set(args.model or RECIPES)))



def clean_weapon_normals(data):
    """Rebuild normals from incident faces across UV seams, preserving hard machined edges."""
    model = load_model(data)
    if model.header[4] != 1:
        return data
    result = []
    for head, buf, faces in model.surfaces:
        verts = list(VERTEX.iter_unpack(buf[head[10]:head[11]]))
        adjacent = {}
        planes = []
        for tri in faces:
            xyz = [verts[i][:3] for i in tri]
            n = face_normal(xyz[0], xyz[2], xyz[1])
            planes.append(n)
            for k, pos in enumerate(xyz):
                u = unit(difference(xyz[k-1], pos))
                v = unit(difference(xyz[(k+1)%3], pos))
                angle = math.acos(max(-1., min(1., dot(u,v))))
                adjacent.setdefault(pos, []).append((n, angle))
        # Averaging is corner-angle weighted, independent of the diagonal chosen
        # by the exporter. Do not smooth across a vent wall or a recessed cap.
        def emit(limit):
            ids, uv, packed, indices = {}, [], [], []
            for tri, n in zip(faces, planes):
                face = []
                for i in tri:
                    pos, encoded = verts[i][:3], verts[i][3]
                    candidates = [(m,w) for m,w in adjacent[pos] if dot(m,n) >= limit]
                    if candidates:
                        a,b,c = unit(tuple(sum(m[k]*w for m,w in candidates) for k in range(3)))
                        encoded = ((round(math.atan2(b,a)*256/math.tau)&255)<<8) | round(math.acos(max(-1.,min(1.,c)))*256/math.tau)
                    tex = buf[head[9]+i*8:head[9]+i*8+8]
                    key = pos, encoded, tex
                    if key not in ids:
                        ids[key] = len(ids)
                        packed.append(VERTEX.pack(*pos,encoded))
                        uv.append(tex)
                    face.append(ids[key])
                indices.append(FACE.pack(*face))
            return packed, uv, indices
        packed, uv, indices = emit(.55 if b"plasma" in head[1].lower() else .73)
        if not packed or len(packed) > 999:
            result.append(buf)
            continue
        h = list(head)
        h[5] = len(packed)
        h[7] = SURFACE.size
        h[8] = h[7] + 12 * len(indices)
        h[9] = h[8] + 68*h[4]
        h[10] = h[9] + 8*h[5]
        h[11] = h[10] + 8*h[5]
        result.append(SURFACE.pack(*h) + b''.join(indices) + buf[head[8]:head[8]+68*h[4]] + b''.join(uv) + b''.join(packed))
    h = list(model.header)
    h[11] = h[10] + sum(map(len,result))
    return HEADER.pack(*h) + data[HEADER.size:h[10]] + b''.join(result)


def shotgun_housing(data):
    """Keep stock attachments and UVs. Separate the vent walls and centre channel
    from the cylindrical top of the original one-frame QL shotgun."""
    model=load_model(data)
    if model.header[4]!=1:return data
    out=[]
    for h,buf,faces in model.surfaces:
        if h[1].split(b'\0')[0].lower()!=b'w_shotgun01':
            out.append(buf)
            continue
        verts=list(VERTEX.iter_unpack(buf[h[10]:h[10]+8*h[5]]))
        def fit(x,y,z,n):
            if x<840 or z<80:return x,y,z,n
            station=min((852,917,964,1029,1076,1142,1224),key=lambda a:abs(x-a))
            if abs(station-x)<=2:x=station
            # Average the quantisation noise across the two barrel crowns.
            slope=(1224-x)*.0037
            if abs(y+21)<=24 and z>150:
                if abs(y+21)<=2:y=-21
                elif abs(y+1)<=2:y=-1
                elif abs(y+42)<=2:y=-41
                if z<170:z=round(162+slope)
                elif abs(y+21)<3:z=round(177+slope)
                elif abs(y+21)>=19:z=round(185+slope)
            elif abs(y+21)>24:
                side=1 if y>-21 else -1
                dy=abs(y+21)-78
                dz=z-124-slope
                r=math.hypot(dy,dz)
                # Both original crowns share the same centre line and radius.
                # Leave recessed cut walls and the slot floor at their own depth.
                if dy>=-4 and 72<=r<=84 and dz>=-3:
                    y=round(-21+side*(78+79*dy/r))
                    z=round(124+slope+79*dz/r)
                elif -58<dy<-4 and z>=178:
                    z=round(203+slope-18*(dy/58)**2)
            return x,y,z,n
        def vec(a,b):return tuple(a[i]-b[i] for i in range(3))
        def plane(a,b,c):
            u,v=vec(c,a),vec(b,a)
            return tuple(u[(i+1)%3]*v[(i+2)%3]-u[(i+2)%3]*v[(i+1)%3] for i in range(3))
        fixed=[fit(*v) for v in verts]
        # Weld all copies of a position. Reject a displacement if any incident
        # triangle would collapse or change winding.
        while True:
            reject=set()
            for tri in faces:
                u=plane(*(verts[i] for i in tri));v=plane(*(fixed[i] for i in tri))
                if sum(a*b for a,b in zip(u,v))<=0 and any(u):
                    reject.update(verts[i][:3] for i in tri if verts[i]!=fixed[i])
            if not reject:break
            fixed=[a if a[:3] in reject else b for a,b in zip(verts,fixed)]
        def encode(x,y,z):
            r=math.hypot(x,y,z)
            if not r:return 0
            return ((round(math.atan2(y,x)*256/math.tau)&255)<<8)|round(math.acos(max(-1,min(1,z/r)))*256/math.tau)
        points={};uvs=[];xyz=[];tris=[]
        for tri in faces:
            pts=[fixed[i] for i in tri]
            nx,ny,nz=plane(*pts)
            length=math.hypot(nx,ny,nz)
            barrel=min(a[0] for a in pts)>=840 and min(a[2] for a in pts)>77
            slot=max(abs(a[1]+21) for a in pts)<=24
            face=[]
            for i in tri:
                x,y,z,n=fixed[i]
                if length and (barrel or (x>=840 and z>=178 and nz>.70*length)):
                    if abs(nx)>.91*length:n=encode(1 if nx>0 else -1,0,0)
                    elif slot:
                        if abs(ny)>.9*length:n=encode(0,1 if ny>0 else -1,0)
                        elif abs(nz)>.88*length:n=encode(0,0,1 if nz>0 else -1)
                        else:n=encode(nx,ny,nz)
                    elif abs(y+21)>=19 and z>=120 and nz>-.25*length and (abs(y+21)>68 or nz>.6*length):
                        side=1 if y>-21 else -1
                        dy=abs(y+21)-78
                        if dy<0:
                            n=encode(.0037,side*36*dy/(58*58),1)
                        else:
                            n=encode(.0037*79,side*dy,z-124-(1224-x)*.0037)
                    elif min(a[2] for a in pts)>175 and nz>0:
                        n=encode(.0037,-.29 if y>-21 else .29,1)
                    else:n=encode(nx,ny,nz)
                uv=buf[h[9]+i*8:h[9]+i*8+8]
                key=(x,y,z,n,uv)
                if key not in points:
                    points[key]=len(points)
                    uvs.append(uv);xyz.append(VERTEX.pack(x,y,z,n))
                face.append(points[key])
            tris.append(FACE.pack(*face))
        require(len(xyz)<=999,'Shotgun surface limit')
        head=list(h);head[5]=len(xyz)
        head[7]=SURFACE.size;head[8]=head[7]+len(tris)*12
        head[9]=head[8]+68*h[4];head[10]=head[9]+8*len(xyz);head[11]=head[10]+8*len(xyz)
        out.append(SURFACE.pack(*head)+b''.join(tris)+buf[h[8]:h[8]+68*h[4]]+b''.join(uvs)+b''.join(xyz))
    head=list(model.header);head[11]=head[10]+sum(map(len,out))
    return HEADER.pack(*head)+data[HEADER.size:head[10]]+b''.join(out)

# Fixed-point MD3 units. Width is set by the narrowest usable vent lip.
BEVEL_WIDTH = 6.25


def repack_surface(h, buf, v, uv, tris):
    meta = list(h)
    meta[5:8] = len(v), len(tris), SURFACE.size
    meta[8] = meta[7] + len(tris)*FACE.size
    meta[9] = meta[8] + h[4]*68
    meta[10] = meta[9] + len(v)*UV.size
    meta[11] = meta[10] + len(v)*VERTEX.size
    raw = (SURFACE.pack(*meta) + b''.join(FACE.pack(*t) for t in tris) +
           buf[h[8]:h[8]+68*h[4]] + b''.join(UV.pack(*t) for t in uv) +
           b''.join(VERTEX.pack(*p) for p in v))
    return meta, raw, tris


def repair_strip(model):
    """Resolve a duplicated collapsed UV triangle across two material slots.
    Split the actual neighbour at the T junction. Use a local diagonal flip
    first if the original long thin triangle would generate a shading seam."""
    tables = []
    duplicates = Counter()
    for h, buf, tris in model.surfaces:
        points = list(VERTEX.iter_unpack(buf[h[10]:h[11]]))
        uv = list(UV.iter_unpack(buf[h[9]:h[10]]))
        flat = {}
        for i, tri in enumerate(tris):
            key = tuple(sorted(points[k][:3] for k in tri))
            if max(math.dist(uv[j],uv[k]) for j,k in zip(tri,tri[1:]+tri[:1])) < .0003:
                flat[i] = key
        duplicates.update(set(flat.values()))
        tables.append((points,uv,list(tris),flat))
    for key, copies in duplicates.items():
        if copies != 2:
            continue
        p, q = max(((p,q) for p in key for q in key),key=lambda e:math.dist(*e))
        span = math.dist(p,q)
        if span<24 or len(set(key))!=3:
            continue
        mid = next(k for k in key if k!=p and k!=q)
        if math.dist(mid,tuple((i+j)*.5 for i,j in zip(p,q))) > .15*span:
            continue
        if math.dist(p,mid)+math.dist(mid,q)-span > .05:
            continue
        neighbours = []
        for v,uv,faces,flat in tables:
            for j,tri in enumerate(faces):
                if j in flat:
                    continue
                for k in range(3):
                    a,b,c=tri[k],tri[(k+1)%3],tri[k-1]
                    if {v[a][:3],v[b][:3]}=={p,q}:
                        neighbours.append((v,uv,faces,j,a,b,c))
        if len(neighbours)!=1:
            continue
        v,uv,faces,j,a,b,c=neighbours[0]
        def plane(i,j,k):
            return face_normal(v[i][:3],v[k][:3],v[j][:3])
        # Flip only inside the same UV island, keeping both oriented planes.
        old=plane(a,b,c)
        for t,tri in enumerate(faces):
            if t==j or c not in tri:
                continue
            k=tri.index(c)
            if tri[k-1]!=a:
                continue
            tip=tri[(k+1)%3]
            if (math.dist(v[tip][:3],v[b][:3])*3 < math.dist(v[a][:3],v[c][:3])
                    and min(dot(old,plane(a,b,tip)),dot(old,plane(b,c,tip)),
                            dot(old,plane(a,c,tip)))>.97):
                faces[t]=(b,c,tip)
                c=tip
                break
        if min(math.dist(mid,v[i][:3]) for i in (a,b,c))<1:
            continue
        d=len(v)
        v.append((*mid,v[a][3]))
        fraction=math.dist(v[a][:3],mid)/span
        uv.append(tuple(x+(y-x)*fraction for x,y in zip(uv[a],uv[b])))
        if min(dot(old,plane(a,d,c)),dot(old,plane(d,b,c)))<.95:
            v.pop()
            uv.pop()
            continue
        faces[j]=(a,d,c)
        faces.append((d,b,c))
        for _,_,other,flat in tables:
            for i,coords in flat.items():
                if coords==key:
                    other[i]=()
    return [repack_surface(h,buf,v,uv,[tri for tri in tris if tri])
            for (h,buf,_),(v,uv,tris,_) in zip(model.surfaces,tables)]


def join_weapon_panels(charts):
    """Share lighting along flat UV cuts without changing curves or tag geometry."""
    result = []
    for h, data, faces in charts:
        src = list(VERTEX.iter_unpack(data[h[10]:h[11]]))
        parent = list(range(len(src)))
        edges = {}
        planes = []
        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for j, tri in enumerate(faces):
            a,b,c = (src[i][:3] for i in tri)
            planes.append(face_normal(a,c,b))
            for i, k in zip(tri, tri[1:] + tri[:1]):
                p, q = src[i][:3], src[k][:3]
                if p > q:
                    i, k, p, q = k, i, q, p
                edges.setdefault((p,q), []).append((j,i,k))
        for pair in edges.values():
            if len(pair) != 2:
                continue
            first, second = pair
            if dot(planes[first[0]], planes[second[0]]) < .997:
                continue
            for a,b in zip(first[1:], second[1:]):
                if a != b and dot(normal(src[a][3]), normal(src[b][3])) > .35:
                    parent[root(b)] = root(a)
        groups = {}
        for i in range(len(src)):
            groups.setdefault(root(i), []).append(i)
        out = bytearray(data)
        for indices in groups.values():
            if len({src[i][3] for i in indices}) == 1:
                continue
            # Preserve radial lathe lighting by averaging the authored directions,
            # never replacing the ends of a curved barrel with one face normal.
            direction = unit(tuple(map(sum, zip(*(normal(src[i][3]) for i in indices)))))
            if any(direction):
                value = encode_normal(direction)
                for i in indices:
                    VERTEX.pack_into(out, h[10]+8*i, *src[i][:3], value)
        result.append((h,bytes(out),faces))
    return result


def bevel_charts(charts, max_vertices=4095, max_faces=8191, *, width=BEVEL_WIDTH, min_span=9):
    """Cut a continuous micro-bevel along convex lips, including UV splits.

    Use one quantized ridge per geometric point. Offset the supporting rails
    in each original plane. UVs and smooth barrel normals remain local to the
    face. Never move a tag, extrapolate an end cap or bridge a gap.
    """
    if not width:
        return charts
    out = []
    for h, buf, faces in charts:
        src = list(VERTEX.iter_unpack(buf[h[10]:h[11]]))
        uv = list(UV.iter_unpack(buf[h[9]:h[10]]))
        pos = [v[:3] for v in src]
        edges, planes, radii = {}, [], []
        for j, tri in enumerate(faces):
            a,b,c = (pos[k] for k in tri)
            planes.append(face_normal(a,c,b))
            lengths = [math.dist(pos[tri[i-1]],pos[tri[i]]) for i in range(3)]
            radii.append(math.hypot(*cross(difference(b,a),difference(c,a))) / max(1.,sum(lengths)))
            for i in range(3):
                p,q,t = pos[tri[i-1]],pos[tri[i]],pos[tri[(i+1)%3]]
                edges.setdefault(tuple(sorted((p,q))),[]).append((j,p,q,t))
        # The rail must meet the next rail at a corner, never taper to an
        # uncut point in the middle of a slot. Solve at welded positions.
        fans, creases = {}, set()
        for edge,pair in edges.items():
            if len(pair)!=2 or pair[0][1]!=pair[1][2] or math.dist(*edge)<min_span:
                continue
            j,k = pair[0][0],pair[1][0]
            n,m = planes[j],planes[k]
            if min(radii[j],radii[k]) < 2.5 or not -.44 < dot(n,m) < .82:
                continue
            if dot(n,difference(pair[1][3],edge[0])) > -2:
                continue
            creases.add(edge)
            for p in edge:
                fans.setdefault(p,set()).update((j,k))
        bounds = [(min(v),max(v)) for v in zip(*pos)]
        crown, shading = {}, {}
        border = {p for edge, pair in edges.items() if len(pair) != 2 for p in edge}
        for p,indices in fans.items():
            if p in border: continue
            # A tessellated panel still contributes just one direction.
            # Otherwise the ridge tilts toward whichever side has more triangles.
            planes_at_corner = []
            for j in sorted(indices):
                if all(dot(planes[j], n) < .997 for n in planes_at_corner):
                    planes_at_corner.append(planes[j])
            direction = unit(tuple(map(sum, zip(*planes_at_corner))))
            if any(dot(direction,planes[j]) < .18 for j in indices):
                continue
            crown[p]=tuple(max(lo,min(hi,round(x-width*.40*d))) for x,d,(lo,hi) in zip(p,direction,bounds))
            shading[p]=direction
        # A tiny sliver can share a point with a broad face. Reject its
        # displacement for every incident chart corner, not just one side.
        while True:
            bad=set()
            for j,tri in enumerate(faces):
                a,b,c=(crown.get(pos[i],pos[i]) for i in tri)
                if dot(face_normal(a,c,b),planes[j]) < .91:
                    bad.update(pos[i] for i in tri if pos[i] in crown)
            if not bad: break
            for p in bad: del crown[p]
        points=[(*crown.get(p[:3],p[:3]),p[3]) for p in src]
        shoulders={}
        def shoulder(index):
            # A triangle diagonal is not a machined edge. Give only the
            # bevel strip a new normal, leaving the panel interpolation
            # and the welded position unchanged on the other side.
            if index >= len(src):return index
            if index in shoulders:return shoulders[index]
            p=points[index]
            direction=shading.get(src[index][:3])
            n=normal(p[3])
            if src[index][:3] not in crown or direction is None or dot(n,direction)<=.08:return index
            n=unit(tuple(.32*x+.68*y for x,y in zip(n,direction)))
            shoulders[index]=len(points)
            points.append((*p[:3],encode_normal(n)))
            uv.append(uv[index])
            return shoulders[index]
        edits={}
        def blend(values,weights):
            return tuple(sum(x*w for x,w in zip(col,weights)) for col in zip(*values))
        # Spend the surface budget on actual rims first, then their corners.
        def priority(j):
            tri=faces[j]
            return sum(tuple(sorted((pos[tri[i-1]],pos[tri[i]]))) in creases for i in range(3))
        for j in sorted(range(len(faces)),key=priority,reverse=True):
            if len(points)+6>max_vertices or len(faces)+6*(1+len(edits))>max_faces: break
            tri=faces[j]
            if radii[j]<3.4 or not priority(j):continue
            xyz=[pos[k] for k in tri]
            spans=[math.dist(xyz[i-1],xyz[(i+1)%3]) for i in range(3)]
            t=min(.60,width/radii[j])
            weights=[d*t/sum(spans) for d in spans]
            inside=[]
            for i in range(3):
                coeff=weights.copy()
                coeff[i]+=1-t
                p=tuple(round(x) for x in blend(xyz,coeff))
                n=unit(blend([normal(src[k][3]) for k in tri],coeff))
                inside.append(((*p,encode_normal(n)),blend([uv[k] for k in tri],coeff)))
            ids=tuple(range(len(points),len(points)+3))
            def at(k):return points[k][:3] if k<len(points) else inside[k-len(points)][0][:3]
            def score(f):
                a,b,c=map(at,f)
                return dot(face_normal(a,c,b),planes[j])
            patch=[ids]
            for i in range(3):
                a,b,c,d=tri[i-1],tri[i],ids[i],ids[i-1]
                # Choose the diagonal least affected by fixed-point rounding.
                patch.extend(max(([(a,b,c),(a,c,d)],[(a,b,d),(b,c,d)]),
                                 key=lambda split:min(map(score,split))))
            if min(map(score,patch)) < .72:continue
            points.extend(p for p,_ in inside)
            uv.extend(t for _,t in inside)
            for i in range(3):
                if tuple(sorted((xyz[i-1],xyz[i]))) in creases:
                    for k in (1+2*i,2+2*i):
                        patch[k]=tuple(map(shoulder,patch[k]))
            edits[j]=patch
        out.append(repack_surface(h,buf,points,uv,[t for j,tri in enumerate(faces) for t in edits.get(j,[tri])]))
    return out


def encode_normal(n):
    x, y, z = n
    yaw = round(math.atan2(y, x) * 256 / math.tau) & 255
    pitch = round(math.atan2(math.hypot(x, y), z) * 256 / math.tau)
    return (yaw << 8) | pitch


def tube_region(weapon, p):
    # Fixed point MD3 coordinates. Isolate the exposed return hose and
    # saddle from the sights, the square receiver and the emissive core.
    x, y, z = p
    # The right-hand side window overlaps the hose's bounding box.
    # Never inflate its four straight edges or the surrounding armour.
    if 520 <= x <= 855 and 115 <= y <= 236 and 168 <= z <= 325:
        return False
    return weapon == "plasma" and 300 <= x <= 1130 and y >= 115 and -70 <= z <= 325


def rocket_vent_liner(raw):
    """Back both stock crown slots with a shallow continuous steel return."""
    model = load_model(raw)
    if model.header[4] != 1:
        return raw
    h, buf, faces = model.surfaces[0]
    verts = list(VERTEX.iter_unpack(buf[h[10]:h[11]]))
    if not any(1450 <= x <= 1470 and z >= 310 for x, y, z, n in verts):
        return raw
    uv = list(UV.iter_unpack(buf[h[9]:h[10]]))
    tris = list(faces)
    # Stay beneath the original silhouette. Extend under both lips so a
    # grazing ray cannot see the world through the open bore of the model.
    # Continue the tube under both lips, keeping the original recessed edge.
    # At grazing angles a deep return exposes only the dark end cap.
    # Follow the two actual muzzle ribs with a three-unit inset (MD3).
    arc = ((-171,151),(-148,193),(-108,232),(-58,257),(-23,308),
           (0,317),(23,308),(58,257),(108,232),(148,193),(171,151))
    x0, x1 = 1452,1676
    start = len(verts)
    for i,(y,z) in enumerate(arc):
        n = encode_normal(unit((0., y, z-89)))
        for x in (x0,x1):
            verts.append((x,round(y-16-.0055*x),z,n))
            # Project onto the adjacent barrel chart instead of sampling
            # an unrelated dark strip. Both sides mirror around the crown.
            u = 151. + (x-x0)*(37./(x1-x0))
            v = (1.,5.5,14.9,24.4,34.1,42.5)[abs(i-5)]
            uv.append((u/256.,v/256.))
        if i:
            a = start+2*i-2
            tris.extend(((a,a+2,a+1),(a+1,a+2,a+3)))
    if len(verts)>4095 or len(tris)>8191:
        return raw
    part = repack_surface(h,buf,verts,uv,tris)[1]
    header = list(model.header)
    header[-1] += len(part)-len(buf)
    return HEADER.pack(*header)+raw[HEADER.size:header[10]]+part+raw[header[10]+len(buf):]


def rocket_lower_tube(raw):
    """Share the radial field across the lower longitudinal split after bevels.

    Recompute only the exterior on both sides, without touching the recess,
    fins, caps, UVs, tag frames or the mesh used to select curved edges.
    """
    model = load_model(raw)
    data = bytearray(raw)
    offset = model.header[10]
    for h, buf, _ in model.surfaces:
        for i, (x, y, z, code) in enumerate(VERTEX.iter_unpack(buf[h[10]:h[11]])):
            dy = y + 16 + .0055*x
            if (530 <= x <= 1765 and -55 <= z <= 115 and abs(dy) >= 110
                    and abs(math.hypot(dy, z-89)-182) < 20):
                face = normal(code)
                if abs(face[0]) < .45 and face[1]*dy > 64:
                    n = unit((.0055*dy, dy, z-89))
                    VERTEX.pack_into(data, offset+h[10]+i*VERTEX.size, x, y, z, encode_normal(n))
        offset += len(buf)
    return bytes(data)


def rocket_fin_normal(p, face):
    """Shared normals along the stock rocket fin ridge, across both UV charts."""
    x, y, z = p
    if not (1490 <= x <= 1725 and 82 <= z <= 133):
        return None
    # The barrel axis drifts slightly in fixed-point MD3 coordinates.
    offset = y + 16 + .0055 * x
    side = 1 if offset > 0 else -1
    if face[0] >= .7 or face[1] * side <= .1:
        return None  # Preserve the hard front cap and the inside of the vents.
    # The innermost ridge belongs to the common barrel field in lathe_normal.
    # Finish only the outer two creases here, mirrored on the barrel axis.
    if 1605 <= x <= 1620 and 250 <= abs(offset) <= 264 and 120 <= z <= 133:
        return unit((-.2, .55 * side, .81))
    if 1710 <= x <= 1725 and 265 <= abs(offset) <= 277 and 120 <= z <= 133:
        return unit((-.08, .57 * side, .82))
    if z > 99:
        return None
    # The recessed rear root follows the outer fin edge. Apply the same
    # normal after the crown pass shifts it ten units into the shell.
    if x <= 1512 and 158 <= abs(offset) <= 188:
        return unit((-.54, .84 * side, .12))
    if 1550 <= x <= 1570 and 265 <= abs(offset) <= 282:
        return unit((-.54, .84 * side, .12))
    if x >= 1710 and 288 <= abs(offset) <= 304:
        return unit((-.12, side, .06))
    return None


def lathe_normal(weapon, p, face):
    """Analytic barrel field, independent of a UV cut or a long diagonal."""
    x, y, z = p
    if weapon == "rocketl" and 530 <= x <= 1765 and abs(face[0]) < .42:
        # The raised centre rib and the surrounding tube have different axes.
        # Preserve the break at the shoulder, sharing normals along each rail.
        y0 = y + 16 + .0055*x
        if abs(y0) <= 26 and 308 <= z <= 323 and face[2] > .18:
            return unit((.0055*y0, y0, z-288))
        if 54 <= abs(y0) <= 62 and 258 <= z <= 265 and face[2] > .36:
            return unit((.003, math.copysign(.48,y0), .88))
    if weapon == "shotgun" and 225 <= x <= 1230 and abs(y+21) <= 2 and 176 <= z <= 183 and face[2] > .8:
        # The shallow groove between the barrels is one continuous trough.
        return (0., 0., 1.)
    if weapon == "shotgun" and x >= 225 and z >= 120 and abs(y + 21) >= 19:
        side = 1 if y > -21 else -1
        dy = abs(y + 21) - 78
        dz = z - 124 - (1224 - x) * .0037
        if dy < 0:
            if abs(dz - 79 + 18 * (dy / 58) ** 2) > 4:
                return None
            n = unit((.0037, side * 36 * dy / (58 * 58), 1))
        elif abs(math.hypot(dy, dz) - 79) < 5:
            n = unit((.0037 * 79, side * dy, dz))
        else:
            return None
    elif weapon in ("rocketl", "railgun"):
        rocket = weapon == "rocketl"
        # Follow the rail casing down to the side windows. Exclude
        # the back plate and rail sight from the radial field.
        if x < (530 if rocket else -215) or z < (115 if rocket else 185):
            return None
        slope = .0055 if rocket else .006
        dy = y + (16 if rocket else 24) + x * slope
        dz = z - (89 if rocket else 184)
        # The flared muzzle shares its shoulder with both barrel charts.
        # Use the same bisector at the join. Exclude the end caps and vent
        # interiors so the lip keeps its silhouette and crisp openings.
        if (rocket and 1590 <= x <= 1765 and 164 <= abs(dy) <= 177
                and 50 <= dz <= 70 and abs(face[0]) < .56
                and face[2] > .10 and face[1] * dy > 8):
            return unit((slope * dy, dy, dz + 128))
        if abs(math.hypot(dy, dz) - (182 if rocket else 198)) > 6:
            return None
        n = unit((slope * dy, dy, dz))
    else:
        return None
    return n if dot(n, face) > .87 else None


def rocket_crown(chart):
    """Add one longitudinal support line on each side of the stock crest."""
    h, buf, faces = chart
    verts = list(VERTEX.iter_unpack(buf[h[10]:h[11]]))
    uv = list(UV.iter_unpack(buf[h[9]:h[10]]))
    # Sink the two inner fin roots under the tube on both UV islands.
    # Move duplicate vertices together to keep the shell closed.
    for i, (x, y, z, n) in enumerate(verts):
        if (x, y, z) in ((1498,160,91),(1526,151,36),(1496,-203,86),(1525,-193,31)):
            verts[i] = (x+10, y-18 if y>0 else y+18, z, n)
    cuts, result = {}, []
    for face in faces:
        parts = [face]
        for i, a in enumerate(face):
            b = face[i-1]
            u, v = verts[a], verts[b]
            if min(u[0], v[0]) < 530 or not (310 <= min(u[2],v[2]) <= 313 and 319 <= max(u[2],v[2]) <= 322):
                continue
            if not 17 <= abs(u[1]-v[1]) <= 30:
                continue
            key = tuple(sorted((a,b)))
            if key not in cuts:
                cuts[key] = len(verts)
                x,y,z = (round((s+t)/2) for s,t in zip(u[:3],v[:3]))
                verts.append((x,y,z+2,u[3]))
                uv.append(tuple((s+t)/2 for s,t in zip(uv[a],uv[b])))
            k = cuts[key]
            tri = next(t for t in parts if a in t and b in t)
            parts.remove(tri)
            c = next(j for j in tri if j not in (a,b))
            parts.extend(((b,k,c),(k,a,c)))
        result.extend(parts)
    # The two vent floors collapse onto a single atlas row. Give them
    # their own planar UVs on the shaded steel beside the bore. Sampling
    # the bore itself turns both floors black, even in direct light.
    # Split only the UV seam. All positions and the convex lips stay intact.
    if any(v[:3] == (1528,102,154) for v in verts):
        floor_indices = {}
        for index,tri in enumerate(result):
            points = [verts[k] for k in tri]
            if not all(1460 <= x <= 1667 and 149 <= z <= 155 for x,y,z,n in points):
                continue
            if max(p[1] for p in points)-min(p[1] for p in points)<32:
                continue
            for k in tri:
                if k not in floor_indices:
                    x,y,z,n = verts[k]
                    floor_indices[k] = len(verts)
                    verts.append(verts[k])
                    uv.append(((7 + (x-1460)*.095)/256, (83 + (abs(y+24)-125)*.25)/256))
            result[index] = tuple(floor_indices[k] for k in tri)
    return repack_surface(h,buf,verts,uv,result)


def grenade_panels(charts):
    """Keep the two stock sleeves flush and isolate the perforated side plate."""
    result=[]
    for h, buf, faces in charts:
        pts=list(VERTEX.iter_unpack(buf[h[10]:h[11]]))
        uv=list(UV.iter_unpack(buf[h[9]:h[10]]))
        # The rear cover has its own end cap. Do not bevel the interface
        # with the barrel. It otherwise exposes a hairline of the cap.
        if len(pts)<60:
            result.append((h,buf,faces))
            continue
        mesh=[]
        cuts={}
        def cut(i,j,z):
            a,b=sorted((i,j))
            key=(a,b,z)
            if key not in cuts:
                x,y=pts[a],pts[b]
                f=(z-x[2])/(y[2]-x[2])
                def mix(u,v):
                    return tuple(l+(r-l)*f for l,r in zip(u,v))
                pt=tuple(round(t) for t in mix(x[:3],y[:3]))
                code=encode_normal(unit(mix(normal(x[3]),normal(y[3]))))
                cuts[key]=len(pts)
                pts.append((*pt,code))
                uv.append(mix(uv[a],uv[b]))
            return cuts[key]
        for tri in faces:
            if not all(98<=abs(pts[k][1])<=148 and pts[k][0]>=55 and
                       103<=uv[k][0]*256<=253 and 52<=uv[k][1]*256<=129 for k in tri):
                mesh.append(tri)
                continue
            poly=list(tri)
            for z in (218,171,126,82,42):
                high=[];low=[]
                for i,j in zip(poly,poly[1:]+poly[:1]):
                    a,b=pts[i][2]-z,pts[j][2]-z
                    if a>=0:high.append(i)
                    if a<=0:low.append(i)
                    if a*b<0:
                        k=cut(i,j,z)
                        high.append(k);low.append(k)
                mesh.extend((high[0],high[i],high[i+1]) for i in range(1,len(high)-1))
                poly=low
            mesh.extend((poly[0],poly[i],poly[i+1]) for i in range(1,len(poly)-1))
        for i,(x,y,z,_) in enumerate(pts):
            u,v=uv[i][0]*256,uv[i][1]*256
            if 145<=u<=253 and 2<=v<=128.5 and not (156<u<183 and 37.5<v<39.5) and x>=253 and abs(u-(146+(x-253)*.212))<3.0:
                # The slot lips are painted at discrete atlas boundaries.
                # Pin them exactly and leave the narrow inner returns alone.
                u={253:146.8,298:157.,340:166.,380:174.,423:183.}.get(x,183.+(x-423)*.209 if x>423 else u)
                if 53<=v<=128.5 and 98<=abs(y)<=148:
                    # Compress just the hole rows in elevation. Keep both
                    # borders pinned, and keep the adjacent strap straight.
                    v=84.+(119-z-(3 if y<0 else 0))*.2115
                    w=min(1.,max(0.,(v-57.)/8.),max(0.,(128.-v)/24.))
                    v+=w*max(-9.,min(9.,(v-79.)*.82))
                uv[i]=(u/256,v/256)
        result.append(repack_surface(h,buf,pts,uv,mesh))
    return result


def plate_width(weapon):
    # Keep the long feed rail straight and leave room for the vent returns.
    return {"machinegun": 2.25, "grenadel": 0., "rocketl": 4.0}.get(weapon, BEVEL_WIDTH)


def weapon_charts(model, weapon):
    """Build connected smoothing fans on the original (unsubdivided) shell.
    Never transfer a normal between two parts touching at only one point."""
    charts = []
    source = [rocket_crown(c) for c in repair_strip(model)] if weapon=="rocketl" else model.surfaces
    for h, buf, faces in source:
        v = list(VERTEX.iter_unpack(buf[h[10]:h[11]]))
        edges, planes, corners, weights = {}, [], {}, {}
        for j, tri in enumerate(faces):
            ps = [v[i][:3] for i in tri]
            plane = face_normal(ps[0], ps[2], ps[1])
            planes.append(plane)
            for i, p in enumerate(ps):
                key = (p, j)
                corners[key] = key
                q, r = ps[i - 1], ps[(i + 1) % 3]
                edges.setdefault(tuple(sorted((p, q))), []).append(j)
                u, w = (unit(difference(t, p)) for t in (q, r))
                weights[key] = math.acos(max(-1., min(1., dot(u, w))))

        def root(key):
            while corners[key] != key:
                corners[key] = corners[corners[key]]
                key = corners[key]
            return key

        for edge, pair in edges.items():
            if len(pair) != 2:
                continue
            i, j = pair
            # The hose has a pentagonal cross section. Its end caps and the
            # bracket end faces must still break at the hard shoulder.
            limit = .92 if weapon=="panel" else .78 if weapon=="rocketl" else .86
            if all(tube_region(weapon, p) for p in edge):
                limit = .11
                if all(508 <= p[0] <= 750 for p in edge) and any(abs(planes[k][0]) > .94 for k in pair):
                    limit = .84
            if dot(planes[i], planes[j]) >= limit:
                for p in edge:
                    corners[root((p, j))] = root((p, i))
        sums = {}
        for (p, j), angle in weights.items():
            vec = sums.setdefault(root((p, j)), [0., 0., 0.])
            for axis in range(3):
                vec[axis] += angle * planes[j][axis]

        ids, points, uv, tris = {}, [], [], []
        for j, tri in enumerate(faces):
            out = []
            for i in tri:
                p = v[i][:3]
                n = rocket_fin_normal(p, planes[j]) if weapon == "rocketl" else None
                n = n or lathe_normal(weapon, p, planes[j]) or unit(sums[root((p, j))])
                if dot(n, planes[j]) < .48:
                    n = planes[j]
                code = encode_normal(n) if any(n) else v[i][3]
                tex = buf[h[9]+8*i:h[9]+8*i+8]
                key = p, tex, code
                if key not in ids:
                    ids[key] = len(points)
                    points.append(VERTEX.pack(*p, code))
                    uv.append(tex)
                out.append(ids[key])
            tris.append(tuple(out))
        meta = list(h)
        meta[5] = len(points)
        meta[7] = SURFACE.size
        meta[8] = meta[7] + len(tris) * FACE.size
        meta[9] = meta[8] + h[4] * 68
        meta[10] = meta[9] + len(points) * UV.size
        meta[11] = meta[10] + len(points) * VERTEX.size
        raw = (SURFACE.pack(*meta) + b''.join(FACE.pack(*t) for t in tris) +
               buf[h[8]:h[8]+68*h[4]] + b''.join(uv) + b''.join(points))
        charts.append((meta, raw, tris))
    return grenade_panels(charts) if weapon=="grenadel" and model.surfaces[0][0][5]==307 else charts


def refine_weapon(charts, weapon, second=False):
    """Tessellate curved chords only. Share one point per physical edge
    across material and UV cuts, including the end plates of the saddle."""
    groups, arcs = {}, {}
    # Do not enlarge a silhouette by rounding the last chord on a tube.
    # Apply the limit before checking child triangle orientation.
    bounds = [(min(col), max(col)) for col in zip(*(v[:3] for h, buf, _ in charts
               for v in VERTEX.iter_unpack(buf[h[10]:h[11]])))]
    for si, (h, buf, faces) in enumerate(charts):
        points = list(VERTEX.iter_unpack(buf[h[10]:h[11]]))
        for i, j in sorted({tuple(sorted(pair)) for tri in faces
                            for pair in zip(tri, tri[1:] + tri[:1])}):
            a, b = points[i], points[j]
            key = tuple(sorted((a[:3], b[:3])))
            groups.setdefault(key, []).append((si, (i,j)))
            if weapon == "plasma" and si == 3:
                continue  # planar animated inserts are rebuilt after the casing
            hose = all(tube_region(weapon, p) for p in key)
            if second and not hose:
                continue
            u, v = normal(a[3]), normal(b[3])
            segment = difference(b, a)
            length = math.hypot(*segment)
            nu, nv = dot(segment, u), dot(segment, v)
            # A straight diagonal on a flat panel must never become a ridge.
            # The two ends of a convex span face away from each other.
            if nu >= -1 or nv <= 1 or not (.025 < dot(u, v) < .998):
                continue
            radial = all(lathe_normal(weapon, p[:3], normal(p[3])) for p in (a, b))
            if not (radial or hose):
                if abs(segment[0]) > 2 or length > 115 or weapon in ("grenadel", "lightning"):
                    continue
            if abs(nu + nv) > .45 * (nv - nu):
                continue
            if radial and weapon == "shotgun" and (a[1]+21)*(b[1]+21) <= 0:
                continue
            axis = unit(tuple(x+y for x, y in zip(u, v)))
            bend = (nv - nu) / (4 * (1 + math.sqrt((1 + dot(u,v)) * .5)))
            if not .58 <= bend <= min(20 if hose else 7, length * .205):
                continue
            mid = tuple(round((x+y)*.5 + t*bend) for x,y,t in zip(a,b,axis))
            mid = tuple(max(lo,min(hi,x)) for x,(lo,hi) in zip(mid,bounds))
            if mid not in key:
                arcs.setdefault(key, set()).add(mid)
    # Disagreeing charts keep their original shared chord.
    plan = {k: next(iter(v)) for k,v in arcs.items() if len(v) == 1}

    def at(_frame, points, a, b):
        return plan[tuple(sorted((points[a][:3], points[b][:3])))]

    while True:
        selected = [set() for _ in charts]
        for key in plan:
            for si, pair in groups[key]:
                selected[si].add(pair)
        reject = set()
        for si, ((h, buf, faces), edges) in enumerate(zip(charts, selected)):
            if not edges:
                continue
            keep = animation_safe_edges(h, buf, faces, edges.copy(), vertex_at=at)
            points = list(VERTEX.iter_unpack(buf[h[10]:h[11]]))
            reject.update(tuple(sorted((points[i][:3], points[j][:3]))) for i,j in edges-keep)
        if not reject:
            break
        for key in reject:
            del plan[key]
    result = []
    for chart, edges in zip(charts, selected):
        data = subdivide(chart, vertex_at=at, selected_edges=edges)
        h = SURFACE.unpack_from(data)
        faces = list(FACE.iter_unpack(data[h[7]:h[8]]))
        result.append((h, data, faces))
    return result, len(plan)


def local_weapon_hq(model, weapon):
    # The QL loader binds materials by surface ordinal. Never split a slot.
    charts, _ = refine_weapon(weapon_charts(model, weapon), weapon)
    if weapon == "plasma":
        charts, _ = refine_weapon(charts, weapon, second=True)
    return bevel_model(model, charts, plate_width(weapon), 9)


def bevel_model(model, charts, width, min_span):
    trimmed = bevel_charts(charts, width=width, min_span=min_span)
    parts = [data for _, data, _ in join_weapon_panels(trimmed)]
    h=list(model.header)
    require(len(parts)==h[6] and len(parts)<=32,"Unexpected weapon materials")
    frames=expanded_frame_bounds(model.frames,parts)
    h[8]=HEADER.size
    h[9]=h[8]+len(frames)
    h[10]=h[9]+len(model.tags)
    h[11]=h[10]+sum(map(len,parts))
    return HEADER.pack(*h)+frames+model.tags+b''.join(parts)


def plasma_window(raw):
    """Fit the two animated panes and their sloped returns to the side walls.

    Only the narrow outer chamfer uses the opaque housing material.
    Preserve the original UV corners on the animated inset and both tags.
    """
    model = load_model(raw)
    if model.header[4] != 1 or len(model.surfaces) != 4:
        return raw
    body, glow = model.surfaces[0], model.surfaces[3]
    if not (body[0][1].rstrip(b"\0") == b"w_plasma01" and
            glow[0][1].rstrip(b"\0") == b"w_plasma04"):
        return raw
    def unpack(surface):
        h, data, faces = surface
        return (list(VERTEX.iter_unpack(data[h[10]:h[11]])),
                list(UV.iter_unpack(data[h[9]:h[10]])), list(faces))
    metal = unpack(body)
    old, coords, _ = unpack(glow)
    pane = ([], [], [])
    if not all(565 < x < 795 and 155 < abs(y) < 232 and 180 < z < 315 for x,y,z,n in old):
        return raw

    def quad(target, points, texcoords, side):
        verts, uvs, tris = target
        a,b,c,d = range(len(verts),len(verts)+4)
        n = face_normal(points[0], points[2], points[1])
        if n[1]*side < 0:
            b,d = d,b
            n = tuple(-v for v in n)
        verts.extend((*p,encode_normal(n)) for p in points)
        uvs.extend(texcoords)
        tris.extend(((a,b,c),(a,c,d)))

    corners = ((-1,-1),(1,-1),(1,1),(-1,1))
    for side, x0, y0, z0 in ((-1,681,-192,245),(1,679,170,248)):
        # The wall is closed. Set the luminous pane just above it and
        # retain one low chamfer instead of a projecting metal box.
        rings = [[(x0+sx*rx, y0+side*depth, z0+sz*rz) for sx,sz in corners]
                 for rx,rz,depth in ((103,54,-3),(96,47,10),(90,41,6))]
        outer, lip, inner = rings
        for i in range(4):
            j = (i+1)%4
            u, v = .718, .634 if i in (0,2) else .681
            length = .040 if i in (0,2) else .020
            quad(metal,(outer[i],outer[j],lip[j],lip[i]),
                 ((u,v),(u+length,v),(u+length,v+.012),(u,v+.012)),side)
        uv = []
        for sx,sz in corners:
            p = (x0+92*sx,y0+side*28,z0+44*sz)
            k = min(range(len(old)),key=lambda i: math.dist(old[i][:3],p))
            if math.dist(old[k][:3],p) > 6:
                return raw
            uv.append(coords[k])
        # Extend the animated UV field over the inner return. The
        # shared UVs on the four corners avoid a stationary dark border.
        extended = [(.5+(u-.5)*47/41, .5+(v-.5)*96/90) for u,v in uv]
        for i in range(4):
            j = (i+1)%4
            quad(pane,(lip[i],lip[j],inner[j],inner[i]),
                 (extended[i],extended[j],uv[j],uv[i]),side)
        quad(pane,inner,uv,side)
    require(len(metal[0]) < 4096 and len(metal[2]) < 8192,"Plasma frame exceeds MD3 budget")
    parts = [data for _,data,_ in model.surfaces]
    for index, surface, target in ((0,body,metal),(3,glow,pane)):
        parts[index] = repack_surface(*surface[:2],*target)[1]
    header = list(model.header)
    header[-1] = header[-2] + sum(map(len,parts))
    return HEADER.pack(*header) + expanded_frame_bounds(model.frames,parts) + model.tags + b"".join(parts)


def weapon_family(name, raw, model, binding, baseline_triangles, *, authored=False):
    """Split shared arcs consistently across charts. Preserve authored meshes and hard corners."""
    is_shotgun = not authored and name.endswith("/shotgun/shotgun_hq.md3")
    edge_groups = {}
    for surface_index, (info, data, faces) in enumerate(model.surfaces):
        count = info[5]
        frames = tuple(VERTEX.iter_unpack(data[info[10]:info[11]]))
        tracks = tuple(tuple(frames[f * count + i][:3] for f in range(info[3]))
                       for i in range(count))
        edges = {tuple(sorted(pair)) for face in faces
                 for pair in zip(face, face[1:] + face[:1])}
        for a, b in sorted(edges):
            key = tuple(sorted((tracks[a], tracks[b])))
            edge_groups.setdefault(key, []).append((surface_index, (a, b)))

    # A chord may cross multiple surfaces and UV islands. Only curve it when
    # every copy agrees on the vertex normals and the geometry is stationary.
    curved = {}
    eligible = []
    for key, seams in edge_groups.items():
        if key[0] == key[1]:
            continue
        if is_shotgun and len(key[0])==1:
            a,b=(t[0] for t in key)
            # Split the long flat top chords at every UV seam and across
            # longitudinal diagonals. Never span the gap between barrels.
            def crown(p):
                x,y,z=p
                dy=abs(y+21)-78
                return (x>=840 and z>=120 and dy>=-59 and
                        (abs(z-203+18*(dy/58)**2)<4 if dy<0 else
                         abs(math.hypot(dy,z-124)-79)<4))
            if (crown(a) and crown(b) and (a[1]+21)*(b[1]+21)>0 and
                17<math.dist(a[1:],b[1:])<66):
                mid=tuple(round((u+v)*.5) for u,v in zip(a,b))
                curved[tuple(p[0] for p in key)]=mid
                eligible.append((key,seams))
                continue
        if not authored and len(key[0])==1 and ("/rocketl/" in name or "/railgun/" in name):
            # Both the transverse chords and the diagonals need the same radius.
            # Use the measured tilt of the barrel axis. Skip the fins and vents.
            rocket="/rocketl/" in name
            def radial(pt):
                x,y,z=pt
                return (y+16+x*.0055,z-89) if rocket else (y+24+x*.006,z-184)
            a,b=(t[0] for t in key)
            ra,rb=radial(a),radial(b)
            radius=182 if rocket else 198
            if (min(a[0],b[0])>=(530 if rocket else -215) and
                min(a[2],b[2])>(115 if rocket else 295) and
                max(abs(math.hypot(*pt)-radius) for pt in (ra,rb))<=6 and
                20<math.dist(ra,rb)<85 and abs(math.hypot(*ra)-math.hypot(*rb))<5):
                m=tuple((x+y)*.5 for x,y in zip(a,b))
                dy,dz=radial(m)
                gain=(math.hypot(*ra)+math.hypot(*rb))*.5/math.hypot(dy,dz)-1
                curved[(a,b)]=(round(m[0]),round(m[1]+dy*gain),round(m[2]+dz*gain))
                eligible.append((key,seams))
                continue
        exact = all((x+y)%2 == 0 for left,right in zip(*key) for x,y in zip(left,right))
        if not authored and len(key[0]) == 1:
            samples = []
            for surface,(a,b) in seams:
                info,data,_ = model.surfaces[surface]
                left,right = (VERTEX.unpack_from(data,info[10]+i*8) for i in (a,b))
                # Radial shading must agree with the fitted circular arc.
                offset = curvature_offset(left,right,True)
                length = math.dist(left[:3],right[:3])
                if is_shotgun and (abs(left[0]-right[0])>2 or min(left[2],right[2])<120 or min(abs(left[1]+21),abs(right[1]+21))<70):break
                # Do not bend a planar bevel from a legacy smoothed normal pair.
                if not is_shotgun and (abs(left[0]-right[0]) > 2 or length > 100 or
                                       dot(normal(left[3]),normal(right[3])) < .73):
                    break
                if length < 8 or not 0.9 <= math.hypot(*offset) <= min(9., .11*length):
                    break
                samples.append(curvature_vertex(left,right,True))
            if len(samples)==len(seams) and len(set(samples))==1:
                curved[tuple(p[0] for p in key)] = samples[0]
            elif not exact:
                continue
        elif not exact:
            continue
        eligible.append((key,seams))
    eligible.sort(key=lambda item: (-math.dist(item[0][0][0], item[0][1][0]), item[0]))
    exports = []
    tiers = [baseline_triangles]

    def arc_vertex(_frame, points, a, b):
        key = tuple(sorted((points[a][:3], points[b][:3])))
        if key in curved:
            return curved[key]
        return tuple((x + y) // 2 for x, y in zip(points[a][:3], points[b][:3]))

    for suffix, fraction in (("_hq", 1.0), ("_h0", .65), ("_h1", .3), ("_h2", 0.0)):
        if not authored and suffix=="_hq" and model.header[4]==1:
            weapon = name.split("/")[-2]
            data = local_weapon_hq(model, weapon)
            if weapon == "plasma":
                data = plasma_window(data)
            if weapon == "rocketl":
                data = rocket_vent_liner(rocket_lower_tube(data))
            exports.append((name, data, binding))
            tiers.append(sum(len(surface[2]) for surface in load_model(data).surfaces))
            continue
        edge_plan = [[] for _ in model.surfaces]
        for _, seams in eligible[:math.ceil(fraction * len(eligible))]:
            for surface, edge in seams:
                edge_plan[surface].append(edge)
        # Reject a split across all copies if any child could invert.
        while any(edge_plan) and curved:
            remove = set()
            for i,(info,buf,faces) in enumerate(model.surfaces):
                edges = set(edge_plan[i])
                if not edges:
                    continue
                safe = animation_safe_edges(info,buf,faces,edges.copy(),continuous=True,vertex_at=arc_vertex)
                remove.update((i,e) for e in edges-safe)
            if not remove:
                break
            for seams in edge_groups.values():
                if any(s in remove for s in seams):
                    for i,e in seams:
                        if e in edge_plan[i]:
                            edge_plan[i].remove(e)
        if any(edge_plan):
            _, data = generate(raw, edge_plan=[plan for plan, surface in zip(edge_plan, model.surfaces)
                                               if surface[2]],
                               vertex_factory=lambda _surface: arc_vertex)
        else:
            data = raw
        if is_shotgun:
            data = shotgun_housing(data)
        elif not authored and model.header[4] == 1:
            data = clean_weapon_normals(data)
        if not authored and model.header[4] == 1:
            # Coarser choices still catch light on major edges. Preserve the
            # stock surface order used to bind the local material atlas.
            width, span = {"_h0": (5.5, 48), "_h1": (5., 92), "_h2": (4., 164)}[suffix]
            tier = load_model(data)
            data = bevel_model(tier, tier.surfaces, width, span)
            if name.endswith("/rocketl/rocketl_hq.md3"):
                data = rocket_vent_liner(rocket_lower_tube(data))
            if name.endswith("/plasma/plasma_hq.md3"):
                data = plasma_window(data)
        exports.append((name.removesuffix("_hq.md3") + suffix + ".md3", data, binding))
        tiers.append(sum(len(surface[2]) for surface in load_model(data).surfaces))
    return exports, {"authored": authored, "arc_candidates": len(curved), "triangles": tiers, "frames": model.header[4]}


def build_hq(source_path, name, stock, override, guard_animation, taunt_join):
    weapon = stock.startswith("models/weapons2/")
    if override is not None:
        data, binding = override
        with ZipFile(source_path) as source:
            original = load_model(read_entry(source, source.getinfo(stock)))
        return weapon_family(name, data, load_model(data), binding,
                             sum(len(surface[2]) for surface in original.surfaces), authored=True)
    try:
        with ZipFile(source_path) as source:
            entry = source.getinfo(stock)
            raw = read_entry(source, entry)
        binding = f"ova-hq-v1:{entry.CRC:08x}:{entry.file_size}".encode("ascii")
        if weapon:
            model = load_model(raw)
            return weapon_family(name, raw, model, binding,
                                 sum(len(surface[2]) for surface in model.surfaces))
        if taunt_join is not None:
            from torso_motion import doom_stock_hq
            original, data = doom_stock_hq(raw, taunt_join)
        else:
            original, data = generate(raw, guard_animation=guard_animation)
        model = load_model(data)
        counts = [sum(surface[0][6] for surface in mesh.surfaces) for mesh in (original, model)]
        require(counts[0] <= counts[1], f"Invalid HQ topology for {stock}")
    except (KeyError, BadZipFile, ValueError) as error:
        return [], {"fallback": str(error)}
    binding = f"ova-hq-v1:{entry.CRC:08x}:{entry.file_size}".encode("ascii")
    return [(name, data, binding)], {"triangles": counts, "frames": model.header[4]}


def prepare(installation, profile, models, *, cache_dir=None, report=lambda *_: None, doom_hq_join=None,
            executor=None, workers=1):
    from local_asset_cache import cache_package, source_identity, source_inputs, tool_inputs
    source_path = installation / "baseq3/pak00.pk3"
    identity = source_identity(source_path)
    root = cache_dir or profile / "cache/ova/ql"
    players = root / "players-lod3.pk3"
    weapons = root / "weapons-lod3.pk3"
    tools = tool_inputs(__file__, Path(__file__).with_name("prepare_hq_models.py"))
    with ZipFile(source_path) as source:
        manual = retain_weapons(weapons if weapons.exists() else root / "hq-models-v1.pk3", source)
        generated_weapons = []

        def jobs(weapon_group):
            assets = [(f"{model}-{part}", f"models/players/{model}/{part}", "") for model in models
                      for part in ("head", "lower", "upper")]
            assets += [(f"{weapon}{part}-weapon", f"models/weapons2/{weapon}/{weapon}{part}", "ova/ql/")
                       for weapon, part in WEAPON_PARTS]
            for asset, stem, prefix in assets:
                if bool(prefix) != weapon_group:
                    continue
                report("checking", asset)
                name = f"{prefix}{stem}_hq.md3"
                stock = f"{stem}.md3"
                override = manual.get(name)
                if prefix and override is None:
                    generated_weapons.append(name)
                inputs = {"sources": source_inputs(source, [stock]), "generator": tools,
                          "output": name, "topology": "weapon-rims-v10" if prefix else "adaptive-curvature-v2",
                          "authored_sha256": sha256(override[0]).hexdigest() if override else None}

                if stock == "models/weapons2/rocketl/rocketl.md3" and override is None:
                    inputs["topology"] = "weapon-rims-v14"

                guard_animation = stock == "models/players/keel/lower.md3"
                if guard_animation:
                    inputs["topology"] = "adaptive-curvature-v2-keel-lower-guard"
                match_taunt = stock == "models/players/doom/upper.md3" and doom_hq_join is not None
                if match_taunt:
                    inputs["topology"] = "doom-hq-taunt-edges"
                    inputs["taunt_join"] = doom_hq_join
                    inputs["generator"] = {**tools, **tool_inputs(Path(__file__).with_name("torso_motion.py"))}

                yield asset, inputs, partial(build_hq, source_path, name, stock, override, guard_animation,
                                             doom_hq_join if match_taunt else None)

        def validate_source():
            require(source_identity(source_path) == identity, "Local source changed during export")

        def previous_inputs(inputs):
            if inputs["topology"] == "weapon-rims-v14":
                return
            # Reuse verified non-rocket geometry across the liner UV correction.
            yield {**inputs, "generator": {**inputs["generator"], Path(__file__).name:
                "0005c67d540ba780b8bacf12d78b8c52032b1ab3e241c025087483ea55faccca"}}
            yield {**inputs, "generator": {**inputs["generator"], Path(__file__).name:
                "2e9cc8320525c0edd42933546bdaaab22098b1586bffa9171b48eb7bcec4646f"}}
            yield {**inputs, "generator": {**inputs["generator"], Path(__file__).name:
                "2c77a7e0e74d0f052eea83f5e1ac34949819da45c196e92820df69162b587eb6"}}
            yield {**inputs, "generator": {**inputs["generator"], Path(__file__).name:
                "a48dfa5a873743625dc463c29a98152949ab0d1cebef9db7c1f8923a45966983"}}
            if inputs["topology"] == "weapon-rims-v10":
                return
            for digest in ("bc781c6a12388c5ced87568d7e17d67d8cbffc5554d55f1e597f1a1795a44142",
                           "aa73895e04be0fe45b0b4e9bcb39b0c37adf428bb6c357e8cf765d3ee56f38b7",
                           "72bfb8b4194f4736b1ad5c7737ad828e05537ce49a07a3b84b4c893cfeec106b",
                           "330720a1836210a8fe479dabf717bbcc26732326589168b8e1c35e99cb58c916",
                           "b6b252e4c7699f22da85ee1c2e2c637af1936e5cc4bb65094fc082a00b8361d5",
                           "74d982ed8b1f47877a34b255c02af2e2184e7bc4aa48d40c5926139aba601ae6"):
                yield {**inputs, "generator": {**inputs["generator"], Path(__file__).name: digest}}
            if inputs["topology"] == "doom-hq-taunt-edges":
                return
            # The HQ cache wiring does not change the mesh generator.
            for digest in ('5ad2f5e0c4b4b1db5f0626078bb9fc353fa8c647adb038f9fb1ebbd9020d6cc4',
                           'ae778b2cd731baeb4bf7ca8825419422bf61f83cf74dc0a1164e262a4f7da3e9'):
                yield {**inputs, "generator": {**inputs["generator"], Path(__file__).name: digest}}
            if inputs["topology"] != "adaptive-curvature-v2":
                return
            # The preceding recipe produced byte-identical unaffected models.
            # Accept its two Git checkout line-ending variants once.
            for digest in ('0980067ef9853760013c05492f7665bef006035b0ccfeaffac0f78d21c3b5725', '953ceec7a807fb459a711c3c7aa89e480ed1526c8e6cbf469adbc36a241d9e61'):
                yield {**inputs, "generator": {**inputs["generator"], Path(__file__).name: digest}}

        result = cache_package(players, MANIFEST, jobs(False), validate_source, report,
                               previous_inputs=previous_inputs, executor=executor, workers=workers)
        weapon_result = cache_package(weapons, MANIFEST, jobs(True), validate_source, report,
                                      {"generated_weapons": generated_weapons},
                                      previous_inputs=previous_inputs, executor=executor, workers=workers)
        result["exports"].update(weapon_result["exports"])
        result["generated"] += weapon_result["generated"]
        return result


if __name__ == "__main__":
    main()
