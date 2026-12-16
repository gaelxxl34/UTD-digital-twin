# The lights, and why the traffic is slow — 2026-12-16 (fifth pass)

Two things here: traffic signals now sit at the junctions they control, and the congestion
question is settled. The second is mostly a record of things that did not work, which is the
useful part.

## Signals were controlling a point fifteen metres before the junction

OpenStreetMap maps an American signalised intersection by hanging a `highway=traffic_signals`
node on each approach arm, at the stop line, not on the node where the streets cross. That is
correct mapping — the signal head really is back at the stop line. But the simulation keys a
signal cycle off the node, so it was running a cycle on a point mid-block and leaving the
intersection itself to the give-way rules. Of the 38 signal nodes in the graph, 30 sat 10 to 20 m
short of a junction and only 8 were on one.

`pipeline/signalise.py` walks each signal along the road to the junction it belongs to, up to
80 m, and moves the flag there. Nothing is invented: the signals are the ones the map already
records, and the two that have no junction near them — mid-block pedestrian crossings — stay
where they are. It is idempotent, and `pipeline/rebuild.sh` now runs it.

The visible result at a crossing like Campbell is six signal heads standing at the four stop
lines instead of two set back from the junction. `site/graph.json` changes by 45 node flags and
nothing else: every edge, every coordinate is byte-identical.

It makes no measurable difference to the traffic (six paired 1,000-agent runs: 5.8 mph vs 5.7,
60.5 arrivals vs 59.3 — inside the run-to-run spread either way). It is in because it is right,
not because it is faster.

## The congestion is the network, and here is the proof

Measured over 5-minute runs:

| agents | 50 | 100 | 200 | 300 | 400 | 600 | 800 | 1,200 |
|---|---|---|---|---|---|---|---|---|
| avg mph | 17.0 | 13.3 | 11.2 | 9.2 | 8.5 | 6.6 | 6.4 | 5.6 |

A single agent on an empty map does 27.7 mph, so the car model is not the limit. Trips completed
peak around 300-400 and flatten; past that the extra agents queue rather than travel.

The decisive test was to take the junction rules away and see what the ceiling becomes:

| | avg mph | arrivals | crashes |
|---|---|---|---|
| as shipped | 5.1 | 58 | 34 |
| nobody gives way | 4.3 | 41 | 56 |
| no junction-box rule | 5.1 | 49 | 27 |
| neither | 4.6 | 40 | 39 |

Removing the constraint makes it **worse**. Whatever is holding the network back, it is not the
give-way logic — you cannot go faster by deleting it.

What it is instead: 73 per cent of stopped cars are held out of a junction because the far side
has no room for them. Tracing the worst queues, the head of each one is 3 to 9 m from a junction
with a stopped car 11 to 18 m ahead, on a next link 10 to 30 m long. That is spillback. The map
has a junction every 41 m on average and 23 per cent of its links are shorter than 15 m, while a
car plus clearance needs about 15 m — so on a short link the condition is close to unsatisfiable
and queues reach back from one junction into the one before it. Take the rule away and the cars
park across the junctions instead, which is the table above.

My earlier note that this was "3 per cent of jam density, the roads are nearly empty" was true on
average and misleading. The cars are not spread out: the busiest 5 per cent of the lane length
holds about half of them, and half the cars sit on links at a quarter of jam density or worse.

## Tried in this pass, measured, discarded

- **Signals at the junctions**, as above: neutral. Kept anyway, for fidelity.
- **Not demoting a car that is stopped only because it is giving way.** The rule that says a car
  which has not moved for two seconds has given up its turn was also catching cars that were
  standing still *because of that very rule* — a quarter of all give-ways, by instrumented count,
  with a mean accumulated wait of 10.9 s. The circularity is real; fixing it changed nothing
  (arrivals 57.7 vs 60.0 over 5 runs). The cars simply yield for the next reason down the list.
- **Four times as many destinations** (11x15 neighbourhood grid, not 5x7): arrivals 56.2 vs 60.0.
  No.
