#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bake geometry-driven private material channels for local weapon models."""
from collections import defaultdict
from functools import partial
from math import ceil, floor, hypot, sqrt
from pathlib import Path, PurePosixPath
import re
from struct import Struct
from zipfile import ZipFile

from audit_map_resources import braced_records
from local_asset_cache import cache_package, source_identity, source_inputs, tool_inputs
from prepare_hq_models import load_model, read_entry, require

MANIFEST = "ova-weapon-materials.json"
ROOT = "ova/ql/materials/wmat/"
STOCK = "models/weapons2/"
MODEL = re.compile(r"models/weapons2/([a-z0-9_-]+)/([a-z0-9_-]+)\.md3")
MATERIAL = re.compile(r"models/weapons2/([a-z0-9_-]+)/([a-z0-9_-]+)")
SCRIPT = "scripts/models.shader"
IMAGE_SUFFIXES = (".tga", ".jpg", ".jpeg", ".png", ".dds")
UV = Struct("<2f")
VERTEX = Struct("<3hH")
TGA = Struct("<BBBHHBHHHHBB")
SIZE = 512

# Material identities come from weapon and surface roles, not diffuse luminance.
# Values are roughness, metallic response, dielectric/legacy F0 and relief.
FINISHES = {
    "cut": (.33, .62, .104, .33),
    "steel": (.43, .58, .081, .37),
    "alloy": (.405, .57, .080, .35),
    "coating": (.49, .19, .055, .26),
    "polymer": (.78, .00, .040, .07),
    "rubber": (.88, .00, .030, .05),
}
BODY = {
    "bfg": "coating", "gauntlet": "steel", "grapple": "coating",
    "grenadel": "coating", "lightning": "alloy", "machinegun": "steel",
    "plasma": "coating", "railgun": "alloy", "rocketl": "coating",
    "shotgun": "steel",
}
# Stock surface names that are mechanical parts on shared weapon atlases.
ROLES = {
    "gauntlet2": "alloy", "grapple_j": "steel", "bfg_k": "steel",
    "railgun3": "steel", "railgun4": "polymer", "rocketl2": "steel",
}
PHYSICAL = {
    "bfg", "bfg_k", "gauntlet1", "gauntlet2", "grapple", "grapple_j",
    "grenadel", "lightning2", "machinegun", "plasma", "railgun1", "railgun3",
    "railgun4", "rocketl", "rocketl2", "shotgun",
}

