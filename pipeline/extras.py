"""Small extras for the viewer: trees (OSM + scattered), lamps, labels, meta."""
import json, sys, random, math
from shapely.geometry import Polygon, LineString, Point, box
from shapely.ops import unary_union
from shapely.validation import make_valid
from shapely.prepared import prep

L = json.load(open(sys.argv[1]))
out = sys.argv[2]
random.seed(11)
hw, hh = L["meta"]["halfW"], L["meta"]["halfH"]
pairs = lambda p: list(zip(p[0::2], p[1::2]))

blocked = []
for r in L["roads"]:
    if len(r["p"]) >= 4:
        blocked.append(LineString(pairs(r["p"])).buffer(r["w"] / 2 + 2.5, resolution=2))
for f in L["footways"]:
    if len(f["p"]) >= 4:
        blocked.append(LineString(pairs(f["p"])).buffer(1.6, resolution=2))
for b in L["buildings"]:
    try:
        blocked.append(make_valid(Polygon(pairs(b["p"]))).buffer(2.0, resolution=2))
    except Exception:
        pass
for a in L["areas"]:
    if a["k"] in ("water", "pitch", "parking", "plaza", "sand") and len(a["p"]) >= 8:
        try:
            blocked.append(make_valid(Polygon(pairs(a["p"]))).buffer(1.0))
        except Exception:
            pass
for r in L["rail"]:
    if len(r["p"]) >= 4:
        blocked.append(LineString(pairs(r["p"])).buffer(6))
B = prep(unary_union(blocked))

parks = prep(unary_union([make_valid(Polygon(pairs(a["p"]))) for a in L["areas"] if a["k"] == "park" and len(a["p"]) >= 8]))

trees = [[round(x, 1), round(y, 1), 1] for x, y in L["trees"]]  # 1 = mapped tree
target, tries = 5200, 0
while len(trees) < target + len(L["trees"]) and tries < 120000:
    tries += 1
    x, y = random.uniform(-hw + 5, hw - 5), random.uniform(-hh + 5, hh - 5)
    p = Point(x, y)
    if B.contains(p):
        continue
    # keep open lawns more open, parks a bit denser
    if not parks.contains(p) and random.random() < 0.25:
        continue
    trees.append([round(x, 1), round(y, 1), 0])

lamps = [[round(x, 1), round(y, 1)] for x, y in L["lamps"]]
# street furniture, each turned to face the nearest drivable road
drive = [LineString(pairs(r["p"])) for r in L["roads"] if r["c"] != "service" and len(r["p"]) >= 4]
def facing(x, y):
    p = Point(x, y); best = min(drive, key=lambda l: l.distance(p))
    q = best.interpolate(best.project(p)); return round(math.atan2(q.y - y, q.x - x), 3), round(p.distance(best), 1)
busstops = []
for b in L["busstops"]:
    a, d = facing(b["x"], b["y"])
    busstops.append([round(b["x"], 1), round(b["y"], 1), a, 1 if b["shelter"] else 0, 1 if b["bench"] else 0])
benches = [[round(x, 1), round(y, 1), facing(x, y)[0]] for x, y in L["benches"]]
bikes = [[round(x, 1), round(y, 1), facing(x, y)[0]] for x, y in L["bikes"]]
shelters = [[round(v, 1) for v in s_["p"]] for s_ in L["shelters"]]
seen, labels = set(), []
for l in L["labels"]:
    if l["n"] in seen or l["n"].strip().isdigit():
        continue
    seen.add(l["n"])
    labels.append(l)
# Erik Jonsson School monument sign: on the lawn ~14 m out from ECS South's main entrance, parallel to the facade
ecss = next(b for b in L["buildings"] if b["n"] == "Engineering and Computer Science South")
ring = pairs(ecss["p"]); ent = (-21.7, 51.6)
cx = sum(p[0] for p in ring) / len(ring); cy = sum(p[1] for p in ring) / len(ring)
best = min(range(len(ring) - 1), key=lambda i: LineString([ring[i], ring[i + 1]]).distance(Point(ent)))
(ax, ay), (bx, by) = ring[best], ring[best + 1]
ang = math.atan2(by - ay, bx - ax)
nx, ny = -(by - ay), (bx - ax); nl = math.hypot(nx, ny); nx, ny = nx / nl, ny / nl
if (ent[0] + nx - cx) ** 2 + (ent[1] + ny - cy) ** 2 < (ent[0] - cx) ** 2 + (ent[1] - cy) ** 2:
    nx, ny = -nx, -ny
landmarks = [{"type": "jonsson_sign", "x": round(ent[0] + nx * 14, 2), "y": round(ent[1] + ny * 14, 2),
              "ang": round(math.atan2(ny, nx), 4)}]
print("sign", landmarks)
json.dump({"meta": L["meta"], "landmarks": landmarks, "busstops": busstops, "benches": benches, "bikes": bikes, "shelters": shelters, "trees": trees, "lamps": lamps, "labels": labels,
           "roadNames": sorted({r["n"] for r in L["roads"] if r["n"] and r["c"] in ("primary", "secondary", "tertiary")})},
          open(out, "w"), separators=(",", ":"))
print("trees", len(trees), "lamps", len(lamps), "labels", len(labels[:24]))
print([l["n"] for l in labels[:24]])
