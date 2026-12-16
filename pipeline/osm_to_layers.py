"""Convert an OpenStreetMap .osm export into clean layers for the UTD digital twin.

Outputs (in out_dir):
  layers.json  - buildings, roads, footways, areas, rail, trees, lamps (local meters)
  graph.json   - directed road graph for the traffic simulation
Coordinates: local meters, x = east, y = north, origin at the bbox center.
"""
import json, math, re, sys, xml.etree.ElementTree as ET
from collections import defaultdict
import networkx as nx

src, out_dir = sys.argv[1], sys.argv[2]
root = ET.parse(src).getroot()
b = root.find("bounds")
minlat, minlon = float(b.get("minlat")), float(b.get("minlon"))
maxlat, maxlon = float(b.get("maxlat")), float(b.get("maxlon"))
LAT0, LON0 = (minlat + maxlat) / 2, (minlon + maxlon) / 2
KX = 111320 * math.cos(math.radians(LAT0))
KY = 110574


def proj(lat, lon):
    return (round((lon - LON0) * KX, 2), round((lat - LAT0) * KY, 2))


nodes, ntags, ways, rels = {}, {}, {}, []
for el in root:
    if el.tag == "node":
        nid = int(el.get("id"))
        nodes[nid] = proj(float(el.get("lat")), float(el.get("lon")))
        t = {c.get("k"): c.get("v") for c in el if c.tag == "tag"}
        if t:
            ntags[nid] = t
    elif el.tag == "way":
        ways[int(el.get("id"))] = (
            [int(n.get("ref")) for n in el if n.tag == "nd"],
            {c.get("k"): c.get("v") for c in el if c.tag == "tag"},
        )
    elif el.tag == "relation":
        rels.append((
            [(m.get("type"), int(m.get("ref")), m.get("role")) for m in el if m.tag == "member"],
            {c.get("k"): c.get("v") for c in el if c.tag == "tag"},
        ))

HALF_W = (maxlon - minlon) / 2 * KX
HALF_H = (maxlat - minlat) / 2 * KY


def coords(nds):
    return [nodes[n] for n in nds if n in nodes]


def num(v):
    if not v:
        return None
    m = re.match(r"\s*([\d.]+)", v)
    return float(m.group(1)) if m else None


def building_height(t):
    h = num(t.get("height"))
    if h:
        return h
    lv = num(t.get("building:levels"))
    if lv:
        return lv * 3.3 + 1.0
    return {
        "house": 6.5, "detached": 6.5, "terrace": 8, "semidetached_house": 7,
        "apartments": 11, "dormitory": 13, "residential": 8,
        "university": 14, "college": 14, "school": 9,
        "commercial": 8, "retail": 6, "office": 12, "church": 10,
        "garage": 3, "garages": 3, "shed": 2.5, "carport": 3, "roof": 4.5,
        "parking": 10, "hospital": 14, "industrial": 9,
    }.get(t.get("building"), 7)


def kind_of(t):
    v = t.get("building")
    if v in ("house", "detached", "terrace", "semidetached_house", "residential", "garage", "shed", "garages"):
        return "home"
    if v in ("apartments", "dormitory"):
        return "apartment"
    if v in ("university", "college", "school"):
        return "campus"
    if v == "roof":
        return "canopy"
    return "other"


# ---------- buildings ----------
buildings = []


def add_building(rings_outer, t):
    for ring in rings_outer:
        if len(ring) < 4:
            continue
        buildings.append({
            "k": kind_of(t), "h": round(building_height(t), 1),
            "min": num(t.get("min_height")) or 0,
            "n": t.get("name"), "p": [c for xy in ring for c in xy],
        })


for wid, (nds, t) in ways.items():
    if "building" in t and len(nds) > 3 and nds[0] == nds[-1]:
        add_building([coords(nds)], t)


def assemble_rings(member_ways):
    """Stitch way segments into closed rings."""
    segs = [list(ways[w][0]) for w in member_ways if w in ways]
    rings = []
    while segs:
        ring = segs.pop(0)
        changed = True
        while ring[0] != ring[-1] and changed:
            changed = False
            for i, s in enumerate(segs):
                if s[0] == ring[-1]:
                    ring += s[1:]
                elif s[-1] == ring[-1]:
                    ring += s[::-1][1:]
                elif s[-1] == ring[0]:
                    ring = s[:-1] + ring
                elif s[0] == ring[0]:
                    ring = s[::-1][:-1] + ring
                else:
                    continue
                segs.pop(i)
                changed = True
                break
        if ring[0] == ring[-1]:
            rings.append(coords(ring))
    return rings


