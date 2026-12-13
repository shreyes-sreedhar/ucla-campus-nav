# UCLA Campus Navigator

[![CI](https://github.com/shreyes-sreedhar/ucla-campus-nav/actions/workflows/ci.yml/badge.svg)](https://github.com/shreyes-sreedhar/ucla-campus-nav/actions/workflows/ci.yml)

Shortest walking routes between UCLA buildings, with a stair-free accessibility mode.

- **Custom A\* routing** over 2,857 OpenStreetMap path nodes, with a haversine heuristic
  (68% fewer nodes expanded than Dijkstra, verified against networkx on 500 random pairs)
- **Step-free mode** that never uses stairs; if a building is only reachable by stairs,
  it routes to the closest step-free point and says so
- **Schedule checker** that flags tight or impossible walks between back-to-back classes
- **Web map** (React + Leaflet + FastAPI) with shareable route links, plus a command-line tool
- Imperial and metric units, typo-tolerant building search, 91 tests, Docker image, CI

![Step-free route from Royce Hall to Boelter Hall](docs/screenshot-step-free.png)

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt     # runtime deps + pytest/httpx
```

## Web app

FastAPI backend (`campus_nav/api.py`) + React/TypeScript/Leaflet frontend (`web/`).

```bash
# terminal 1: API on :8000
uvicorn campus_nav.api:app --reload

# terminal 2: UI on :5173 (proxies /api to :8000)
cd web && npm install && npm run dev
```

Production: `cd web && npm run build`, then `uvicorn campus_nav.api:app` serves
both the API and the built UI on one port.

Map tiles come from OpenStreetMap's public tile server (free, no API key),
which is fine for development and demos but not for heavy traffic. Before a
public deployment, switch `BASEMAP` in `web/src/MapView.tsx` to a provider with
a free tier (e.g. MapTiler, Stadia Maps) or self-hosted Protomaps.

- Draws the route on muted OpenStreetMap tiles (CSS-filtered so the route stands out); staircases in red, dashed connectors to buildings
- Step-free toggle and ft/mi vs m/km toggle (re-route instantly)
- Building autocomplete; unknown names show clickable "Did you mean" suggestions
- Class schedule tab: paste a CSV, see ok / Tight / Late per transition, click one to map it
- Shareable URLs: `/?from=Royce+Hall&to=Boelter+Hall&step_free=1`

| Endpoint | Purpose |
|---|---|
| `GET /api/buildings` | building names + coordinates |
| `GET /api/route?origin=&destination=&accessible=&units=` | route line, stair sections, distance/time text, accessibility notes |
| `POST /api/schedule` | `{csv, accessible, speed_mph, buffer, units}` → transitions with status |
| `GET /api/health` | liveness + graph size |

![Schedule checker](docs/screenshot-schedule.png)

## Docker

```bash
docker build -t ucla-campus-nav .
docker run -p 8000:8000 ucla-campus-nav        # open http://localhost:8000
docker run --rm ucla-campus-nav python route.py "Royce Hall" "Boelter Hall" --accessible
```

Two-stage build: a Node stage builds the React app, then a slim Python image
runs FastAPI and serves both the API and the static UI. Runs as a non-root
user, with a health check on `/api/health`. Dependencies install from
`requirements.lock` (exact tested versions) for reproducible builds.

## CI

GitHub Actions (`.github/workflows/ci.yml`) on every push and pull request:

1. **Python tests:** the full pytest suite
2. **Web build:** `npm ci`, TypeScript type-check, Vite production build
3. **Docker:** builds the image (layer cache via GitHub Actions cache), starts
   it, and smoke-tests it: health check, a step-free route with zero stair
   sections, the UI at `/`, a 404 for unknown buildings, the CLI inside the
   container, and that it isn't running as root. Runs only if 1 and 2 pass.

## Data

The walking network comes from OpenStreetMap via OSMnx: the UCLA campus boundary
(OSM relation 7493269) buffered by 150 m. It is cached at `data/ucla_walk.graphml`.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/).
The files in `data/` are derived from it and are shared under the same license.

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
python -m pytest -q        # 91 tests, ~6 s, offline (uses committed data/)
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

### Schedule checker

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
campus_nav/   # library code (graph, buildings, A*, router, schedule, API)
web/          # React + TypeScript + Leaflet frontend
docs/         # screenshots
tests/        # pytest suite
data/         # cached OpenStreetMap graph + building list
route.py      # route CLI
Dockerfile    # two-stage image (Node build -> Python runtime)
.github/      # CI workflow
schedule.py   # schedule checker CLI
examples/     # sample schedule
```

## Future work

- Slope-aware step-free routing using USGS elevation data (ADA max ramp grade 8.33%)
- Avoiding raised curbs, and snapping to wheelchair-accessible entrances
  (see [ACCESSIBILITY.md](ACCESSIBILITY.md))

## License

Code: [MIT](LICENSE). Map data in `data/`: © OpenStreetMap contributors, ODbL
(see [Data](#data)).
