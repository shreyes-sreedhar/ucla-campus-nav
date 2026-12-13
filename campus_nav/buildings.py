"""UCLA building names + coordinates from OpenStreetMap, and name lookup.

Pipeline:
  1. Download every OSM feature tagged building=* with a name, inside the
     buffered campus polygon.
  2. Reduce each building footprint (polygon) to one point.
  3. Save to data/ucla_buildings.csv so lookups work offline.
  4. resolve() turns user text like "boelter" into a canonical Building.
"""

import csv
import difflib
import re
from dataclasses import dataclass
from pathlib import Path

import osmnx as ox

from campus_nav.graph import DATA_DIR, campus_polygon

BUILDINGS_PATH = DATA_DIR / "ucla_buildings.csv"


@dataclass(frozen=True)
class Building:
    name: str
    lat: float
    lon: float
    osm_id: str  # e.g. "way/37419580"


# --------------------------------------------------------------------------
# Download + cache
# --------------------------------------------------------------------------

def download_buildings() -> list[Building]:
    gdf = ox.features_from_polygon(campus_polygon(), {"building": True})
    gdf = gdf[gdf["name"].notna()]
    # Footprints only: drop any building mapped as a single point.
    gdf = gdf[gdf.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]

    # Project to meters so area and center points are computed on a flat
    # grid, not in degrees.
    proj = ox.projection.project_gdf(gdf)
    proj["area_m2"] = proj.area
    # representative_point() is guaranteed to lie *inside* the polygon,
    # unlike centroid, which can fall outside an L- or U-shaped building
    # (and then snap to a path in the courtyard or across the street).
    proj["geometry"] = proj.representative_point()
    pts = ox.projection.project_gdf(proj, to_latlong=True)

    # A name can appear on several features (a building split into parts,
    # or a building plus an annex). Keep the largest footprint per name.
    pts = pts.sort_values("area_m2", ascending=False)
    pts = pts[~pts["name"].str.strip().duplicated(keep="first")]

    buildings = []
    for (elem_type, osm_id), row in pts.iterrows():  # index = (element, id)
        buildings.append(Building(
            name=row["name"].strip(),
            lat=round(row.geometry.y, 7),
            lon=round(row.geometry.x, 7),
            osm_id=f"{elem_type}/{osm_id}",
        ))
    return sorted(buildings, key=lambda b: b.name)


def save_buildings(buildings: list[Building], path: Path = BUILDINGS_PATH) -> None:
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "lat", "lon", "osm_id"])
        for b in buildings:
            w.writerow([b.name, b.lat, b.lon, b.osm_id])


def load_buildings(path: Path = BUILDINGS_PATH, force_download: bool = False) -> list[Building]:
    if force_download or not path.exists():
        save_buildings(download_buildings(), path)
    with open(path, newline="") as f:
        return [Building(r["name"], float(r["lat"]), float(r["lon"]), r["osm_id"])
                for r in csv.DictReader(f)]


# --------------------------------------------------------------------------
# Name lookup
# --------------------------------------------------------------------------

class BuildingNotFound(LookupError):
    """No building, or several equally good ones, match the query."""

    def __init__(self, query: str, suggestions: list[str]):
        self.query, self.suggestions = query, suggestions
        msg = f"No unique building matches {query!r}."
        if suggestions:
            msg += " Did you mean: " + ", ".join(suggestions) + "?"
        super().__init__(msg)


def normalize(s: str) -> str:
    """'Boelter  Hall!' -> 'boelter hall'  (lowercase, punctuation -> space)."""
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def resolve(query: str, buildings: list[Building]) -> Building:
    """Match user text to one building, most strict rule first.

    1. exact match after normalizing        "royce hall"  -> Royce Hall
    2. every query word starts a name word  "boelter"     -> Boelter Hall
                                            "kerck"       -> Kerckhoff Hall
    3. fuzzy (typo) match via difflib       "boelterr hal" -> Boelter Hall
                                            "kerkhoff"     -> Kerckhoff Hall
    A rule that yields several candidates raises BuildingNotFound with them
    as suggestions, rather than guessing.
    """
    q = normalize(query)
    if not q:
        raise BuildingNotFound(query, [])
    by_norm = {normalize(b.name): b for b in buildings}

    # 1. Exact
    if q in by_norm:
        return by_norm[q]

    # 2. Word-prefix: each query word must be the start of some word in the name.
    q_words = q.split()
    hits = [b for n, b in by_norm.items()
            if all(any(w.startswith(qw) for w in n.split()) for qw in q_words)]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        raise BuildingNotFound(query, sorted(b.name for b in hits)[:8])

    # 3. Fuzzy (typos). Score against the full name AND the name without
    #    generic words, so "Kerkhoff" can match "Kerckhoff Hall" while a shared
    #    " hall" can't make "Nowhere Hall" look like "Hershey Hall".
    scored = sorted(((_similarity(q, n), n) for n in by_norm), reverse=True)
    best_score, best_name = scored[0]
    runner_up = scored[1][0] if len(scored) > 1 else 0.0
    # Auto-accept only a strong match that clearly beats the runner-up.
    # A wrong building is worse than asking.
    if best_score >= FUZZY_ACCEPT and best_score - runner_up >= FUZZY_MARGIN:
        return by_norm[best_name]
    suggestions = [by_norm[n].name for score, n in scored[:5] if score >= FUZZY_SUGGEST]
    raise BuildingNotFound(query, suggestions)


# difflib ratio thresholds (0..1): 2 * matching characters / total characters.
FUZZY_ACCEPT = 0.85
FUZZY_MARGIN = 0.05
FUZZY_SUGGEST = 0.6
GENERIC_WORDS = {"hall", "building", "library", "center", "centre", "pavilion", "the", "ucla"}


def _strip_generic(s: str) -> str:
    return " ".join(w for w in s.split() if w not in GENERIC_WORDS)


def _similarity(q: str, name: str) -> float:
    full = difflib.SequenceMatcher(None, q, name).ratio()
    q_core, n_core = _strip_generic(q), _strip_generic(name)
    core = difflib.SequenceMatcher(None, q_core, n_core).ratio() if q_core and n_core else 0.0
    return max(full, core)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Download/cache UCLA buildings, or look one up.")
    parser.add_argument("query", nargs="?", help="building name to resolve")
    parser.add_argument("--force", action="store_true", help="re-download even if cached")
    args = parser.parse_args()

    bs = load_buildings(force_download=args.force)
    print(f"{len(bs)} named buildings in {BUILDINGS_PATH.name}")
    if args.query:
        from campus_nav.geo import nearest_node
        from campus_nav.graph import load_graph
        b = resolve(args.query, bs)
        node, dist = nearest_node(load_graph(), b.lat, b.lon)
        print(f"{b.name} ({b.lat}, {b.lon}) {b.osm_id} -> node {node}, {dist:.1f} m away")
