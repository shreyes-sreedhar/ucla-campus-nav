"""HTTP API for the map UI (FastAPI).

    uvicorn campus_nav.api:app --reload        # dev server on :8000

Endpoints
    GET  /api/buildings                         list of {name, lat, lon}
    GET  /api/route?origin=&destination=&accessible=&units=
    POST /api/schedule                          {csv, accessible, speed_mph, buffer, units}
    GET  /api/health

This layer only translates HTTP <-> the campus_nav library; no routing logic
lives here. If web/dist exists (production build of the React app), it's
served at / so one process serves both UI and API (used by Docker).
"""

import csv
import io
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from campus_nav.astar import WALKING_SPEED_MPS, NoRouteError
from campus_nav.buildings import BuildingNotFound, load_buildings
from campus_nav.geo import haversine_m
from campus_nav.graph import load_graph
from campus_nav.router import RouteResult, describe_path, edge_used, is_steps, plan_route
from campus_nav.schedule import DAY_NAMES, ScheduleError, analyze, format_time, parse_schedule_rows
from campus_nav.units import UNITS, format_distance, format_minutes

MPH_TO_MPS = 1609.344 / 3600
WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"

app = FastAPI(title="UCLA Campus Navigator", version="1.0")


@lru_cache(maxsize=1)
def data():
    """Load graph + buildings once per process (about 0.6 s), then reuse."""
    return load_graph(), load_buildings()


# --------------------------------------------------------------------------
# Route -> JSON
# --------------------------------------------------------------------------

def edge_coords(G, u, v, d) -> list[list[float]]:
    """[[lat, lon], ...] for one edge, following its curved shape if it has one."""
    if "geometry" in d:
        pts = [[y, x] for x, y in d["geometry"].coords]   # shapely is (x=lon, y=lat)
        # Defensive: make sure the shape runs u -> v (checked: all 3,448 do).
        if haversine_m(pts[0][0], pts[0][1], G.nodes[u]["y"], G.nodes[u]["x"]) > 1:
            pts.reverse()
        return pts
    return [[G.nodes[u]["y"], G.nodes[u]["x"]], [G.nodes[v]["y"], G.nodes[v]["x"]]]


def route_geometry(G, result: RouteResult) -> tuple[list, list]:
    """Full route line, plus a separate list of stair sections to highlight."""
    line, stairs = [], []
    path = result.route.path
    if len(path) == 1:
        n = G.nodes[path[0]]
        line = [[n["y"], n["x"]]]
    for u, v in zip(path, path[1:]):
        d = edge_used(G, u, v, result.accessible)
        pts = edge_coords(G, u, v, d)
        line.extend(pts if not line else pts[1:])          # don't repeat shared node
        if is_steps(d):
            stairs.append(pts)
    return line, stairs


def building_json(b) -> dict:
    return {"name": b.name, "lat": b.lat, "lon": b.lon}


def route_json(G, result: RouteResult, units: str, compare: RouteResult | None) -> dict:
    line, stairs = route_geometry(G, result)
    names, staircases = describe_path(G, result)
    first, last = line[0], line[-1]
    out = {
        "origin": building_json(result.origin),
        "destination": building_json(result.destination),
        "accessible": result.accessible,
        "line": line,
        "stairs": stairs,
        # Straight connectors between each building point and the path.
        "connectors": [
            [[result.origin.lat, result.origin.lon], first],
            [last, [result.destination.lat, result.destination.lon]],
        ],
        "distance_m": result.total_m,
        "distance_text": format_distance(result.total_m, units),
        "time_min": result.time_min,
        "time_text": format_minutes(result.time_min),
        "staircases": staircases,
        "via": names[:5],
        "origin_limited": result.origin_limited,
        "destination_limited": result.destination_limited,
        "origin_gap_text": format_distance(result.origin_snap_m, units),
        "destination_gap_text": format_distance(result.destination_snap_m, units),
        "extra_text": None,
    }
    if compare is not None and not (result.origin_limited or result.destination_limited):
        extra = result.total_m - compare.total_m
        if extra > 1:
            out["extra_text"] = format_distance(extra, units)
    return out


def not_found(e: BuildingNotFound) -> HTTPException:
    # "query" tells the UI which input (origin or destination) to fix.
    return HTTPException(404, detail={"message": str(e), "suggestions": e.suggestions,
                                      "query": e.query})


# --------------------------------------------------------------------------
# Endpoints
# --------------------------------------------------------------------------

@app.get("/api/health")
def health():
    G, buildings = data()
    return {"status": "ok", "nodes": G.number_of_nodes(), "buildings": len(buildings)}


@app.get("/api/buildings")
def get_buildings():
    _, buildings = data()
    return [building_json(b) for b in buildings]


@app.get("/api/route")
def get_route(
    origin: str = Query(..., min_length=1),
    destination: str = Query(..., min_length=1),
    accessible: bool = False,
    units: str = Query("imperial", pattern="^(imperial|metric)$"),
):
    G, buildings = data()
    try:
        result = plan_route(G, buildings, origin, destination, accessible=accessible)
        compare = plan_route(G, buildings, origin, destination) if accessible else None
    except BuildingNotFound as e:
        raise not_found(e)
    except NoRouteError as e:
        raise HTTPException(404, detail={"message": str(e), "suggestions": []})
    return route_json(G, result, units, compare)


class ScheduleRequest(BaseModel):
    csv: str = Field(..., description="course,building,days,start,end rows with a header")
    accessible: bool = False
    speed_mph: float = Field(round(WALKING_SPEED_MPS / MPH_TO_MPS, 1), gt=0, le=20)
    buffer: float = Field(2.0, ge=0, le=60)
    units: str = Field("imperial", pattern="^(imperial|metric)$")


@app.post("/api/schedule")
def post_schedule(req: ScheduleRequest):
    G, buildings = data()
    rows = list(csv.DictReader(io.StringIO(req.csv.strip())))
    try:
        sessions = parse_schedule_rows(rows, buildings)
    except ScheduleError as e:
        raise HTTPException(400, detail={"message": str(e), "suggestions": []})
    analysis = analyze(G, buildings, sessions, accessible=req.accessible,
                       speed_mps=req.speed_mph * MPH_TO_MPS, buffer_min=req.buffer)

    def session_json(s):
        return {"course": s.course, "building": s.building.name,
                "start": format_time(s.start), "end": format_time(s.end)}

    days = []
    for day, transitions in analysis.items():
        days.append({"day": DAY_NAMES[day], "transitions": [{
            "before": session_json(t.before),
            "after": session_json(t.after),
            "status": t.status,
            "gap_min": t.gap_min,
            "walk_min": round(t.walk_min, 1),
            "spare_min": round(t.spare_min, 1),
            "distance_text": format_distance(t.route.door_to_door_m, req.units) if t.route else None,
            "limited": bool(t.route and (t.route.origin_limited or t.route.destination_limited)),
        } for t in transitions]})
    return {"days": days}


# --------------------------------------------------------------------------
# Production: serve the built React app
# --------------------------------------------------------------------------

if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        # Any non-API path returns index.html; React handles the page.
        return FileResponse(WEB_DIST / "index.html")