AREA_RULES = [
    ("water", lambda t: t.get("natural") == "water" or t.get("leisure") == "swimming_pool" or t.get("water")),
    ("pitch", lambda t: t.get("leisure") in ("pitch", "track", "sports_centre")),
    ("park", lambda t: t.get("leisure") in ("park", "garden", "dog_park", "playground", "golf_course", "recreation_ground")
        or t.get("landuse") in ("grass", "meadow", "recreation_ground", "village_green", "cemetery")
        or t.get("natural") in ("grassland", "scrub", "shrubbery", "wood", "heath")),
    ("parking", lambda t: t.get("amenity") == "parking" and t.get("parking") not in ("underground", "multi-storey")),
    ("sand", lambda t: t.get("natural") == "sand" or t.get("landuse") == "construction"),
    ("plaza", lambda t: t.get("highway") == "pedestrian" and t.get("area") == "yes" or t.get("place") == "square"),
]


def area_kind(t):
    for k, f in AREA_RULES:
        if f(t):
            return k
    return None


areas = []
for members, t in rels:
    if t.get("type") != "multipolygon":
        continue
    outer = [r for (ty, r, role) in members if ty == "way" and role in ("outer", "")]
    rings = assemble_rings(outer)
    if "building" in t:
        add_building(rings, t)
    else:
        k = area_kind(t)
        if k:
            for r in rings:
                areas.append({"k": k, "p": [c for xy in r for c in xy]})

for wid, (nds, t) in ways.items():
    if "building" in t or len(nds) < 4 or nds[0] != nds[-1]:
        continue
    k = area_kind(t)
    if k:
        areas.append({"k": k, "p": [c for xy in coords(nds) for c in xy]})

# ---------- roads ----------
DRIVE = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential",
         "living_street", "motorway_link", "trunk_link", "primary_link", "secondary_link",
         "tertiary_link", "service"}
FOOT = {"footway", "path", "cycleway", "pedestrian", "steps", "track", "bridleway"}
DEF_SPEED_MPH = {"motorway": 65, "trunk": 55, "primary": 45, "secondary": 40, "tertiary": 35,
                 "unclassified": 30, "residential": 30, "living_street": 15, "service": 15}
DEF_LANES = {"motorway": 3, "trunk": 2, "primary": 2, "secondary": 2, "tertiary": 1}
LANE_W = 3.4

signals_all = {n for n, t in ntags.items() if t.get("highway") == "traffic_signals"}
roads, footways, rail = [], [], []
for wid, (nds, t) in ways.items():
    hw = t.get("highway")
    pts = coords(nds)
    if len(pts) < 2:
        continue
    if t.get("area") == "yes":
        continue
    if hw in DRIVE:
        cls = hw.replace("_link", "")
        oneway = t.get("oneway") in ("yes", "true", "1", "-1") or t.get("junction") == "roundabout" or hw == "motorway"
        lanes = num(t.get("lanes"))
        if lanes:
            lanes = int(lanes)
        elif oneway:
            lanes = DEF_LANES.get(cls, 1)
        else:
            lanes = 2 * DEF_LANES.get(cls, 1)
        svc = t.get("service")
        if cls == "service" and not lanes:
            lanes = 2
        w = lanes * LANE_W if cls != "service" else (3.2 if svc in ("driveway", "parking_aisle") else 5.5)
        if cls == "service" and lanes and svc not in ("driveway", "parking_aisle"):
            w = max(w, lanes * 3.0)
        # ---- lane-level detail from OSM lane tags ----
        rev = t.get("oneway") == "-1"
        lc = int(num(t.get("lanes:both_ways")) or 0)
        if oneway:
            lf, lb = lanes, 0
        else:
            lf = int(num(t.get("lanes:forward")) or 0); lb = int(num(t.get("lanes:backward")) or 0)
            if not (lf and lb):
                rest = max(2, lanes - lc); lb = rest // 2; lf = rest - lb
        lw = 3.0 if cls in ("residential", "living_street", "service") else 3.4
        n = lf + lb + lc
        # placement (OSM: where the way's line sits across a one-way carriageway); default = middle
        c_r = 0.0
        pl = t.get("placement:forward") or t.get("placement")
        if oneway and pl:
            kind, _, k = pl.partition(":")
            k = int(num(k) or 1)
            pos = {"left_of": (k - 1) * lw, "middle_of": (k - 0.5) * lw, "right_of": k * lw}.get(kind)
            if pos is not None:
                c_r = n * lw / 2 - pos
        split = lambda v: [x.split(";") for x in v.split("|")] if v else None
        tf = split(t.get("turn:lanes") if oneway else t.get("turn:lanes:forward"))
        tb = None if oneway else split(t.get("turn:lanes:backward"))
        if rev:
            nds, pts = nds[::-1], pts[::-1]
        if cls != "service":
            w = n * lw
        roads.append({"c": cls, "s": svc, "w": round(w, 1), "l": lanes, "o": oneway,
                      "lf": lf, "lb": lb, "lc": lc, "lw": lw, "cr": round(c_r, 2), "tf": tf, "tb": tb,
                      "mk": t.get("lane_markings") != "no", "sig0": nds[0] in signals_all, "sig1": nds[-1] in signals_all,
                      "n": t.get("name"), "p": [c for xy in pts for c in xy], "id": wid,
                      "br": t.get("bridge") == "yes"})
    elif hw in FOOT:
        footways.append({"c": hw, "w": 2.6 if hw in ("cycleway", "pedestrian") else 1.8,
                         "p": [c for xy in pts for c in xy]})
    elif t.get("railway") in ("rail", "light_rail"):
        rail.append({"p": [c for xy in pts for c in xy]})