- **Route variety** — three and five route tables per destination, each pricing the links
  differently, each driver keeping one for the trip. On 5 runs this looked like +7.4 arrivals with
  the variance collapsing from 12.5 to 1.7. On 10 runs it was +2.6, t = 0.67. Noise. The second
  time this session that a 5-run result has evaporated at 10; 5 runs is not enough to see anything
  on this map. It also had no mechanism to offer: traffic was no less concentrated with it than
  without. In hindsight that is expected — `routeNext` already prices each road out of a junction
  by how full it is and adds per-driver noise, which is strictly more adaptive than a fixed table.

With the six from the previous pass — junction ranking, junction-box relaxation, gap acceptance,
jerk limiting at two rates, continuous gap-seeking — that is eleven attempts to make the agent
logic carry more traffic, none of which did. The number to change is the agent count, not the
rules.

## Also

- The code is under the MIT licence; `README.md` said none was attached.
- `pipeline/rebuild.sh` now carries a warning that it overwrites the kerb half-widths that were
  measured off the built geometry and baked into `site/graph.json` by hand. That bake is not in
  the repository, so a rebuild silently loses it and the page falls back to estimating the kerb.
  Worth fixing before anyone rebuilds.
- `README.md`'s claim that the routing noise "stops a thousand agents from all piling onto the
  same four arterials" was too strong for what it does; it now says how far it actually spreads
  them, and carries the agent-count table.

## Verified (fifth pass)

- In Chrome, the shipped files: loads clean, no failing requests, 60 fps, 350 agents at 19 mph,
  signal heads in the right places at three different intersections.
- `site/graph.json`: every edge and every node coordinate byte-identical to the previous version;
  45 node flags changed, nothing else. `signalise.py` run twice gives a byte-identical file.
- No signalised intersection has a phase that serves no approach.
- Eleven variants A/B-tested against a paired baseline, 5 to 10 runs each at 1,000 agents.

# Lane changes, and what the congestion actually is — 2026-12-16 (fourth pass)

Driven in a real browser this time, not only through the headless harness: Chrome, measuring the
cars themselves rather than guessing from the code.

## A lane change looked like a swerve, because it was one

`changeLane` moved the car's lane *number* the instant the move began, then let the sideways
offset decay exponentially. Exponential decay is at its fastest the moment it starts, so the
sideways speed was 4.6 m/s on the first frame, which drove the nose straight onto its +/-19 deg
steering clamp and held it there. Measured over ~10,000 samples in the browser, a car changing
lane pointed a median 9.8 deg off its own lane with a 95th percentile of 18.7 and a maximum of
18.8 — pinned against the limiter, which was doing the steering.

Flipping the lane number at the *start* was also wrong on its own terms: for the whole crossing
the car was queued in a lane it had not reached, and invisible to the cars behind it in the lane
it was still physically in. Lengthening the move to make it look better made that blind window
longer and put crashes up by half.

Now the crossing is an eased S whose length is matched to speed, the lane number flips at the
half-way line so a car is always queued in the lane its body is mostly in, and the gap test looks
ahead over the whole crossing instead of taking a snapshot — a faster car drawing alongside half
way through was what put cars inside each other. The clamp is a backstop again rather than the
thing steering.

| | median | 95th | max |
|---|---|---|---|
| before | 9.8 deg | 18.7 deg | 18.8 deg |
| after | 4.8 deg | 5.5 deg | 5.5 deg |

Cars not changing lane were already straight, and still are: median 0 deg, 95th percentile 2 deg.

Eight paired runs of 1,000 agents for five minutes, against the build it replaces:

| | speed | arrivals | crashes |
|---|---|---|---|
| before | 5.7 +- 0.2 mph | 121 +- 7 | 66.2 +- 11.6 |
| after | 5.5 +- 0.2 mph | 120 +- 12 | 54.5 +- 10.2 |

About 18 per cent fewer crashes, the same throughput, and about 0.2 mph slower — consistently, in
seven of the eight runs, because a car part way through a crossing cannot start another one.

## The congestion is the road graph, not the drivers

Worth writing down, because six separate attempts to fix it in the agent code all failed and the
failures are the evidence.

At 1,000 agents the average speed falls from 15 mph to about 6, with roughly 500 cars stopped. It
looks like gridlock. It is not congestion: 215 lane-km of road carrying 1,000 cars is 4.7 cars per
lane-km, about **3 per cent of jam density**. The roads are nearly empty.

