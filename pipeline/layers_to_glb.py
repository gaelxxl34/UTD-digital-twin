"""Turn layers.json into a single 3D world model (world.glb) for Three.js.
Axes: x = east, y = up, z = -north (glTF / Three.js convention).
"""
import json, sys, random
import numpy as np
import trimesh
from shapely.geometry import Polygon, LineString, box, MultiPolygon, Point
from shapely.ops import unary_union
from shapely.validation import make_valid

src, out = sys.argv[1], sys.argv[2]
L = json.load(open(src))
hw, hh = L["meta"]["halfW"], L["meta"]["halfH"]
CLIP = box(-hw, -hh, hw, hh)
random.seed(7)


def pairs(p):
    return list(zip(p[0::2], p[1::2]))


def polys(g):
    if g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    if hasattr(g, "geoms"):
        out = []
        for x in g.geoms:
            out += polys(x)
        return out
    return []


def flat_mesh(geom, y, color):
    """Triangulate 2D shapely geometry into a flat mesh at height y."""
    verts, faces = [], []
    for p in polys(geom.intersection(CLIP)):
        if p.area < 0.02:
            continue
        try:
            v2, f = trimesh.creation.triangulate_polygon(p, engine="earcut")
        except Exception:
            continue
        base = len(verts)
        vv = np.array([[x, y, -z] for x, z in v2])
        # make every triangle face up (+y): normal = (b-a) x (c-a)
        a, b2, c = vv[f[:, 0]], vv[f[:, 1]], vv[f[:, 2]]
        ny = np.cross(b2 - a, c - a)[:, 1]
        f = np.where((ny < 0)[:, None], f[:, [0, 2, 1]], f)
        verts += vv.tolist()
        faces += (f + base).tolist()
    if not verts:
        return None
    m = trimesh.Trimesh(np.array(verts), np.array(faces), process=False)
    m.visual.vertex_colors = np.tile(np.array(color + [255], dtype=np.uint8), (len(verts), 1))
    return m


def hexrgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


meshes = {}

# ---- ground areas ----
AREA_STYLE = {"park": ("#6f8a4a", 0.03), "pitch": ("#3f7a3c", 0.05), "water": ("#4f7a78", 0.06),
              "parking": ("#56585a", 0.04), "sand": ("#b9a585", 0.035), "plaza": ("#bfbab0", 0.045)}
for kind, (col, y) in AREA_STYLE.items():
    geoms = []
    for a in L["areas"]:
        if a["k"] != kind:
            continue
        pts = pairs(a["p"])
        if len(pts) < 4:
            continue
        g = make_valid(Polygon(pts))
        geoms.append(g)
    if geoms:
        m = flat_mesh(unary_union(geoms), y, hexrgb(col))
        if m is not None:
            meshes[f"area_{kind}"] = m

# ---- footways / sidewalks ----
fw = unary_union([LineString(pairs(f["p"])).buffer(f["w"] / 2, resolution=2, cap_style=2)
                  for f in L["footways"] if len(f["p"]) >= 4])
m = flat_mesh(fw, 0.07, hexrgb("#bdb8ad"))
if m is not None:
    meshes["footways"] = m

# ---- roads: lane-accurate carriageways from OSM lane tags ----
import math
from shapely import affinity
from shapely.geometry import box as sbox
main_cls = {"motorway", "trunk", "primary", "secondary", "tertiary"}
MARKED = {"primary", "secondary", "tertiary", "unclassified", "trunk", "motorway"}


def lines_of(g):
    if g.is_empty:
        return []
    return list(g.geoms) if hasattr(g, "geoms") else [g]


def road_width(r):
    if r["c"] == "service":
        return r["w"]
    return (r["lf"] + r["lb"] + r["lc"]) * r["lw"]


