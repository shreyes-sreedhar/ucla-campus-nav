"""Download, simplify, and cache the UCLA walking network from OpenStreetMap.

The graph is a networkx MultiDiGraph produced by OSMnx:
  * nodes = intersections / path endpoints, with attributes  y (lat), x (lon)
  * edges = walkable path segments, with attributes  length (meters), highway, ...

We only use networkx as a *container* here. Routing (A*) is implemented by hand
in campus_nav/astar.py.
"""

from pathlib import Path

import networkx as nx
import osmnx as ox

# OSM place query and its boundary (relation 7493269, ~1.66 km^2).
PLACE_QUERY = "University of California, Los Angeles"

# Grow the campus outline by this much so sidewalks along the campus edge
# (Hilgard, Sunset, Le Conte, Gayley) are included.
BUFFER_METERS = 150

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
GRAPH_PATH = DATA_DIR / "ucla_walk.graphml"

# Raw Overpass/Nominatim responses go here (gitignored), so re-running the
# download while developing doesn't hit the OSM servers again.
ox.settings.cache_folder = str(DATA_DIR.parent / "cache")
ox.settings.use_cache = True


def campus_polygon(buffer_m: float = BUFFER_METERS):
    """Return the UCLA boundary polygon (lat/lon), buffered by buffer_m meters."""
    gdf = ox.geocode_to_gdf(PLACE_QUERY)
    # Buffering in degrees is meaningless, so project to a local metric CRS
    # (UTM), buffer in meters, then project back to lat/lon (EPSG:4326).
    projected = ox.projection.project_gdf(gdf)
    projected["geometry"] = projected.buffer(buffer_m)
    return ox.projection.project_gdf(projected, to_latlong=True).geometry.iloc[0]


def download_graph() -> nx.MultiDiGraph:
    """Download the walking network for the buffered campus polygon."""
    polygon = campus_polygon()

    # simplify=False: we simplify ourselves below, so we can control which
    # edges are allowed to merge.
    G = ox.graph_from_polygon(polygon, network_type="walk", simplify=False)

    # Simplification removes interior nodes along a path that only bend the
    # line (degree-2 nodes) and merges their edges into one longer edge.
    # edge_attrs_differ=["highway"] keeps a node wherever the highway tag
    # changes, so a staircase never gets merged with a footway into one edge.
    # Without this, a merged edge would have highway=["footway", "steps"] and
    # accessibility mode couldn't drop just the stairs.
    G = ox.simplify_graph(G, edge_attrs_differ=["highway"])
    return G


def load_graph(path: Path = GRAPH_PATH, force_download: bool = False) -> nx.MultiDiGraph:
    """Load the cached graph from disk, downloading and saving it first if needed."""
    if path.exists() and not force_download:
        return ox.load_graphml(path)

    G = download_graph()
    path.parent.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(G, path)
    return G


def graph_stats(G: nx.MultiDiGraph) -> dict:
    """Summary numbers for the README and resume."""
    # Walking graphs store each footpath in both directions (u->v and v->u),
    # so the number of physical path segments is half the directed edge count.
    undirected_segments = G.to_undirected().number_of_edges()
    steps = sum(1 for _, _, d in G.edges(data=True) if d.get("highway") == "steps")
    total_m = sum(d["length"] for _, _, d in G.to_undirected().edges(data=True))
    return {
        "nodes": G.number_of_nodes(),
        "directed_edges": G.number_of_edges(),
        "path_segments": undirected_segments,
        "steps_directed_edges": steps,
        "total_path_km": round(total_m / 1000, 1),
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Download/cache the UCLA walking graph.")
    parser.add_argument("--force", action="store_true", help="re-download even if cached")
    args = parser.parse_args()

    G = load_graph(force_download=args.force)
    print(f"Saved to {GRAPH_PATH}")
    for k, v in graph_stats(G).items():
        print(f"  {k:>22}: {v}")