What the measurements say:

- **Crashes are irrelevant.** At 0 per cent risk takers there were 3 crashes in six minutes and
  still 512 cars stopped at 5 mph; at 15 per cent there were 118 crashes and 509 stopped at 6 mph.
- **Of 517 stopped cars**: 247 queued behind something, 134 held out of a junction box, 114
  giving way, 13 at a red light.
- **8 of this map's 618 junctions are signalised**, and 1 has a stop sign. The OSM extract carries
  38 signal nodes and 172 stop nodes, but almost all sit on mid-block nodes rather than at the
  intersections, so they control nothing.
- The median link is 41 m. A car meets a junction every few seconds, stops at a good share of
  them, and waits about 10-20 s. 41 m per 16 s is 5.7 mph — which is where every variant landed.

Tried and discarded, each measured against a paired baseline: giving a car that has reached the
line priority over one still approaching (the ranking really is wrong — a stopped car scored 8.3
against 2.7 for a car 40 m away — but fixing it changed nothing and pushed the worst wait from 80 s
to 379 s); capping the junction-box clearance by what a short link can physically provide;
gap acceptance, so two cars that want the junction at different times do not treat each other as a
conflict; limiting how fast acceleration may change, at two different rates; and letting a car held
up look for a gap alongside every tick instead of every few seconds.

Gap acceptance looked like 16 per cent fewer crashes and 6 per cent more arrivals over three runs.
It did not replicate over six. Baseline alone ranges from 5.33 to 6.10 mph and 56 to 70 crashes
between identical runs, so three runs can show almost anything.

The change that should work is giving the model the traffic lights the real city has, at
Campbell, Coit, Floyd and Renner. That belongs in `pipeline/osm_to_layers.py`, and it changes what
the model claims about Richardson, so it is not made here.

## Also

- The mobile cutback added in the previous pass triggered on any screen whose smaller side was
  820 px or less, which includes an ordinary 1366x768 laptop. Lowered to 700; phones are 430-480
  px wide and still trigger.
- An inline SVG icon, so the page no longer leaves a 404 for `favicon.ico` in the console.

## Verified (fourth pass)

- In Chrome: loads clean, **no failing requests at all**, 60 fps, the start overlay and the
  simulation work, the world renders correctly.
- Lane-change and cruising angles as in the table above, ~10,000 samples per build.
- Eight paired 1,000-agent runs: 0 NaN states, 0 cars outside the model, 0 cars below their own
  curve.
- `removal.js`: 200 one-by-one removals, `clearJam` towing 109, a refill to 300 recovering to
  14.7 mph, 119 follow-preservation trials, towing the followed car from front, middle and end —
  all invariants held.
- `jamtest.js`: top 12 flagged blockages were 12 genuine queue heads, 0 mid-queue, 0 merely
  waiting at a light.

## Still not verified

- Nothing on a real phone or tablet. The browser here is desktop Chrome with software rendering.

# Intersections you can turn through — 2026-12-15 (third pass)

Everything below still stands. This pass is about the shape of the junctions themselves, in
`site/index.html`, plus a ten-edge correction to the baked kerb lines in `site/graph.json`.

## The junctions were the width of the roads and no more

An intersection in `world.glb` is not drawn as an intersection. It is just the place where two
thickened OSM ways happen to overlap, so it comes out exactly as wide as the roads that make it:
the corners meet at a sharp point, the mouth of each approach is the same width it is mid-block,
and a car turning out of one road into another has to swing through a corner with no room in it.
The previous pass papered over the worst of that with discs — a round patch of tarmac up to 10.5 m
across dropped on each junction node — which filled the medians but left the corners sharp and put
visible grey blobs on the road, because a disc is not the shape of a junction.

The junction is now built from its own geometry instead:

- **Every approach is paved out past the crossing road.** Each arm leaving the junction gets a
  strip the full width of its two kerbs, running from the node out far enough to clear both of its
  corners — so the mouth is open, not pinched.
