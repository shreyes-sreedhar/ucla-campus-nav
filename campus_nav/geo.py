"""Geographic helpers: great-circle distance and nearest-node lookup.

Written by hand (no osmnx.distance) so every piece of the routing pipeline is
explainable. The same haversine function is the A* heuristic in astar.py.
"""

import math

EARTH_RADIUS_M = 6_371_008.8  # mean Earth radius (IUGG), meters


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in meters between two (lat, lon) points in degrees.

    Haversine formula:
        a = sin^2(dlat/2) + cos(lat1) * cos(lat2) * sin^2(dlon/2)
        d = 2R * asin(sqrt(a))
    """
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def nearest_node(G, lat: float, lon: float, allowed=None) -> tuple[int, float]:
    """Return (node_id, distance_m) of the graph node closest to (lat, lon).

    Brute-force linear scan: O(N) per query. With ~3k nodes this takes a few
    milliseconds, so a spatial index (k-d tree / ball tree) isn't worth it yet.

    allowed: optional set of node ids to restrict the search to (e.g. only
    nodes reachable without stairs).
    """
    best_node, best_dist = None, math.inf
    for node, data in G.nodes(data=True):
        if allowed is not None and node not in allowed:
            continue
        d = haversine_m(lat, lon, data["y"], data["x"])
        if d < best_dist:
            best_node, best_dist = node, d
    if best_node is None:
        raise ValueError("graph has no candidate nodes")
    return best_node, best_dist


def nodes_within(G, lat: float, lon: float, radius_m: float, allowed=None) -> dict:
    """All nodes within radius_m of (lat, lon), as {node_id: distance_m}. O(N)."""
    out = {}
    for node, data in G.nodes(data=True):
        if allowed is not None and node not in allowed:
            continue
        d = haversine_m(lat, lon, data["y"], data["x"])
        if d <= radius_m:
            out[node] = d
    return out
