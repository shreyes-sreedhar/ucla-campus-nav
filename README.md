# UCLA Campus Navigator

Shortest walking routes between UCLA buildings, with a stair-free accessibility mode.

**Status:** Phases 1–2 complete: routing engine, accessibility mode, CLI, schedule checker.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Data

The walking network comes from OpenStreetMap via OSMnx: the UCLA campus boundary
(OSM relation 7493269) buffered by 150 m. It is cached at `data/ucla_walk.graphml`.

```bash
python -m campus_nav.graph          # load cached graph (or download if missing) and print stats
python -m campus_nav.graph --force  # re-download from OpenStreetMap
```

| Metric | Value |
|---|---|
| Nodes (intersections / endpoints) | 2,857 |
| Walkable path segments | 3,604 |
| Total path length | 99.2 km |
| Directed `highway=steps` edges | 586 |

Buildings: 255 named OSM buildings (`building=*` with `name`), one point each,
cached at `data/ucla_buildings.csv`. Names are matched exactly, by word prefix
("boelter", "math sci"), or fuzzily for typos ("Boelterr Hal").

```bash
python -m campus_nav.buildings "boelter"   # resolve a name and snap it to the nearest path node
```

**Accessibility:** see [ACCESSIBILITY.md](ACCESSIBILITY.md) for measured gaps in
the map data (missing elevators, no slope data, curb cuts) and how they're handled.

## Routing

`campus_nav/astar.py` is a from-scratch A* search (binary heap, haversine
heuristic, lazy deletion). It returns the node path, walking distance in meters,
and time at 1.4 m/s. Checked against networkx's Dijkstra on 500 random pairs
(0 mismatches); expands **68% fewer nodes** than Dijkstra on average
(445 vs 1,397), ~1.2 ms per route.

## Accessibility mode

`accessible=True` **never uses stairs** (`highway=steps` edges are removed, not
penalized). If the path right next to a building needs stairs (29 of 255
buildings, e.g. Boelter Hall), the route goes to the **closest step-free point**
and says how far it ends from the building, instead of failing or using stairs.

Each building connects to the network through every step-free-network node
within 40 m of its nearest one; A* searches from all origin candidates to all
destination candidates at once (multi-source / multi-target via a virtual sink).
Both modes share these endpoints, so accessible routes are never "shorter" than
normal ones. On 1,000 random building pairs: 498 normal routes use stairs; their
step-free alternatives are a median 90 m longer; 0 accessible routes contain stairs.

Distances display in **feet / yards / miles** by default (metric optional);
all internal math is in meters.

## Tests

```bash
python -m pytest -q        # 82 tests, ~5 s, offline (uses committed data/)
```

Covers: the 5-node whiteboard trace (exact path and nodes expanded), A* vs
networkx Dijkstra on 200 random pairs, heuristic admissibility on every edge,
building to itself, known nearby pairs, accessible routes containing zero stairs
and never beating normal routes, stairs-only destinations, disconnected graphs,
name matching, and unit conversion. Verified by mutation: allowing stairs in
accessible mode fails 3 tests; an overestimating heuristic fails 6.

## Usage

```bash
python route.py "Royce Hall" "Boelter Hall"               # regular route
python route.py "Royce Hall" "Boelter Hall" --accessible  # never uses stairs
python route.py pauley kerckhoff --metric                 # partial names, meters
python route.py --stats                                   # graph + building counts
```

```
$ python route.py "Pauley" "Kerckhoff Hall" --accessible
Edwin W. Pauley Pavilion -> Kerckhoff Hall  (step-free route)

  Distance:   0.23 mi (1,219 ft)
  Walk time:  about 4 min
  Via:        Bruin Walk
  Stairs:     none (step-free)
              64 ft (21 yd) longer than the route with stairs
```

### Schedule checker (Phase 2)

Flags back-to-back classes you can't comfortably walk between.

```bash
python schedule.py examples/schedule.csv
python schedule.py examples/schedule.csv --accessible --speed-mph 2.5 --buffer 3
```

CSV columns: `course,building,days,start,end` (days `MWF` / `TR` / `TTh`;
times `13:50` or `1:50pm`). Each transition is **ok**, **TIGHT** (walk fits
with less than `--buffer` minutes to spare), **LATE** (walk is longer than the
gap) or **CONFLICT** (classes overlap). Timing counts the full door-to-door
distance, including any gap to the nearest step-free point.

```
Tuesday  (walking routes)
   9:30am-10:45am HIST 1A      Royce Hall
                   | 0.40 mi (2,104 ft), 8 min walk, 10 min gap  -> ok (2 min to spare)
  10:55am-12:15pm CHEM 14A     Young Hall
                   | 0.20 mi (1,034 ft), 4 min walk, 5 min gap  -> TIGHT (1 min to spare)
  12:20pm-1:35pm  LIFESCI 7A   Life Sciences Building
                   | 0.39 mi (2,040 ft), 7 min walk, 5 min gap  -> LATE by ~2 min
   1:40pm-2:55pm  WRITING 1    Kaplan Hall
```

Exit codes (route.py): `0` success, `1` unknown/ambiguous building, `2` bad arguments,
`3` no route.

## Project layout

```
campus_nav/   # library code (graph loading, buildings, A* search)
tests/        # pytest suite
data/         # cached OpenStreetMap graph + building list
route.py      # route CLI
schedule.py   # schedule checker CLI
examples/     # sample schedule
```

## Roadmap

1. Routing engine: OSM walking graph, custom A*, accessibility mode, CLI
2. Schedule-aware: flag tight transitions between classes
3. React + Leaflet map UI
4. Docker + GitHub Actions CI
