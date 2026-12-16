"""Put each traffic signal at the intersection it controls.

OpenStreetMap maps an American signalised intersection by hanging a
`highway=traffic_signals` node on every approach arm, at the stop line, rather
than on the node where the streets actually cross.  That is correct mapping --
the signal head really is back at the stop line -- but the simulation keys a
signal cycle off the node, so it ends up running a light in the middle of a
block while the intersection itself is left uncontrolled, giving way.

This moves the flag from the stop-line node to the junction it belongs to.
Nothing is invented: the signals are the ones OSM already records, and a signal
with no junction near it (a mid-block pedestrian crossing) is left where it is.

  python3 signalise.py graph.json [graph.json]

Safe to run twice; the second run reports no change.
"""
import heapq
import json
import math
import sys
from collections import defaultdict

REACH = 80.0          # metres along the road from a stop line to its junction
ARMS = 3              # a junction is a node where at least this many ways meet


def main(src, dst):
    g = json.load(open(src))
    nodes, edges = g["nodes"], g["edges"]

    neighbours = defaultdict(set)
    adj = defaultdict(list)
    for e in edges:
        u, v, pts = e[0], e[1], e[6]
        length = sum(math.dist(pts[i:i + 2], pts[i + 2:i + 4])
                     for i in range(0, len(pts) - 2, 2))
        neighbours[u].add(v)
        neighbours[v].add(u)
        adj[u].append((v, length))
        adj[v].append((u, length))
    junctions = {n for n in range(len(nodes)) if len(neighbours[n]) >= ARMS}

    def nearest_junction(start):
        """The closest junction by distance along the road, or None."""
        best, seen, queue = (None, 0.0), {}, [(0.0, start)]
        while queue:
            d, n = heapq.heappop(queue)
            if seen.get(n, math.inf) <= d:
                continue
            seen[n] = d
            if n in junctions:
                return n, d
            if d > REACH:
                continue
            for m, w in adj[n]:
                if d + w < seen.get(m, math.inf):
                    heapq.heappush(queue, (d + w, m))
        return best

    moved, kept, already = 0, 0, 0
    promote = set()
    demote = set()
    for n, node in enumerate(nodes):
        if node[2] != 1:
            continue
        if n in junctions:
            already += 1
            continue
        target, _ = nearest_junction(n)
        if target is None:
            kept += 1                     # mid-block crossing: it controls itself
            continue
        promote.add(target)
        demote.add(n)
        moved += 1

    for n in demote:
        nodes[n][2] = 0
    for n in promote:
        nodes[n][2] = 1

    signalised = sum(1 for node in nodes if node[2] == 1)
    print(f"junctions ({ARMS}+ arms)       {len(junctions)}")
    print(f"signals already on one      {already}")
    print(f"signals moved to one        {moved}")
    print(f"signals left mid-block      {kept}")
    print(f"intersections now signalled {len(promote | {n for n in junctions if nodes[n][2] == 1})}")
    print(f"signal nodes in graph       {signalised}")

    json.dump(g, open(dst, "w"), separators=(",", ":"))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else sys.argv[1])