# marked crosswalks: direction + width taken from the road way that passes through the node
node_road = {}
for r in roads:
    nds = ways[r["id"]][0]
    for i, n in enumerate(nds):
        if n in nodes and (n not in node_road or r["w"] > node_road[n][1]["w"]):
            node_road[n] = (i, r)
crossings = []
for n, t in ntags.items():
    if t.get("highway") != "crossing" or n not in node_road:
        continue
    mk, cr = t.get("crossing:markings"), t.get("crossing")
    if mk == "no" or cr == "unmarked" or (mk is None and cr in (None, "uncontrolled", "informal")):
        continue
    i, r = node_road[n]
    nds = [m for m in ways[r["id"]][0] if m in nodes]
    k = nds.index(n)
    a, b = nodes[nds[max(0, k - 1)]], nodes[nds[min(len(nds) - 1, k + 1)]]
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    crossings.append([nodes[n][0], nodes[n][1], round(ang, 3), r["w"], "ladder" if (mk or "").startswith("ladder") else "zebra"])
trees = [nodes[n] for n, t in ntags.items() if t.get("natural") == "tree"]
benches = [nodes[n] for n, t in ntags.items() if t.get("amenity") == "bench"]
bikes = [nodes[n] for n, t in ntags.items() if t.get("amenity") == "bicycle_parking"]
busstops = [{"x": nodes[n][0], "y": nodes[n][1], "shelter": t.get("shelter") == "yes", "bench": t.get("bench") == "yes",
             "name": t.get("name")} for n, t in ntags.items() if t.get("highway") == "bus_stop"]
shelters = [{"p": [c for xy in coords(nds) for c in xy]} for wid, (nds, t) in ways.items()
            if t.get("amenity") == "shelter" and len(nds) > 3 and nds[0] == nds[-1]]
lamps = [nodes[n] for n, t in ntags.items() if t.get("highway") == "street_lamp"]
signals_all = {n for n, t in ntags.items() if t.get("highway") == "traffic_signals"}
stops = {n for n, t in ntags.items() if t.get("highway") == "stop"}

# Named landmarks for labels (largest named campus/other buildings)
labels = []
for bd in buildings:
    if bd["n"]:
        xs, ys = bd["p"][0::2], bd["p"][1::2]
        area = 0.5 * abs(sum(xs[i] * ys[i + 1] - xs[i + 1] * ys[i] for i in range(len(xs) - 1)))
        labels.append({"n": bd["n"], "x": round(sum(xs) / len(xs), 1), "y": round(sum(ys) / len(ys), 1),
                       "h": bd["h"], "a": round(area)})
labels.sort(key=lambda l: -l["a"])