- **Every corner gets a curb return.** Where one arm's kerb line meets the next one's, the page
  solves for the corner, then lays a fillet tangent to both kerbs. The radius grows with the road
  being left: **5 m at the tightest, 11 m on an arterial** (`W × 0.75 + 2.8`), against the 4.5–7.5 m
  a real local street gets and the 9–15 m a real arterial gets. A tight angle gets a tighter radius,
  so a sharp fork does not open into a plaza.
- **The kerb follows the return round.** 254 of those corners get a new kerb band, the same 0.32 m
  wide and 0.16 m high the rest of the world is drawn with, so the corner is not tarmac running
  into grass. The other corners are driveways and parking aisles, which have no kerb in the world
  either, and so get none here.
- **The middle is still paved across**, medians and all, by the node's own kerb points, a band
  along each link between the carriageways of one divided crossing, and the area a cluster of
  junction nodes encloses — but only when that cluster is junction-sized. A long chain of them is
  no longer convex-hulled into one block: that bug paved an 11,093 m² slab, 340 m² of it over a
  building.
- **The paving is drawn in the colour of the road it belongs to** — `#47494c` for a main road,
  `#55575a` for a minor one, taken straight out of `pipeline/layers_to_glb.py` and put through the
  same sRGB→linear conversion the rest of the world gets. The blobs were visible because they were
  one flat grey over both.

Measured, against the road surface decoded out of `world.glb`:

- **2,879 m² of lawn was stranded between the carriageways of 29 divided crossings. 2 m² is left.**
- **Every turn path, checked**: for all 4,871 turns a car can make — every pair of connected edges,
  every lane, 11 points along the fillet, the car's full 1.9 m width — **7 leave the tarmac**, and
  five of those by one to three samples out of 33, which is an outside wheel brushing the kerb.
  Three of the seven are pre-existing and were there before this pass.
- The new paving is **12,213 m², 0.25 % of the map** — less than the discs laid (14,607 m²) while
  covering the corners they missed. **225 m²** of it sits more than 6 m from existing tarmac
  (was 585 m²) and **24 m²** touches a building footprint (was 348 m² before the cluster fix, 20 m²
  before this pass).
- The kerb that would have poked up through the new tarmac is removed: **6.7 % of the world's kerb
  triangles**, against 4.0 % before, all of it inside a junction.

## A wreck limping to the shoulder drove through the car in front

The long runs were showing cars buried up to 1.3 m inside each other, and every worst pair involved
a crashed car. Two things were wrong, both in the crash aftermath added last pass:

- A wreck that has finished sitting still and is **limping over to the shoulder** moved by adding
  `v × dt` to its position with nothing read first. It did not look at what was in front of it, so
  it drove straight into, and through, whatever was queued ahead. It now stops short of its leader,
  the same way every other car does.
- In the contact pass a crashed car counted as **dead weight at a quarter of normal mass**, so the
  car it was pressing against absorbed the whole separation. That is right for a wreck sitting where
  it stopped and wrong for one under its own power: the limping one now has normal mass, can be
  backed out of a wedge, and is the one chosen to give way.

## Ten roads whose lanes were off the tarmac

The turn check turned up three lanes whose centre was off the drawn road **mid-block**, not just in
the turn: a 4-lane one-way whose carriageway is drawn 3.4 m to one side of the OSM way it came from.
The kerb bake had measured it correctly — 3.4 m one side, 10.2 m the other — and then thrown the
measurement away, because it treats a left/right difference of more than 6 m as a sign that a car
park or slip road has merged into the road polygon.

It now keeps an asymmetric measurement as long as the narrow side still holds a lane, and falls back
to the old symmetric guess only when it does not. **Ten edges moved; nothing else did.** Of 2,853
lanes across 2,364 edges, **none now has its centre off the drawn road** — three did.

## Verified (third pass)

Run headlessly against the real `graph.json`, `extras.json` and the geometry decoded out of
`world.glb`. The page itself has still never been opened in a browser here — see *Still not
verified* below, which applies to this pass too.

- **30 minutes, 1,000 agents**: 2.11 ms/step, 5.5 mph steady, 720 arrivals, 262 crashes, 499 crash
  recoveries, **0 NaN, 0 cars outside the model, 0 cars on the campus mall**, 298 still moving above
  7 mph at the end.