def road_poly(r):
    ln = LineString(pairs(r["p"]))
    if abs(r.get("cr", 0)) > 0.05:
        try:
            ln = ln.offset_curve(-r["cr"])
        except Exception:
            pass
    return ln.buffer(road_width(r) / 2 + 0.25, resolution=3, cap_style=1)


main = [road_poly(r) for r in L["roads"] if r["c"] in main_cls and len(r["p"]) >= 4]
minor = [road_poly(r) for r in L["roads"] if r["c"] not in main_cls and len(r["p"]) >= 4]
main_u = unary_union(main)
minor_u = unary_union(minor).difference(main_u)
all_roads = unary_union([main_u, minor_u])
meshes["roads_main"] = flat_mesh(main_u, 0.10, hexrgb("#47494c"))
meshes["roads_minor"] = flat_mesh(minor_u, 0.095, hexrgb("#55575a"))


def dashed(line, on=3.0, off=9.0, w=0.15):
    out = []
    for ln in lines_of(line):
        d = 0.0
        while d < ln.length:
            a, b = ln.interpolate(d), ln.interpolate(min(d + on, ln.length))
            if a.distance(b) > 0.3:
                out.append(LineString([a, b]).buffer(w / 2, cap_style=2))
            d += on + off
    return out


def solid(line, w=0.12):
    return [ln.buffer(w / 2, cap_style=2) for ln in lines_of(line) if ln.length > 0.5]


def point_at(ln, s):
    s = max(0.0, min(ln.length, s))
    a, b = ln.interpolate(max(0, s - 1.0)), ln.interpolate(min(ln.length, s + 1.0))
    p = ln.interpolate(s)
    return p.x, p.y, math.atan2(b.y - a.y, b.x - a.x)


def arrow_shape(kinds):
    parts = []
    kinds = [k for k in kinds if k]
    if not kinds or kinds == ["none"]:
        return None
    parts.append(sbox(-3.2, -0.15, 0.6, 0.15))                      # stem
    for k in kinds:
        if k in ("through", "none"):
            parts += [sbox(0.4, -0.15, 1.4, 0.15), Polygon([(1.3, -0.55), (3.0, 0), (1.3, 0.55)])]
        elif "left" in k and "merge" not in k:
            parts += [sbox(0.3, -0.15, 0.6, 1.2), Polygon([(0.0, 1.15), (0.9, 1.15), (0.45, 2.3)])]
        elif "right" in k and "merge" not in k:
            parts += [sbox(0.3, -1.2, 0.6, 0.15), Polygon([(0.0, -1.15), (0.9, -1.15), (0.45, -2.3)])]
    return unary_union(parts)


def place(shape, x, y, ang, lat):
    g = affinity.rotate(shape, ang, origin=(0, 0), use_radians=True)
    return affinity.translate(g, x - math.sin(ang) * lat, y + math.cos(ang) * lat)


