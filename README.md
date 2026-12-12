# UCLA Campus Navigator

Shortest walking routes between UCLA buildings, with a stair-free accessibility mode.

**Status:** Phase 1 in progress (routing engine + CLI).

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

## Usage (planned)

```bash
python route.py "Royce Hall" "Boelter Hall" --accessible
```

## Project layout

```
campus_nav/   # library code (graph loading, buildings, A* search)
tests/        # pytest suite
data/         # cached OpenStreetMap graph + building list
route.py      # command-line entry point
```

## Roadmap

1. Routing engine: OSM walking graph, custom A*, accessibility mode, CLI
2. Schedule-aware: flag tight transitions between classes
3. React + Leaflet map UI
4. Docker + GitHub Actions CI