- **Cars are solid**: deepest real-body overlap **0.700 m** over those 30 minutes, and only **39 of
  360 sampled ticks** had any overlap over 2 cm. Before the wreck fix the same run gave 1.311 m and
  218 of 360. Three 10-minute runs before and after: 1.617 / 0.266 / 0.756 m → **0.345 / 0.411 /
  0.471 m**. At 300 agents, 0.000 m.
- **Junction paving**: 2,879 m² of lawn stranded between the carriageways of 29 divided crossings →
  **2 m²**. 12,213 m² laid, 0.25 % of the map, of which 225 m² is more than 6 m from existing tarmac
  and 24 m² touches a building footprint. 6.7 % of the world's kerb triangles removed, all inside a
  junction, and 254 curb returns given a kerb of their own.
- **Every turn path**: 4,871 turns — every pair of connected edges, every lane, 11 points along the
  fillet, the car's full 1.9 m width — **7 leave the tarmac**, five by one to three samples of 33.
  Three of the seven were there before this pass.
- **Every lane, mid-block**: 2,853 lanes across 2,364 edges, **none with its centre off the drawn
  road**. Three had before.
- **Removal and clearing**: 200 one-by-one removals, `clearJam` on a 1,000-agent jam (towed 156,
  5.2 → 6.0 mph), a double clear, a clear on an empty map, a refill from empty, 120 follow-preservation
  trials and forced towing of the followed car from the front, middle and end — all invariants held.
- **Blockage ranking**: of the 12 cars flagged, **12 were genuine heads of a queue**, none mid-queue
  and none merely waiting at a light.

# Lanes, turns and bodies — 2026-12-14 (second pass)

Everything below this section still stands; this is what changed after watching it run. All of it
is in `site/index.html` except one new piece of baked data in `site/graph.json`.

## Cars drive where the paint is

The simulation placed every lane at `(lane + 0.5) × 3.4 m` out from the road's centreline. The
world is not drawn that way. `pipeline/layers_to_glb.py` uses **3.0 m lanes on residential,
living-street and service roads** and 3.4 m elsewhere, and it lays the carriageway out from the
OSM lane tags — so a centre turn lane (`lanes:both_ways`) or an uneven forward/backward split
pushes the travel lanes outward. On the roads that have one, every car was half a lane too far
left, driving along the centre line instead of beside it.

The OSM export those tags came from is not in the repo, so the lane layout was recovered by
**measuring the road surface in `world.glb`**: for each of the 2,617 edges, nine cross-sections
are cast out to both kerbs, and the honest half-width is baked into `graph.json` as two extra
numbers per edge (`e[7]`, `e[8]`). The page now packs the travel lanes in from the measured kerb
(`laneOff()`), with the lane width taken from the road class.

Measured against the painted centre lines in `world.glb`, over 690 cross-sections of two-way
roads that have one: **96 of them put the inside lane centre exactly on the yellow paint before,
and none do now** — the closest is 1.5 m off it, which is where a lane centre belongs.

The lane **counts** were audited the same way, by asking how many lanes the measured tarmac can
hold against how many the graph uses: **2,496 of the 2,617 edges agree exactly.** Of the rest, 41
are one-way carriageways where the measured width includes a shoulder or a turn pocket (those lanes
are centred in the corridor, so the cars still sit right), 68 are out by one, and 12 use one lane
more than the tarmac has.

If you still have the original `.osm` export, dropping it back in and re-running
`pipeline/rebuild.sh` would let the lane counts come straight from the source instead of being
inferred from the drawn roads.

## Turns are a curve

A car used to travel to the end of its lane and then appear at the start of the next one — the
two are metres apart at a junction, so it jumped the gap, which is why the turns looked like the
cars blinked out. Crossing a junction now follows a fillet that leaves the old lane and enters
the new one along their own directions, taken at a speed a corner actually allows. Agents spend
about 5 % of their time on one, and the longest is about 9 m.

## Lane changes are a drift