yellow, white, symbols = [], [], []
for r in L["roads"]:
    if len(r["p"]) < 4 or r["c"] == "service" or not r.get("mk", True):
        continue
    ln = LineString(pairs(r["p"]))
    lf, lb, lc, lw = r["lf"], r["lb"], r["lc"], r["lw"]
    W = (lf + lb + lc) * lw
    left = W / 2 - r.get("cr", 0)              # left edge, as a left-positive offset from the OSM line
    off = lambda e: left - e                   # lateral position e (metres from the left edge) -> offset
    curve = lambda e: ln.offset_curve(off(e)) if abs(off(e)) > 0.01 else ln
    marked = r["c"] in MARKED or (r["c"] == "residential" and r["o"] and lf >= 2)
    if not marked:
        continue
    try:
        if not r["o"]:
            if lc == 0:                                            # double yellow centre line
                yellow += solid(curve(lb * lw - 0.17)) + solid(curve(lb * lw + 0.17))
            else:                                                  # two-way centre turn lane
                for e, inner in ((lb * lw, 1), ((lb + lc) * lw, -1)):
                    yellow += solid(curve(e - 0.12 * inner)) + dashed(curve(e + 0.12 * inner), 3, 6)
            for k in range(1, lb):
                white += dashed(curve(k * lw))
        for k in range(1, lf):
            white += dashed(curve((lb + lc + k) * lw))
        if r["c"] in main_cls:                                     # edge lines
            (yellow if r["o"] else white).extend(solid(curve(0.2), 0.15))
            white += solid(curve(W - 0.2), 0.15)
    except Exception:
        pass
    L_ = ln.length
    # stop bars at signalised ends (oneway carriageways: signal sits at the stop line; two-way: set back)
    back = 1.5 if r["o"] else 11.0
    if r["sig1"] and L_ > back + 2:
        x, y, a = point_at(ln, L_ - back)
        e0, e1 = (lb + lc) * lw, W
        symbols.append(place(sbox(-0.3, -(e1 - e0) / 2, 0.3, (e1 - e0) / 2), x, y, a, off((e0 + e1) / 2)))
    if r["sig0"] and lb and L_ > back + 2:
        x, y, a = point_at(ln, back)
        symbols.append(place(sbox(-0.3, -lb * lw / 2, 0.3, lb * lw / 2), x, y, a + math.pi, off(lb * lw / 2)))
    # turn arrows from turn:lanes (forward lanes listed left -> right in travel direction)
    if r["tf"] and len(r["tf"]) == lf and L_ > 22:
        for i, kinds in enumerate(r["tf"]):
            sh = arrow_shape(kinds)
            if sh is None:
                continue
            for dist in ([18.0, 48.0] if L_ > 70 else [16.0]):
                x, y, a = point_at(ln, L_ - dist)
                symbols.append(place(sh, x, y, a, off((lb + lc + i + 0.5) * lw)))
    if r["tb"] and len(r["tb"]) == lb and L_ > 22:
        for i, kinds in enumerate(r["tb"]):
            sh = arrow_shape(kinds)
            if sh is None:
                continue
            x, y, a = point_at(ln, 16.0)
            symbols.append(place(sh, x, y, a + math.pi, off(lb * lw - (i + 0.5) * lw)))

if yellow:
    meshes["mark_yellow"] = flat_mesh(unary_union(yellow).intersection(all_roads), 0.12, hexrgb("#d6ad35"))
if white:
    meshes["mark_white"] = flat_mesh(unary_union(white).intersection(all_roads), 0.12, hexrgb("#eeeee9"))
if symbols:
    meshes["mark_symbols"] = flat_mesh(unary_union(symbols).intersection(all_roads), 0.121, hexrgb("#eeeee9"))

# ---- rail (DART) ----
rl = unary_union([LineString(pairs(r["p"])).buffer(2.2, resolution=2) for r in L["rail"] if len(r["p"]) >= 4])
m = flat_mesh(rl, 0.11, hexrgb("#6b6158"))
if m is not None:
    meshes["rail"] = m

# ---- buildings ----
# real-world material colours (OSM has no colour tags here): brick, stone, concrete, shingle
# Colours from research: UTD's 1970s core is beige precast concrete (Brutalist) with bronze glazing;
# newer buildings are limestone / clear glass / zinc / copper. Homes: Richardson brick + shingle roofs.
WALL = {"home": ["#8b5e4a", "#9a6a52", "#a77c62", "#b89b7c", "#7e5444", "#c2ab8e"],
        "apartment": ["#a07258", "#b5946f", "#c4ad90", "#d3c5ad"],
        "campus": ["#cbbfa6", "#c3b69c", "#d2c7b1", "#bfb39a"],
        "other": ["#bdb8ae", "#aeaca6", "#c9c3b6"],
        "canopy": ["#8f9397"]}
ROOF = {"home": ["#4a4a4b", "#57524d", "#5e4f45", "#3f4042", "#6a625a"],
        "apartment": ["#4d4c4c", "#5a534d"],
        "campus": ["#b4b0a8", "#a7a39b"], "other": ["#9a9893"], "canopy": ["#7f8387"]}