def vector(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def normal(a, b, c):
    x, y, z = vector(b, a)
    u, v, w = vector(c, a)
    cross = (y * w - z * v, z * u - x * w, x * v - y * u)
    length = sqrt(dot(cross, cross))
    return tuple(component / length for component in cross) if length else (0, 0, 0)


def material_name(value):
    path = PurePosixPath(value.lower())
    return path.with_suffix("").as_posix() if path.suffix in IMAGE_SUFFIXES else path.as_posix()


def surface_names(header, data):
    return [material_name(data[offset:offset + 64].split(b"\0", 1)[0].decode("ascii"))
            for offset in range(header[8], header[8] + 68 * header[4], 68)]


def surface_finish(name, default):
    # Surface labels are allowed to refine a shared atlas.
    if re.search(r"(^|[_-])(rubber|grip|pad)([_-]|[0-9]|$)", name):
        return "rubber"
    if re.search(r"(^|[_-])(plastic|polymer|handle)([_-]|[0-9]|$)", name):
        return "polymer"
    if re.search(r"(^|[_-])(barrel|bolt|steel|tube|rail)([_-]|[0-9]|$)", name):
        return "steel"
    return default


def map_source(name, original, index):
    """Find the static lit layer while retaining the original stage order."""
    groups = []
    depth = 0
    stage = None
    for token, line in original:
        if token == "{":
            depth += 1
            if depth == 1:
                stage = []
        elif token == "}":
            depth -= 1
            if depth == 0:
                groups.append(stage)
        elif depth == 1:
            stage.append((token, line))

    selected = None
    for group in groups:
        words = [token.lower() for token, _ in group]
        if "rgbgen" not in words or "lightingdiffuse" not in words:
            continue
        if "tcgen" in words and any(kind in words for kind in ("environment", "vector", "lightmap")):
            continue
        for pos, word in enumerate(words[:-1]):
            if word in ("map", "clampmap"):
                selected = words[pos + 1]
                break
        if selected:
            break
    if not selected and original:
        return None
    selected = selected or name
    base = material_name(selected)
    return index.get(selected) or next((index[base + ext] for ext in IMAGE_SUFFIXES if base + ext in index), None)


def stock_materials(package):
    index = {name.lower(): name for name in package.namelist()}
    source = package.getinfo(index[SCRIPT])
    require(source.file_size <= 256 * 1024, "Local weapon shader index exceeds supported size")
    materials = {name.lower(): body for name, body in braced_records(package.read(source))}
    inventory = defaultdict(list)
    for key in sorted(index):
        match = MODEL.fullmatch(key)
        if not match:
            continue
        weapon, stem = match.groups()
        if weapon not in BODY or not re.fullmatch(re.escape(weapon) + r"(?:_barrel)?(?:_[12])?", stem):
            continue
        path = index[key]
        model = load_model(read_entry(package, package.getinfo(path)))
        for header, data, faces in model.surfaces:
            if not faces:
                continue
            for name in surface_names(header, data):
                hit = MATERIAL.fullmatch(name)
                if not hit or hit[1] != weapon or hit[2] not in PHYSICAL:
                    continue
                inventory[name].append(path)
    for name, parts in sorted(inventory.items()):
        original = materials.get(name, [])
        image = map_source(name, original, index)
        if image:
            yield name, tuple(sorted(set(parts))), image, original


def occupy(uv, finish, finishes):
    """Rasterize a UV island into a material mask."""
    x, y = uv[0]
    ux, uy = vector(uv[1], uv[0])
    vx, vy = vector(uv[2], uv[0])
    det = ux * vy - uy * vx
    if abs(det) < .00001:
        return
    lo_x, hi_x = max(0, floor(min(p[0] for p in uv))), min(SIZE, ceil(max(p[0] for p in uv)))
    lo_y, hi_y = max(0, floor(min(p[1] for p in uv))), min(SIZE, ceil(max(p[1] for p in uv)))
    for row in range(lo_y, hi_y):
        dy = row + .5 - y
        for col in range(lo_x, hi_x):
            dx = col + .5 - x
            u, v = (dx * vy - dy * vx) / det, (dy * ux - dx * uy) / det
            if u >= 0 and v >= 0 and u + v <= 1:
                key = row * SIZE + col
                if finishes[key] is None or finish == "cut":
                    finishes[key] = finish


def profile_edge(uv, opposite, sharpness, ridge, slopes, occlusion):
    a, b = (opposite + 1) % 3, (opposite + 2) % 3
    x, y = uv[a]
    dx, dy = vector(uv[b], uv[a])
    edge_length = hypot(dx, dy)
    if edge_length < .5:
        return
    tx, ty = dx / edge_length, dy / edge_length
    nx, ny = -ty, tx
    ox, oy = vector(uv[opposite], uv[a])
    altitude = nx * ox + ny * oy
    if abs(altitude) < .7:
        return
    if altitude < 0:
        nx, ny = -nx, -ny
    width = min(6.0, abs(altitude) * .25)
    for row in range(max(0, floor(min(y, uv[b][1]) - width)), min(SIZE, ceil(max(y, uv[b][1]) + width))):
        for col in range(max(0, floor(min(x, uv[b][0]) - width)), min(SIZE, ceil(max(x, uv[b][0]) + width))):
            px, py = col + .5 - x, row + .5 - y
            along, depth = px * tx + py * ty, px * nx + py * ny
            if along < 0 or along > edge_length or not (0 <= depth < width):
                continue
            # Fade subpixel segments into their neighbours at both ends.
            taper = min(1.0, (min(along, edge_length-along) + .5) / min(1.5, width))
            value = sharpness * taper * (1.0 - depth / width) ** 2
            key = row * SIZE + col
            if value > slopes[key][2]:
                slopes[key] = (nx * value * ridge, ny * value * ridge, value)
            if ridge < 0:
                occlusion[key] = max(occlusion[key], value)


def contact_visibility(parts, name, resolution=112, rays=32):
    """Bake a short-range, cosine-weighted visibility field in local UV space.

    Orthographic bins only accelerate lookup. Each candidate triangle is
    intersected at the receiver position. No depth image or view-dependent
    lighting is stored. MD3 triangle winding is opposite the shading normal.
    """
    from math import cos, sin
    accum = [0.] * (resolution ** 2)
    counts = [0] * len(accum)
    for model in parts:
        triangles, receivers = [], []
        require(sum(len(f) for _,_,f in model.surfaces) <= 16384, "Weapon triangle budget exceeded")
        for h, data, faces in model.surfaces:
            pts = [v[:3] for v in VERTEX.iter_unpack(data[h[10]:h[10]+8*h[5]])]
            uv = list(UV.iter_unpack(data[h[9]:h[9]+8*h[5]]))
            selected = name in surface_names(h, data)
            for face in faces:
                p, q, r = (pts[k] for k in face)
                n = normal(p, r, q)
                if n == (0, 0, 0):
                    continue
                require(all(abs(k) <= 8192 for pt in (p,q,r) for k in pt), "Weapon outside local bake bounds")
                triangles.append((p, q, r))
                if not selected:
                    continue
                (x, y), (u, v), (s, t) = [(uv[k][0]*resolution, uv[k][1]*resolution) for k in face]
                dx, dy, fx, fy = u-x, v-y, s-x, t-y
                det = dx*fy-fx*dy
                if abs(det) < 1.e-7:
                    continue
                a, b, c = p
                e, f, g = vector(q, p)
                i, j, k = vector(r, p)
                for row in range(max(0, floor(min(y,v,t))), min(resolution, ceil(max(y,v,t)))):
                    for col in range(max(0, floor(min(x,u,s))), min(resolution, ceil(max(x,u,s)))):
                        m = ((col+.5-x)*fy-(row+.5-y)*fx)/det
                        l = ((row+.5-y)*dx-(col+.5-x)*dy)/det
                        if min(m,l,1-m-l) >= 0:
                            require(len(receivers) < 8*resolution**2, "Excessive weapon UV overlap")
                            receivers.append((row*resolution+col, a+m*e+l*i, b+m*f+l*j, c+m*g+l*k, *n))
        if not receivers:
            continue
        blocked, total = [0.]*len(receivers), [0.]*len(receivers)
        # Cell width and contact range are in MD3 fixed-point coordinates.
        cell, radius = 64., 224.
        for ray in range(rays):
            z = 1.-2.*(ray+.5)/rays
            w = sqrt(1.-z*z)
            ca, sa = cos(ray*2.39996323), sin(ray*2.39996323)
            lx, ly = w*ca, w*sa
            grid = defaultdict(list)
            def project(p):
                a,b,c = p
                return (-sa*a+ca*b, -z*(ca*a+sa*b)+w*c, lx*a+ly*b+z*c)
            for tri in triangles:
                (x,y,d),(u,v,a),(s,t,b) = map(project,tri)
                det = (u-x)*(t-y)-(s-x)*(v-y)
                if abs(det) < 1.e-7:
                    continue
                item=(x,y,d,(t-y)/det,(x-s)/det,(y-v)/det,(u-x)/det,a-d,b-d)
                for row in range(floor(min(y,v,t)/cell),floor(max(y,v,t)/cell)+1):
                    for col in range(floor(min(x,u,s)/cell),floor(max(x,u,s)/cell)+1):
                        grid[col,row].append(item)
            for index, (_,a,b,c,nx,ny,nz) in enumerate(receivers):
                weight = lx*nx+ly*ny+z*nz
                if weight <= 0.:
                    continue
                total[index] += weight
                x,y,d = -sa*a+ca*b, -z*(ca*a+sa*b)+w*c, lx*a+ly*b+z*c
                nearest = radius
                for u,v,h,xx,xy,yx,yy,du,dv in grid.get((floor(x/cell),floor(y/cell)),()):
                    m = (x-u)*xx+(y-v)*xy
                    if not 0 <= m <= 1:
                        continue
                    l = (x-u)*yx+(y-v)*yy
                    if 0 <= l <= 1-m:
                        distance = h-d+m*du+l*dv
                        if 1.5 < distance < nearest:
                            nearest = distance
                blocked[index] += weight*(1.-nearest/radius)
        for index,(slot,*_) in enumerate(receivers):
            # Average mirrored UVs. Never multiply several shadows together.
            accum[slot] += blocked[index]/max(1.e-6,total[index])
            counts[slot] += 1
    values = [a/max(1,b) for a,b in zip(accum,counts)]
    # Filter occupied texels only, and extend into the mip border.
    for _ in range(2):
        previous = values[:]
        valid = counts[:]
        for slot, value in enumerate(previous):
            row, col = divmod(slot,resolution)
            neighbours = (slot-(col>0), slot+(col+1<resolution),
                          slot-resolution*(row>0), slot+resolution*(row+1<resolution))
            available = [previous[k] for k in neighbours if valid[k]]
            if available:
                centre = 4 if valid[slot] else 0
                values[slot] = (centre*value+sum(available))/(centre+len(available))
                counts[slot] = 1
    return values


def resample_contact(values, size):
    n = int(sqrt(len(values)))
    axis = []
    for k in range(size):
        x = max(0.,min(n-1.,(k+.5)*n/size-.5))
        axis.append((int(x),min(n-1,int(x)+1),x-int(x)))
    for y, y1, v in axis:
        i, j = y*n, y1*n
        for x, x1, u in axis:
            yield ((1.-u)*values[i+x]+u*values[i+x1])*(1.-v)+((1.-u)*values[j+x]+u*values[j+x1])*v


def surface_detail(src, image):
    """Bounded detail from the installed diffuse, in the bake's top-left UV space.

    Work at native resolution before filtering to the material grid. Reject
    low-frequency lighting and large atlas jumps. Transparent pixels and thin
    emissive overlays must not emboss the underlying metal.
    """
    from io import BytesIO
    from PIL import Image, ImageFilter
    entry = src.getinfo(image)
    require(entry.file_size <= 8 * 1024 * 1024, "Weapon texture too large")
    with Image.open(BytesIO(src.read(entry))) as im:
        require(max(im.size) <= 2048, "Unsupported weapon texture dimensions")
        rgba = im.convert("RGBA")
        luminance = rgba.convert("L")
    w,h = rgba.size
    pixels = rgba.tobytes()
    source = luminance.tobytes()
    mid = luminance.filter(ImageFilter.GaussianBlur(.85)).tobytes()
    broad = luminance.filter(ImageFilter.GaussianBlur(2.3)).tobytes()
    field = bytearray([128]) * (w*h)
    mask = bytearray(w*h)
    for y in range(2,h-2):
        for i in range(y*w+2,y*w+w-2):
            r,g,b,a = pixels[4*i:4*i+4]
            if a < 240:
                continue
            # Substrate comes from the mesh. Pigment, glowing accents and
            # unlit padding can only reduce the local exposed metal fraction.
            chroma = max(r,g,b)-min(r,g,b)
            coverage = min(1.,max(0.,(95-chroma)/67.),max(0.,(source[i]-14)/43.))
            mask[i] = round(coverage*255)
            if not 22 < source[i] < 224 or chroma > 74:
                continue
            support=max(min(source[i-2],source[i+2]),min(source[i-2*w],source[i+2*w]))
            if support<=source[i]+2:
                continue
            neighbours=(i-1,i+1,i-w,i+w,i-2,i+2,i-2*w,i+2*w)
            if min(pixels[4*k+3] for k in neighbours)<240:
                continue
            jump=max(abs(source[k]-source[i]) for k in neighbours)
            if jump>=48:
                continue
            # Only resolved depressions at two scales can modulate the
            # geometry-derived normals. Do not raise painted specular bands.
            valley=min(mid[i]-source[i],broad[i]-source[i])
            if valley>1:
                field[i] -= round(min(14,valley)*min(1.,(48-jump)/27.)*coverage)
    def filtered(plane, sigma):
        return Image.frombytes("L",(w,h),bytes(plane)).filter(
            ImageFilter.GaussianBlur(sigma)).resize((SIZE,SIZE),Image.Resampling.BILINEAR).tobytes()
    return filtered(field,.75),filtered(mask,.85)


def bake(parts, name, finish, detail=None):
    detail,substrate = detail if detail is not None else (None,None)
    shotgun = "/shotgun/" in name.lower()
    rail_body = name.lower().endswith("/railgun/railgun1")
    contact = resample_contact(contact_visibility(parts, name), SIZE)
    finishes = [None] * (SIZE * SIZE)
    slopes = [(0, 0, 0)] * (SIZE * SIZE)
    occlusion = [0.0] * (SIZE * SIZE)
    for model in parts:
        faces, edges = [], defaultdict(list)
        for header, data, triangles in model.surfaces:
            vertices, uv_start, point_start = header[5], header[9], header[10]
            positions = [v[:3] for v in VERTEX.iter_unpack(data[point_start:point_start + 8 * vertices])]
            uv = [(u * SIZE, v * SIZE) for u, v in UV.iter_unpack(data[uv_start:uv_start + 8 * vertices])]
            marked = name in surface_names(header, data)
            role = surface_finish(header[1].split(b"\0", 1)[0].decode("ascii", "replace").lower(), finish)
            for tri in triangles:
                points, chart = [positions[i] for i in tri], [uv[i] for i in tri]
                face = len(faces)
                faces.append((points, chart, normal(*points), marked))
                if marked:
                    # The entire machined muzzle section is bare steel,
                    # including steep returns, the root and the inside walls.
                    cut = "/rocketl/" in name and min(p[0] for p in points) >= 1450
                    occupy(chart, "cut" if cut else role, finishes)
                for opposite in range(3):
                    a, b = (opposite + 1) % 3, (opposite + 2) % 3
                    edges[tuple(sorted((points[a], points[b])))].append((face, opposite))
        for edge, owners in edges.items():
            if len(owners) != 2:
                continue
            (a, ia), (b, ib) = owners
            position_a, uv_a, n_a, marked_a = faces[a]
            position_b, uv_b, n_b, marked_b = faces[b]
            if not (marked_a or marked_b):
                continue
            bend = dot(n_a, n_b)
            if not -.70 < bend < .72:
                continue
            side_a = dot(n_b, vector(position_a[ia], edge[0]))
            side_b = dot(n_a, vector(position_b[ib], edge[0]))
            # One MD3 quantisation step on a long, narrow support triangle
            # can resemble a sharp bend. Bake only resolved physical lips.
            if max(abs(side_a), abs(side_b)) < 1.5 or side_a * side_b <= 0:
                continue
            # The rail housing has a separate back-cap island and an
            # animated window. Do not stamp a second specular ridge onto
            # the already rounded rim of either cut.
            if rail_body and min(p[2] for p in edge) > 175 and (
                    max(abs(p[0]+205) for p in edge) <= 12 or
                    all(170 <= p[0] <= 580 for p in edge)):
                continue
            ridge = 1 if side_a < 0 else -1
            confidence = min(1., min(abs(side_a), abs(side_b)) / 3.)
            strength = confidence * min(1.0, sqrt((1.0 - bend) * .55))
            if marked_a:
                profile_edge(uv_a, ia, strength, ridge, slopes, occlusion)
            if marked_b:
                profile_edge(uv_b, ib, strength, ridge, slopes, occlusion)

    # Stock UVs are expressed on a 256-unit atlas. Resolve the broad
    # painted seams independently from the filtered fine grain.
    normals, specular, packed, ambient = bytearray(), bytearray(), bytearray(), bytearray()
    def byte(value):
        return round(255 * min(1, max(0, value)))
    for slot, (nx, ny, seam) in enumerate(slopes):
        rough, metal, reflect, relief = FINISHES[finishes[slot] or finish]
        # Rounded exposed edges catch a tighter highlight. Recesses retain
        # matte oxide, including where adjacent parts share the same atlas.
        cavity = occlusion[slot]
        wear = max(0.,seam-cavity)
        if (finishes[slot] or finish) in ("steel","alloy","coating","cut"):
            metal += (1-metal)*wear*.34
            reflect += .042*wear
            rough += .22*cavity - .042*wear
        # Keep contact AO independent of albedo. Narrow highlights belong
        # to the machined bevel. Finish variation belongs to the surface.
        dx = dy = 0.
        if detail is not None and 0 < slot % SIZE < SIZE-1 and SIZE <= slot < len(detail)-SIZE:
            dx = (detail[slot-1] - detail[slot+1]) / 128.
            dy = (detail[slot-SIZE] - detail[slot+SIZE]) / 128.
            grain = (detail[slot]-128)/24.
            rough += .055*abs(grain)
        exposed = finishes[slot] == "cut"
        metal *= 1. - .24 * cavity
        rough = min(.90, max(.35, rough + (.015 if exposed else .044) - (.14 * cavity if exposed else 0.)))
        # Bound the tightest lobes on all locally prepared weapon finishes.
        rough = max(.44, rough)
        reflect = min(.087, reflect)
        if shotgun:
            # Grazing angles on the two barrels magnify narrow normal ridges.
            # Broaden the lobe and retain the machined silhouette.
            rough = max(.64, rough)
            reflect *= .65
            relief *= .36
            metal *= .80
        elif rail_body:
            rough = max(.57, rough)
            reflect *= .80
            relief *= .67
        elif "/machinegun/" in name or "/gauntlet/" in name:
            # Exposed upper rails and blades fill the foreground in first person.
            if "/machinegun/" in name:
                # Matte oxidised barrel, tighter reflection on the raised rail.
                rail = (slot//SIZE)<SIZE*.17
                rough = max(.46 if rail else .59,rough+(.035 if rail else .12))
                reflect *= 1.23 if rail else .85
                relief *= 1.18
                x, y = ((slot%SIZE+.5)*256/SIZE, (slot//SIZE+.5)*256/SIZE)
                if 40 < x < 252 and 1 < y < 17:
                    # Ground rail edges and the central plate joint.
                    inset = min(y-1.,17.-y)
                    edge = max(0.,1.-abs(inset-.94)/.94)
                    ny += (.88 if y<9 else -.88)*edge
                    dx += .36*max(0.,1.-abs(abs(x-129.5)-1.)/1.2)*(1 if x<129.5 else -1)
                    metal += (1-metal)*edge*.27
                    rough -= .058*edge
                elif 43 < y < 93:
                    # Diffuse already carries a painted streak. Feather the
                    # clearcoat into the curved upper jacket on both sides.
                    jacket = min(1., (y-43.)/7., (93.-y)/6.)
                    rough += jacket * (max(rough, .77)-rough)
                    metal *= 1.-.63*jacket
                    reflect *= 1.-.76*jacket
                    relief *= 1.-.35*jacket
            else:
                rough = max(.56, rough + .13)
            reflect *= .65
            relief *= .80
            metal *= .76
        elif "/rocketl/" in name:
            # Avoid a needle of reflected light on the stamped side plates.
            rough = max(.425, rough-.07)
            reflect *= 1.32
            relief *= 1.02
            metal += .23*(1.-metal)
        elif "/grenadel/" in name:
            # The top straps use the same atlas as the perforated casing.
            # Use a narrow satin bevel and a recessed, matte bore.
            x, y = ((slot%SIZE+.5)*256/SIZE, (slot//SIZE+.5)*256/SIZE)
            if 145 <= x <= 251 and 2 <= y <= 55:
                dist = min(abs(x-216),abs(x-236))
                bevel = max(0.,1.-abs(dist-1.15)/1.25)
                nx += (.64 if x<226 else -.64)*bevel
                reflect *= 1.+.38*bevel
                rough = max(.40,rough-.13*bevel)
                metal += .29*(1.-metal)*bevel
                cavity = min(cavity,.10) if dist<2.5 else cavity
            if 154 < x < 216 and 62 < y < 98:
                row = min(2,max(0,round((y-68)/11.5)))
                cy = 68.+row*11.5
                cx = 166.-(6.5 if row==1 else 0.)
                cx += 13.*round((x-cx)/13.)
                radius = hypot(x-cx,y-cy)
                if cx<213 and radius<4.8:
                    lip = max(0.,1.-abs(radius-3.05)/1.55)
                    scale = -lip*1.85/max(radius,.5)
                    nx += (x-cx)*scale
                    ny += (y-cy)*scale
                    cavity = max(cavity,min(.83,max(0.,(3.3-radius)*.37)))
                    rough = min(.88,rough+.23*cavity-.08*lip)
                    reflect *= 1.+.4*lip-.58*cavity
        reflect = min(.096, reflect) * (1. - (.16 if exposed else .36) * cavity)
        # The strongest contrast on a chart boundary is usually UV padding.
        bare = 1. if substrate is None else substrate[slot]/255.
        if finishes[slot] == "cut":
            bare = max(.70,bare)
        metal *= bare
        rough = min(.92,max(.425,rough+.095*(1.-bare)))
        reflect = .04 + (min(.070,reflect)-.04)*bare
        fine = min(.46, relief*1.8) * (1.-.9*min(1.,seam))
        nx, ny = nx * relief * .76 + dx*fine, ny * relief * .76 + dy*fine
        inv = 1 / sqrt(1 + nx * nx + ny * ny)
        normals.extend((byte(inv), byte(.5 + .5 * ny * inv), byte(.5 + .5 * nx * inv)))
        occluded = (1 - min(.36, cavity * .48)) * (1 - .61*next(contact))
        smooth = 1 - rough - .045 * seam
        color = byte(reflect * (1 - .12 * seam))
        specular.extend((color, color, color, byte(smooth)))
        packed.extend((0, byte(metal), byte(smooth)))
        ambient.extend((byte(occluded),) * 3)
    # The cache accepts at most 1 MiB per file including its TGA header.
    # Smoothness is already in packed.r. Keep the RGBA legacy path at 256.
    legacy = bytearray()
    for y in range(0,SIZE,2):
        for x in range(0,SIZE,2):
            i = (y*SIZE+x)*4
            j = i+SIZE*4
            for k in range(4):
                legacy.append((specular[i+k]+specular[i+4+k]+specular[j+k]+specular[j+4+k]+2)//4)
    return {"_n": normals, "_s": legacy, "_p": packed, "_a": ambient}


def shader_text(name, image, original, prefix):
    lines = []
    previous = None
    if original:
        for token, line in original:
            if line != previous or token in ("{", "}") or (lines and lines[-1] in ("{", "}")):
                lines.append(token)
            else:
                lines[-1] += " " + token
            previous = line
        # Keep all original animated and emissive stages and their order.
    else:
        lines = ["nopicmip", "{", f"map {image}", "rgbGen lightingDiffuse", "}"]
    extra = []
    for stage, suffix in (("normalMap", "_n"), ("specularMap", "_s"), ("pbrMap", "_p"),
                          ("ambientOcclusionMap", "_a")):
        extra.extend(("{", f"stage {stage}", f"map {prefix}{suffix}.tga", "}"))
    return ("\n".join([name, "{", *lines, *extra, "}", ""])).encode("ascii")


def finished_mesh(src, path):
    """Use the exact enhanced generation path, even on a cold material cache."""
    from prepare_local_hq import weapon_family
    raw = read_entry(src, src.getinfo(path))
    stock = load_model(raw)
    export = "ova/ql/" + path[:-4] + "_hq.md3"
    meshes, _ = weapon_family(export, raw, stock, b"", sum(len(t) for _,_,t in stock.surfaces))
    return load_model(next(data for key,data,_ in meshes if key == export))


def build_material(source_path, name, files, image, original, base_model):
    weapon, leaf = name.split("/")[-2:]
    finish = ROLES.get(leaf, BODY[weapon])
    prefix = f"wmat/{weapon}/{leaf}"
    with ZipFile(source_path) as src:
        source = src.getinfo(base_model)
        models = [finished_mesh(src, path) for path in files
                  if not re.search(r"_[12]\.md3$", path)]
        if not models:
            models = [finished_mesh(src, base_model)]
        channels = bake(models, name, finish, surface_detail(src, image))
    binding = f"ova-wm-v1:{source.CRC:08x}:{source.file_size}".encode("ascii")
    assets = [(ROOT + weapon + "/" + leaf + ".shader", shader_text(name, image, original, prefix), binding)]
    for suffix, data in channels.items():
        depth = 32 if suffix == "_s" else 24
        size = SIZE//2 if suffix=="_s" else SIZE
        header = TGA.pack(0, 0, 2, 0, 0, 0, 0, 0, size, size, depth, 0x20 | (8 if depth == 32 else 0))
        assets.append((ROOT + weapon + "/" + leaf + suffix + ".tga", header + data, binding))
    return assets, {"finish": finish, "image": image, "mesh_count": len(files)}


def prepare(installation, root, inventory, report, *, executor=None, workers=1):
    source_path = installation / "baseq3/pak00.pk3"
    identity = source_identity(source_path)
    generator = tool_inputs(__file__, Path(__file__).with_name("prepare_hq_models.py"),
                            Path(__file__).with_name("prepare_local_hq.py"),
                            Path(__file__).with_name("audit_map_resources.py"))
    with ZipFile(source_path) as source:
        def jobs():
            for name, models, image, body in inventory:
                weapon, leaf = name.split("/")[-2:]
                base_model = f"{STOCK}{weapon}/{weapon}.md3"
                inputs = {"sources": source_inputs(source, sorted({*models, image, SCRIPT, base_model})),
                          "material": name, "generator": generator}
                yield f"{weapon}-{leaf}", inputs, partial(build_material, source_path, name, models, image, body, base_model)

        def validate_source():
            require(source_identity(source_path) == identity, "Local source changed during material baking")

        require(inventory, "No optical or physical weapon material inputs were found")
        return cache_package(root / "weapons-materials-v1.pk3", MANIFEST, jobs(), validate_source, report,
                             executor=executor, workers=workers)