There was no lane changing at all; what looked like one was a car snapping sideways when the road
it joined had fewer lanes. Now a driver held up behind something slow — or behind a wreck — looks
for a gap alongside and moves over. The lane number changes at once and the same distance is
added to the car's sideways offset, so it does not jump; that offset then eases away over about
two seconds and the nose leans only as far as the sideways motion warrants. It also helps the
traffic: 5.3 → 5.7 mph at 1,000 agents, and more completed trips.

## Cars are solid

The old collision test asked for two car **centres** to be within 2.4 m. For a 4.5 m car that is
already two metres of one inside the other, so cars slid most of the way through each other
before anything registered — which is exactly what it looked like. Contact is now tested on the
real body (two circles down its length) in a single pass that also decides what the contact is:

- closing fast with somebody at fault → a crash,
- closing fast with nobody at fault → a near miss, both drivers stand on the brakes,
- otherwise → they are pushed apart, and no car ends a tick inside another one.

Pushing apart uses whatever the car has: easing back along its own lane, edging sideways, and —
for a pair that has wedged nose to nose coming out of a junction, where neither is pointing at the
other — making one of them reverse out of it.

Two holes closed on the way: a car stopped in the middle of a junction was invisible to everyone
else, because the crossing-traffic check ignored anything moving slower than 1.2 m/s, so the next
car drove straight into it; and separation only compared cars inside a single 30 m hash cell, so
any pair straddling a cell line was never checked at all.

## A crash has an aftermath

It used to be: stop for 20–30 seconds, vanish, reappear somewhere else. Now the two cars stop
where they hit with their hazard lights going and block the lane; traffic stacks up behind them
and other drivers pull out around them; then, on different timers, each one straightens up, limps
over to the shoulder and rejoins the traffic. Nobody teleports.

## Traffic lights are off the road

Signal poles were being placed 1.5 m from the junction centre — that is inside the crossing, which
is why they were standing in the middle of the road. They now stand on the kerb, back at the stop
line.

## The intersections are paved

Superseded by **Intersections you can turn through** at the top of this file, which replaced the
discs described here with the junction's own geometry. What this pass established still holds: the
roads are drawn by thickening each OSM way, so the inside of an intersection is only covered where
those ways happen to overlap, the grass median ran straight through every divided crossing, and the
page has to lay the junction itself and delete the kerb that used to run across it.

## Roads cars are not allowed on

The campus walkway between **Engineering & Computer Science South** and the **Student Services
Building** is a service road in OpenStreetMap, so it arrived in the graph looking drivable. It is
now excluded: the road still draws, but no agent uses it. Verified — no edges in it and no car on
it over 30 simulated minutes. The exclusions live in a `NO_CARS` table near the top of
`startSim()`, as rectangles in model metres, so more can be added.

## Nothing happens until Start

The start screen lets the city show through behind it, and 250 cars sitting on the roads read as a
simulation that had already begun. There are now no cars on the map at all until Start is pressed,
and the water holds still too — so what you see behind the start screen is a still city.

## The agent card folds away

Following a car filled most of a phone screen. The card now has the same fold button the main
panel has, and folded it becomes a 58 px round tap target that still marks the car being followed;
tapping it brings the details back. The choice sticks when you pick the next car.

## Finding and clearing a blockage

A jam has a head: one car at the front of a chain of stopped cars, waiting on nothing that another
driver can fix. Every stopped car is walked up its chain of *who am I waiting for* — the car in
front, or the car it is giving way to — and the number that end up behind each one is counted.
Rings of cars all waiting on each other are counted once and stop there, which is what a deadlock
actually looks like.

A car queuing at a red light is not a blockage, so chains that end at a signal or a stop sign have
no culprit and are never flagged. Nor is a car in the middle of a queue: the inspector tells it how
many are behind it, truthfully, but only the head of a chain is offered as something to remove.
Measured on a ten-minute jam at 1,000 agents: of the twelve cars flagged, twelve were genuine heads
of a queue, none were mid-queue, and none were merely waiting at a light.

- **Find the blockage** follows the worst one; the button itself shows the size of the queue.
- An amber marker floats over the worst dozen, so they can be spotted from across the map.
- **Tow it away** in the agent card removes the car you are following.
- **Clear the jam** removes every wreck and everyone who has not moved for longer than a signal
  cycle, and reports how many went.