# named modern buildings: (wall colour, roof colour)
ECS_STONE = {"Engineering and Computer Science South": ("#cdb68f", "#b9b3a8"),   # tan limestone block + blue ribbon glazing (photos)
             "Engineering and Computer Science North": ("#cbb58f", "#b9b3a8")}
MODERN = {"Engineering and Computer Science West": ("#d9d0be", "#b9b4aa"),   # limestone + clear glass
          "Sciences Building": ("#8e9295", "#a9a9a6"),                        # perforated zinc scrim
          "Edith O'Donnell Arts & Technology Building": ("#dcdad4", "#b8b6b0"),
          "Bioengineering Science Building": ("#d6d0c4", "#b5b1a9"),
          "Student Services Building": ("#d8d4cb", "#b3b0aa"),
          "Visitor Center and University Bookstore": ("#d8d4cb", "#b3b0aa"),
          "Davidson-Gundy Alumni Center": ("#d4ccbb", "#b0aca4")}
groups = {"buildings_home": [], "buildings_apt": [], "buildings_campus": [], "buildings_modern": [], "buildings_ecs": [], "buildings_other": [], "canopies": []}  # lists of (verts Nx3 per-face-vertex, colours)


def to_xyz(v):
    # (x, y_north, z_up) -> (x, z_up, -y_north)
    return np.column_stack([v[:, 0], v[:, 2], -v[:, 1]])


def push(group, tris, cols):
    groups[group].append((tris, cols))


def colour_faces(v, faces, wall, roof):
    fn = np.cross(v[faces[:, 1]] - v[faces[:, 0]], v[faces[:, 2]] - v[faces[:, 0]])
    fn /= np.linalg.norm(fn, axis=1, keepdims=True) + 1e-9
    cols = np.where((fn[:, 1] > 0.7)[:, None], roof, wall)
    return v[faces].reshape(-1, 3), np.repeat(cols, 3, axis=0)


def up_tri(a, b, c):
    n = np.cross(np.subtract(b, a), np.subtract(c, a))
    return [a, b, c] if n[1] >= 0 else [a, c, b]


def hip_roof(rect, eave, rise, overhang=0.45):
    """Hip roof over an oriented rectangle (4 corners, x/y_north). Returns triangles in x,y_up,z."""
    c = np.array(rect.exterior.coords)[:4]
    ctr = c.mean(axis=0)
    c = ctr + (c - ctr) * (1 + overhang / max(1.0, np.linalg.norm(c[0] - ctr)))
    e01, e12 = np.linalg.norm(c[1] - c[0]), np.linalg.norm(c[2] - c[1])
    if e01 < e12:  # make c0->c1 the long side
        c = np.roll(c, -1, axis=0)
        e01, e12 = e12, e01
    axis = (c[1] - c[0]) / e01
    half = max(0.0, e01 / 2 - e12 / 2)
    r0, r1 = ctr - axis * half, ctr + axis * half
    P = lambda xy, y: [xy[0], y, -xy[1]]
    A, B, C, D = (P(c[k], eave) for k in range(4))
    R0, R1 = P(r0, eave + rise), P(r1, eave + rise)
    tris = []
    tris += up_tri(A, B, R1) + up_tri(A, R1, R0)      # long side
    tris += up_tri(C, D, R0) + up_tri(C, R0, R1)      # other long side
    tris += up_tri(B, C, R1) + up_tri(D, A, R0)       # hip ends
    # soffit (underside) so roofs look solid from low angles
    tris += [A, C, B, A, D, C]
    return np.array(tris, dtype=float)