# ---------- traffic graph ----------
SIM_CLASSES = {"primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "service"}
sim_ways = []
for wid, (nds, t) in ways.items():
    hw = t.get("highway", "")
    cls = hw.replace("_link", "")
    if cls not in SIM_CLASSES or t.get("area") == "yes":
        continue
    if cls == "service" and t.get("service") in ("driveway", "parking_aisle", "drive-through", "emergency_access"):
        continue
    if t.get("access") in ("private", "no") and cls == "service":
        continue
    nds = [n for n in nds if n in nodes]
    if len(nds) < 2:
        continue
    sim_ways.append((wid, nds, t, cls))

use_count = defaultdict(int)
for _, nds, _, _ in sim_ways:
    for i, n in enumerate(nds):
        use_count[n] += 2 if i in (0, len(nds) - 1) else 1

G = nx.MultiDiGraph()
edge_list = []
for wid, nds, t, cls in sim_ways:
    ow = t.get("oneway")
    oneway = ow in ("yes", "true", "1") or t.get("junction") == "roundabout"
    reverse = ow == "-1"
    lanes = num(t.get("lanes"))
    if lanes:
        lanes = int(lanes)
        per_dir = lanes if (oneway or reverse) else max(1, lanes // 2)
    else:
        per_dir = DEF_LANES.get(cls, 1) if (oneway or reverse) else DEF_LANES.get(cls, 1)
    per_dir = max(1, min(per_dir, 4))
    sp = num(t.get("maxspeed")) or DEF_SPEED_MPH.get(cls, 30)
    sp_ms = round(sp * 0.44704, 2)
    # split into segments at graph nodes
    cut = [0] + [i for i in range(1, len(nds) - 1) if use_count[nds[i]] > 1 or nds[i] in signals_all or nds[i] in stops] + [len(nds) - 1]
    for a, bidx in zip(cut, cut[1:]):
        seg = nds[a:bidx + 1]
        dirs = []
        if reverse:
            dirs.append(seg[::-1])
        else:
            dirs.append(seg)
            if not oneway:
                dirs.append(seg[::-1])
        for d in dirs:
            pts = coords(d)
            L = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
            if L < 0.5:
                continue
            G.add_edge(d[0], d[-1], key=len(edge_list))
            edge_list.append({"u": d[0], "v": d[-1], "lanes": per_dir, "sp": sp_ms, "pts": pts,
                              "cls": cls, "two": not (oneway or reverse), "name": t.get("name")})

# keep the largest strongly connected component so cars never get stuck
scc = max(nx.strongly_connected_components(G), key=len)
keep_nodes = sorted(scc)
idx = {n: i for i, n in enumerate(keep_nodes)}
g_nodes, g_edges = [], []
for n in keep_nodes:
    x, y = nodes[n]
    flag = 1 if n in signals_all else (2 if n in stops else 0)
    g_nodes.append([x, y, flag])
for e in edge_list:
    if e["u"] in idx and e["v"] in idx:
        g_edges.append([idx[e["u"]], idx[e["v"]], e["lanes"], e["sp"], 1 if e["two"] else 0,
                        ["primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "service"].index(e["cls"]),
                        [round(c, 1) for xy in e["pts"] for c in xy]])

layers = {
    "meta": {"lat0": LAT0, "lon0": LON0, "halfW": round(HALF_W, 1), "halfH": round(HALF_H, 1),
             "bounds": [minlat, minlon, maxlat, maxlon],
             "source": "OpenStreetMap contributors (ODbL)"},
    "buildings": buildings, "roads": roads, "footways": footways, "areas": areas, "rail": rail,
    "trees": trees, "lamps": lamps, "crossings": crossings, "benches": benches, "bikes": bikes, "busstops": busstops, "shelters": shelters, "labels": labels,
}
json.dump(layers, open(f"{out_dir}/layers.json", "w"), separators=(",", ":"))
json.dump({"nodes": g_nodes, "edges": g_edges}, open(f"{out_dir}/graph.json", "w"), separators=(",", ":"))

print(f"buildings {len(buildings)}  roads {len(roads)}  footways {len(footways)}  areas {len(areas)}  rail {len(rail)}")
print(f"crossings {len(crossings)}  trees {len(trees)}  lamps {len(lamps)}  signals {len(signals_all)}  stops {len(stops)}")
print(f"graph: all nodes {G.number_of_nodes()} edges {len(edge_list)} | kept SCC nodes {len(g_nodes)} edges {len(g_edges)}")
print(f"signal nodes in graph {sum(1 for n in g_nodes if n[2]==1)}  stop nodes {sum(1 for n in g_nodes if n[2]==2)}")
print("area kinds", {k: sum(1 for a in areas if a['k'] == k) for k in set(a['k'] for a in areas)})
print("half extents", HALF_W, HALF_H)
print("top labels", [l["n"] for l in labels[:15]])