Removing a car is the awkward one: every index cached from the previous tick — who each driver was
following, who it was giving way to, the lane queues, the spatial hash — is an index into the same
array, so all of it is dropped rather than left pointing one car along. Checked over 200 removals
at random positions with the simulation running in between, plus removing the followed car from the
front, middle and end of the list: no stale references, no NaN states, and the car being followed
stays the same car unless it is the one towed.

## Verified (second pass)

The simulation half of the page runs headlessly in Node against the real `graph.json` and
`extras.json` with three.js stubbed out. 54,000 steps — 30 simulated minutes — at 1,000 agents:

| | |
|---|---|
| steady speed | 5.3–5.7 mph, no decay over the half hour (296 cars moving above 7 mph at the end) |
| completed trips | 394 |
| crashes | 173, of which **304 cars pulled over and rejoined** — the aftermath runs to completion |
| deepest overlap between two cars | **0.40 m** measuring real 1.9 m bodies, down from a full 1.9 m (one car entirely inside another) before this pass; the worst case left is two cars squeezing past each other in opposing lanes on a narrow street |
| cost | 2.8 ms a step |
| agents outside the model, NaN states, cars on the campus mall | 0, 0, 0 |

At 300 agents it settles at 9.8 mph. The intersection paving and the lane geometry were checked
separately against the geometry in `world.glb`, as described above.

## Still not verified

Nothing here has been seen rendered. There was no browser available in this session, so the
paving, the removed kerbs, the signal pole positions, and the way the turns and lane changes
actually look are all reviewed and measured but never drawn. They are the first things to check.

---

# Traffic agents — 2026-12-14

The cars are now the point of the thing. Each one is an independent agent with somewhere to be,
a view of the road, and the ability to get it wrong. All changes are in `site/index.html`; the
pipeline and the data files are untouched, so `pipeline/rebuild.sh` still regenerates
`world.glb` / `graph.json` / `extras.json` from a fresh OSM export.

See `EMBED.md` for putting this on the WordPress site.

## The car model

- The agents are drawn with `car.glb` (built by `pipeline/build_car.py`), not the old box car.
- The model is split by material into three instanced meshes sharing one transform buffer:
  **paint** is left white so each agent's own colour shows through, **glass / lamps / chrome**
  keeps its own colours with the headlights and tail lights pushed past 1.0 so they read as
  lights, and **tyres and trim** stay matte. The previous code merged every material into one
  mesh, which baked the colours in and made all 250 cars identical.
- Material names are matched loosely (`paint`, `body`, `glass`, `light`, `metal`, `rim`, …), the
  model is rescaled to 4.5 m and stood on the road, and a model built nose-on-Z is turned to lie
  along X. Dropping in a different `car.glb` should just work; if none loads at all, a box car
  stands in.
- Past 320 m a car is drawn as a 24-triangle stand-in instead of the full 1,120, which is what
  makes a thousand of them affordable.

## The simulation has a start button

It no longer runs the moment the page opens. Loading now ends on a start screen; **Play /
Pause** sits at the top of the panel and the spacebar toggles it. The city is there to look at
and orbit before you start. `?autoplay=1` restores the old behaviour for embeds that want it.

## Up to 1,000 agents

The slider runs 0–1,000 (was 0–900, defaulting to a motionless 0). The simulation step costs
about 2.5 ms at 1,000 agents.

## Every car is an agent

- **Goals.** 78 destinations — every large named building, plus a grid of ordinary street
  corners so the neighbourhoods pull traffic too. On arrival a driver picks somewhere new.
- **Routes.** One reverse Dijkstra per destination at startup gives, for every junction, the
  road to take next. Routing is then a table lookup, so a thousand agents cost nothing to steer.
- **Route choice.** At each junction an agent weighs the time left to its goal against how full
  each road out looks, with a little personal noise. Without this the whole fleet funnels onto
  four arterials and the network seizes.
- **Drivers.** Cautious, steady, hurried, distracted or reckless — different desired speeds,
  headways, braking, attentiveness and willingness to run a light. The **Risk takers** slider
  sets what share are the last two.
- **Perception.** A 110° cone out to 38 m, over a spatial hash. Each agent sorts what it finds
  into the car in its path, a car crossing its path, and wreckage.