for bd in L["buildings"]:
    pts = pairs(bd["p"])
    try:
        poly = make_valid(Polygon(pts))
    except Exception:
        continue
    for p in polys(poly.intersection(CLIP)):
        if p.area < 4:
            continue
        p = p.simplify(0.15)
        h, base, k = bd["h"], bd["min"] or 0, bd["k"]
        wall = np.array(hexrgb(random.choice(WALL[k])))
        roof = np.array(hexrgb(random.choice(ROOF[k])))
        grp = {"home": "buildings_home", "apartment": "buildings_apt", "campus": "buildings_campus"}.get(k, "buildings_other")
        if bd["n"] in MODERN:
            wall, roof = (np.array(hexrgb(c)) for c in MODERN[bd["n"]]); grp = "buildings_modern"
        if bd["n"] in ECS_STONE:
            wall, roof = (np.array(hexrgb(c)) for c in ECS_STONE[bd["n"]]); grp = "buildings_ecs"
        if k == "canopy":
            m = trimesh.creation.extrude_polygon(p, 0.5, engine="earcut")
            v = m.vertices.copy(); v[:, 2] += 4.0
            push("canopies", *colour_faces(to_xyz(v), m.faces, wall, roof))
            continue
        pitched = False
        if k in ("home", "apartment"):
            rect = p.minimum_rotated_rectangle
            if rect.geom_type == "Polygon" and p.area / max(rect.area, 1) > 0.68:
                cs = np.array(rect.exterior.coords)[:4]
                short = min(np.linalg.norm(cs[1] - cs[0]), np.linalg.norm(cs[2] - cs[1]))
                if short < 30:
                    pitched = True
        if pitched:
            rise = min(short * 0.32, 4.5 if k == "home" else 5.5)
            eave = max(2.8, h - rise * 0.6)
            m = trimesh.creation.extrude_polygon(p, eave - base, engine="earcut")
            v = m.vertices.copy(); v[:, 2] += base
            tv, tc = colour_faces(to_xyz(v), m.faces, wall, wall)  # flat top hidden under roof
            rv = hip_roof(rect, eave, rise)
            rc = np.tile(roof, (len(rv), 1))
            push(grp, np.vstack([tv, rv]), np.vstack([tc, rc]))
        else:
            m = trimesh.creation.extrude_polygon(p, h - base, engine="earcut")
            v = m.vertices.copy(); v[:, 2] += base
            push(grp, *colour_faces(to_xyz(v), m.faces, wall, roof))

for name, items in groups.items():
    if not items:
        continue
    tv = np.vstack([t for t, _ in items]); tc = np.vstack([c for _, c in items])
    gm = trimesh.Trimesh(tv, np.arange(len(tv)).reshape(-1, 3), process=False)
    gm.visual.vertex_colors = np.column_stack([tc, np.full(len(tv), 255)]).astype(np.uint8)
    meshes[name] = gm


# ---------- ground detail ----------
from shapely import affinity
from shapely.geometry import box as sbox


def extrude_union(geom, h, y0, color):
    tris = []
    for p in polys(geom.intersection(CLIP)):
        if p.area < 0.05:
            continue
        try:
            m = trimesh.creation.extrude_polygon(p, h, engine="earcut")
        except Exception:
            continue
        v = m.vertices.copy(); v[:, 2] += y0
        tris.append(to_xyz(v)[m.faces].reshape(-1, 3))
    if not tris:
        return None
    tv = np.vstack(tris)
    gm = trimesh.Trimesh(tv, np.arange(len(tv)).reshape(-1, 3), process=False)
    gm.visual.vertex_colors = np.tile(np.array(hexrgb(color) + [255], dtype=np.uint8), (len(tv), 1))
    return gm


parking_u = unary_union([make_valid(Polygon(pairs(a["p"]))) for a in L["areas"] if a["k"] == "parking" and len(a["p"]) >= 8])
curbed = unary_union([road_poly(r) for r in L["roads"] if len(r["p"]) >= 4 and not (r["c"] == "service" and r["s"])])
curb = curbed.buffer(0.32, resolution=3).difference(all_roads).difference(parking_u.buffer(1.0))
meshes["curbs"] = extrude_union(curb.simplify(0.05), 0.16, 0.0, "#c9c5bc")

