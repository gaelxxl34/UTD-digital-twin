# UT Dallas Digital Twin

An interactive 3D model of the University of Texas at Dallas campus and the surrounding
Richardson neighbourhoods, built from OpenStreetMap data, running an agent-based traffic
simulation of up to 1,000 cars on the real road network.

**Live:** https://gaelxxl34.github.io/UTD-digital-twin/

Press play, then click any car to ride along and watch what that driver sees, where it is going
and how it decides. Cars follow speed limits, signals and stop signs, give way to each other at
junctions, change lanes, queue, and occasionally crash.

It is a single static web page. No server, no database, no build step, no account — a browser
downloads about 1.4 MB and runs everything locally.

---

## What you can do

| | |
|---|---|
| **Play / Pause** | also the spacebar; speeds of Slow, 1×, 3× and 8× |
| **Driver agents** | a slider from 0 to 1,000 cars |
| **Risk takers** | what share of drivers are distracted or reckless, and so how often there is a crash |
| **Click any car** | ride along with it — its speed, destination, current decision, and a radar of every vehicle it can see |
| **Find the blockage** | points at the car holding up the longest queue |
| **Clear the jam** | removes every wreck and everyone who has not moved for longer than a signal cycle |

Nothing moves and no cars appear until Start is pressed.

## How the simulation works

Each car is an independent agent with its own personality — a desired speed relative to the
limit, a following distance, comfortable acceleration and braking, how much of the world it
actually takes in, its chance of running a light, and its chance per second of a moment of
inattention. That last one is where most rear-end collisions come from.

- **Following** uses the Intelligent Driver Model, so cars close gaps and brake smoothly rather
  than snapping between states.
- **Routing** is a table lookup: one reverse Dijkstra per destination gives, for every junction,
  the edge to take next. Agents weigh that time-to-goal against how full each road out of the
  junction currently is, with a little personal noise, so two drivers in the same place do not
  always agree. It spreads them, but only so far: at 1,000 agents the busiest 5% of the lane
  length still holds about half the cars.
- **Perception** is a forward cone, sorted into the car in its own path, a car crossing its path,
  and wreckage worth slowing down for. Neighbours come from a 30 m spatial hash.
- **Right of way** at unsignalised junctions is decided antisymmetrically, so two cars never both
  decide to yield (or both decide to go). Where OpenStreetMap records traffic signals, the
  junction runs a two-phase cycle instead.
- **Not entering a junction it cannot clear** is what keeps the network from locking up. A car
  waits on its own side unless the far side has room for the whole of it past the crossing. Switch
  that rule off and the map gridlocks within a couple of minutes.
- **Lanes** are placed from each road's measured kerb distance rather than its centreline, so a
  centre turn lane or an uneven forward/backward split puts cars between the painted lines
  instead of on them. Turns follow a fillet curve that leaves the old lane and enters the new one
  along their own directions.
- **Crashes** stop both cars where they hit, with hazard lights. Traffic queues behind them; after
  a few seconds the cars straighten up, limp to the shoulder and rejoin.

### How many agents the network can carry

Measured over 5-minute runs, average speed against the number of agents:

| agents | 50 | 100 | 200 | 300 | 400 | 600 | 800 | 1,200 |
|---|---|---|---|---|---|---|---|---|
| avg mph | 17.0 | 13.3 | 11.2 | 9.2 | 8.5 | 6.6 | 6.4 | 5.6 |

Trips completed peak around 300-400 agents and do not improve above that: past the knee the extra
cars queue rather than travel. The default of 250 sits just inside it. This is the network's own
shape, not a limit of the agent logic -- the map has a junction every 41 m on average and nearly a
quarter of its links are shorter than 15 m, so queues reach back from one junction into the last.
Turning the give-way and junction-box rules off makes it slower still, not faster.

With 1,000 agents the simulation step costs about 2 ms, so it holds 60 fps on an ordinary laptop
with room to spare for drawing. Cars near the camera use the full 1,120-triangle model; past
320 m they switch to a 24-triangle stand-in.

## What is in the model

Roughly 2.0 km × 2.4 km centred on 32.9855° N, 96.7505° W, taken from OpenStreetMap:

- **1,159 junctions** and **2,617 directed road segments**, with per-road lane counts, speed
  limits and measured kerb lines
- **10 signalised intersections** and 172 stop signs, placed where OpenStreetMap records them
- buildings with procedural windows drawn in the shader — no textures to download
- 5,444 trees, 560 street lights, 34 DART bus stops, benches, bike racks and shelters
- 123 place labels and named roads

Campus walkways and plazas that OpenStreetMap carries as service roads are drawn but excluded
from the drivable network, so cars stay off the mall.

## Repository layout

```
site/            the published site — this folder is what GitHub Pages serves
  index.html       the whole viewer and simulation
  world.glb        buildings, roads, footways, water
  graph.json       the road network the cars drive on
  extras.json      trees, lamps, bus stops, labels
  car.glb          the car model every agent is drawn with
pipeline/        how site/ was generated from an OpenStreetMap export
EMBED.md         how to embed the simulation in another site
CHANGES.md       what changed, and why, over each pass of development
```

## Running it locally

Any static file server will do — the page only needs the five files in `site/` to sit together.

```sh
cd site
python3 -m http.server 8765
```

Then open http://127.0.0.1:8765/. Opening `index.html` straight from the filesystem will not
work, because browsers block `fetch` on `file://` URLs.

The page needs an internet connection for the three.js library, which loads from a CDN, and for
its two web fonts, which are cosmetic.

### URL options

Useful when embedding:

```
https://gaelxxl34.github.io/UTD-digital-twin/?cars=300&autoplay=1&panel=0
```

| Option | Does what | Default |
|---|---|---|
| `cars=N` | how many agents to start with, 0–1000 | 250 |
| `risk=N` | percentage of risk-taking drivers, 0–25 | 5 |
| `autoplay=1` | skip the start screen and run straight away | off |
| `panel=0` | hide the control panel, leaving just the city | shown |

See [EMBED.md](EMBED.md) for the full embedding guide.

## Rebuilding from OpenStreetMap

To retarget the twin at a different area, export a `.osm` file for the bounding box you want and
run the pipeline. It needs Python 3 with `trimesh`, `shapely`, `mapbox_earcut`, `networkx` and
`numpy`, plus Node for the glTF compression step.

```sh
cd pipeline
sh rebuild.sh path/to/map.osm
```

That writes a new `world.glb`, `graph.json` and `extras.json` into `site/`. The car model is
built separately from `build_car.py`, which is a Blender script.

## Deployment

Pushing to `main` republishes the site automatically — see
[.github/workflows/pages.yml](.github/workflows/pages.yml). Only the `site/` folder is published;
nothing is compiled or bundled.

## Attribution and licence

Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, available under
the [Open Database License](https://opendatacommons.org/licenses/odbl/). The geometry in
`world.glb`, `graph.json` and `extras.json` is derived from that data and carries the same terms.

The viewer and simulation code is under the [MIT licence](LICENSE) — reuse it, change it, build
on it; just keep the copyright notice. The map data keeps its own ODbL terms above, which the MIT
licence does not override.

Built with [three.js](https://threejs.org/).