- **Reflection.** Every few seconds a driver re-reads its situation: stuck in a jam it looks for
  another route, and after a minute of going nowhere it gives up on the trip and heads home.

## Junctions

Most nodes in the OSM data have no signal and no stop sign, so the agents have to sort it out
between themselves. Cars approaching a junction rank themselves by how soon they will arrive;
a side street gives way to the through road and does not earn priority by waiting; a left turn
gives way to oncoming traffic; whoever is already in the junction is deferred to; and past the
point where it could stop, a car is going through whatever the ranking says. Every rule is
antisymmetric, so no two cars can ever sit waiting for each other. Nobody enters a junction
without room to clear it on the far side.

## Collisions

Crashes are possible, and they are caused by driver error rather than by the model losing
track. A collision only becomes a wreck if somebody was at fault — a lapse of attention, a light
run, or a driver who takes chances. Otherwise it reads as a near miss and both cars stand on the
brakes. That is what gives the **Risk takers** slider its teeth: with 1,000 agents it runs from
about 15 crashes per 10 minutes at 0 % — it never reaches zero, because ordinary drivers still
slip — to 74 at the default 5 %, 122 at 15 % and 297 at 25 %. (These figures are higher than they
were before the second pass only because contact is now detected when the cars actually touch;
see above.) A wreck blocks its lane while the drivers sit there, then they pull over and rejoin.

## Riding along

Click any car. The camera sits above and behind its roof and follows; drag to orbit it instead;
Escape or "Stop following" lets go. A panel shows that driver's type, speed against the limit,
what they are doing right now, where they are going and how far off it is, what they can see,
the gap to the car ahead, the next signal — and its last thought. A radar draws its field of
view with every vehicle inside it, and the same cone and sight lines are drawn on the road.

## The agents stay inside the model

The road graph reaches well past the modelled rectangle, so cars used to drive off into bare
ground. The graph is now clipped to the rectangle, and any road left as a dead end by the
clipping is dropped, so an agent can never arrive somewhere with no way out. Verified over 30
simulated minutes at 1,000 agents: no agent ever left the model.

## Bugs found and fixed along the way

- **Routing never worked.** Dijkstra compared a float64 heap key against a float32 stored cost;
  rounding made every pop look stale, so the search stopped after two or three nodes and every
  car was really wandering at random. Costs are float64 now.
- **Oncoming traffic was read as the car in front.** Where a road bends, the oncoming lane swings
  into the perception cone. Both sides braked to a stop, and the jam spread across every curve on
  the map. A car to follow now has to be going roughly the same way; a wreck is an obstacle
  whichever way it ended up pointing.
- **Every junction released one car at a time.** Cars queued nose to tail in the same lane were
  being treated as a merge conflict with each other, which throttled the whole network.
- **Priority flipped at the last moment**, handing a driver 5 m from the line a yield it had no
  way of obeying. Nearly every collision came from this.
- **The stop line was 2.5 m from the node**, which is still inside the area crossing traffic
  sweeps through, so cars were being hit while correctly waiting their turn. It is 6.5 m now.
- **The give-up escape was dead code** — rerouting zeroed the same counter the give-up was gated
  on, so a deadlocked ring sat there for the rest of the run.
- **Cars could be born on top of each other.** Spawning now checks the ground geometrically
  rather than only against the same lane.

## Verified

- The simulation half of the page was run headlessly in Node against the real `graph.json` and
  `extras.json`, with three.js stubbed out: 54,000 steps (30 simulated minutes) at 1,000 agents.
  It settles at a steady 5.3–5.6 mph with ~300 cars moving freely, 613 completed trips, two
  wrecks standing at any moment, and no agent outside the model or in a NaN state. At 300 agents
  it settles at 11.4 mph.
- `car.glb` was parsed directly to confirm the material split: 216 triangles take each agent's
  paint colour, 620 are glass/lamps/chrome, 284 are tyres and trim.

## Not verified

The page has not been opened in a browser from here — no headless browser was available in this
session — so the rendering, the click-to-follow raycast and the panel layout are reviewed but
untested. Worth a look on a phone as well as a desktop.