# crosswalks from OSM crossing nodes (zebra / ladder)
stripes = []
for x, y, ang, w, kind in L.get("crossings", []):
    w = max(w, 6.0)
    parts = []
    k = -w / 2 + 0.7
    while k < w / 2 - 0.4:
        parts.append(sbox(-1.5, k - 0.3, 1.5, k + 0.3))   # bars parallel to traffic
        k += 1.25
    if kind == "ladder":
        parts += [sbox(-1.7, -w / 2, -1.45, w / 2), sbox(1.45, -w / 2, 1.7, w / 2)]
    for b in parts:
        stripes.append(affinity.translate(affinity.rotate(b, ang, origin=(0, 0), use_radians=True), x, y))
if stripes:
    meshes["crosswalks"] = flat_mesh(unary_union(stripes).intersection(all_roads), 0.125, hexrgb("#ebeae5"))

# parking stall lines along parking aisles
stalls = []
for r in L["roads"]:
    if r["s"] != "parking_aisle" or len(r["p"]) < 4:
        continue
    ln = LineString(pairs(r["p"]))
    d = 1.5
    while d < ln.length - 1.5:
        p0, p1 = ln.interpolate(d), ln.interpolate(min(d + 0.5, ln.length))
        tx, ty = p1.x - p0.x, p1.y - p0.y
        nrm = (tx * tx + ty * ty) ** 0.5 or 1
        nx, ny = -ty / nrm, tx / nrm
        for sd in (1, -1):
            a = (p0.x + nx * sd * 1.8, p0.y + ny * sd * 1.8)
            b = (p0.x + nx * sd * 7.0, p0.y + ny * sd * 7.0)
            stalls.append(LineString([a, b]).buffer(0.07, cap_style=2))
        d += 2.75
if stalls:
    meshes["parking_lines"] = flat_mesh(unary_union(stalls).intersection(parking_u), 0.115, hexrgb("#e3e2dc"))

# soft contact shadow (ambient occlusion) skirt around every building, alpha fades outward
av, af, ac = [], [], []
for bd in L["buildings"]:
    if bd["k"] == "canopy":
        continue
    try:
        fp = make_valid(Polygon(pairs(bd["p"])))
    except Exception:
        continue
    for p in polys(fp.intersection(CLIP)):
        if p.area < 4:
            continue
        p = p.simplify(0.2)
        ring = p.buffer(2.4, join_style=2).difference(p)
        for rp in polys(ring):
            try:
                v2, f = trimesh.creation.triangulate_polygon(rp, engine="earcut")
            except Exception:
                continue
            base = len(av)
            bnd = p.exterior
            for x, z in v2:
                av.append([x, 0.14, -z])
                dist = bnd.distance(Point(x, z))
                ac.append([0, 0, 0, int(115 * max(0.0, 1 - dist / 2.4))])
            vv = np.array(av[base:])
            nyv = np.cross(vv[f[:, 1]] - vv[f[:, 0]], vv[f[:, 2]] - vv[f[:, 0]])[:, 1]
            f = np.where((nyv < 0)[:, None], f[:, [0, 2, 1]], f)
            af += (f + base).tolist()
if av:
    sk = trimesh.Trimesh(np.array(av), np.array(af), process=False)
    sk.visual.vertex_colors = np.array(ac, dtype=np.uint8)
    meshes["ao_skirt"] = sk

scene = trimesh.Scene()
for name, m in meshes.items():
    if m is not None:
        scene.add_geometry(m, node_name=name, geom_name=name)
scene.export(out)
for n, m in meshes.items():
    if m is not None:
        print(f"{n:14s} verts {len(m.vertices):7d} faces {len(m.faces):7d}")
