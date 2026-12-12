"""A* shortest-path search, implemented from scratch.

networkx is used only to *read* the graph (G.nodes, G[u]); no networkx or
osmnx routing functions are called.

Key ideas
---------
g(n)  cost of the best known path from the source to n
h(n)  heuristic: straight-line (haversine) distance from n to the target
f(n)  g(n) + h(n), the estimated total cost of a route through n

A* always expands the frontier node with the smallest f. Because h never
overestimates (a straight line is never longer than a walking path), the
first time the target is popped from the queue its g is optimal.
"""

import heapq
import itertools
import math
from dataclasses import dataclass
from typing import Callable, Optional

from campus_nav.geo import haversine_m

# Average adult walking speed: 1.4 m/s (about 5 km/h, a 12-minute mile and a half).
WALKING_SPEED_MPS = 1.4

# edge_cost(u, v, edge_data) -> cost, or None if the edge may not be used.
EdgeCost = Callable[[int, int, dict], Optional[float]]


def length_cost(u, v, data) -> float:
    """Default edge cost: physical length in meters."""
    return data["length"]


class NoRouteError(Exception):
    """Raised when the target cannot be reached from the source."""


@dataclass
class Route:
    path: list            # node ids, source first, target last
    distance_m: float     # real walking distance (sum of edge lengths)
    cost: float           # sum of edge costs (differs from distance if edges are penalized)
    nodes_expanded: int   # how many nodes A* popped and expanded (search effort)

    @property
    def time_s(self) -> float:
        return self.distance_m / WALKING_SPEED_MPS

    @property
    def time_min(self) -> float:
        return self.time_s / 60


def astar(G, source, target, edge_cost: EdgeCost = length_cost, use_heuristic: bool = True) -> Route:
    """Find the cheapest path from source to target.

    use_heuristic=False makes h(n) = 0, which turns A* into Dijkstra's
    algorithm. Handy for checking correctness and measuring A*'s speedup.
    """
    if source not in G or target not in G:
        raise KeyError("source or target node not in graph")

    ty, tx = G.nodes[target]["y"], G.nodes[target]["x"]

    def h(n) -> float:
        if not use_heuristic:
            return 0.0
        d = G.nodes[n]
        return haversine_m(d["y"], d["x"], ty, tx)

    # g_score[n]: cheapest cost found so far from source to n.
    g_score = {source: 0.0}
    # came_from[n] = (previous node, length of the edge used). Lets us rebuild
    # the path and its true length in meters at the end.
    came_from = {}
    # Nodes whose optimal cost is final. Never expand a node twice.
    closed = set()

    # Priority queue of (f, tiebreak, node). heapq is a binary min-heap: push
    # and pop are O(log n). The counter breaks ties between equal f values so
    # Python never has to compare node ids, and gives first-in-first-out order.
    counter = itertools.count()
    open_heap = [(h(source), next(counter), source)]
    expanded = 0

    while open_heap:
        f, _, current = heapq.heappop(open_heap)

        # "Lazy deletion": heapq can't lower a key in place, so when we find a
        # cheaper path to a node we push it again. The stale, more expensive
        # copies stay in the heap and get skipped here.
        if current in closed:
            continue

        if current == target:
            return _build_route(came_from, source, target, g_score[target], expanded)

        closed.add(current)
        expanded += 1

        # G[current] maps neighbor -> {edge_key: edge_data}. It's a
        # MultiDiGraph, so there can be several parallel edges to one neighbor
        # (e.g. a staircase and a ramp). Use the cheapest allowed one.
        for neighbor, edges in G[current].items():
            if neighbor in closed:
                continue
            best_cost, best_len = math.inf, None
            for data in edges.values():
                c = edge_cost(current, neighbor, data)
                if c is not None and c < best_cost:
                    best_cost, best_len = c, data["length"]
            if best_len is None:      # every parallel edge was disallowed
                continue

            tentative_g = g_score[current] + best_cost
            if tentative_g < g_score.get(neighbor, math.inf):
                # Found a better path to neighbor: record it and (re)queue it.
                g_score[neighbor] = tentative_g
                came_from[neighbor] = (current, best_len)
                heapq.heappush(open_heap, (tentative_g + h(neighbor), next(counter), neighbor))

    raise NoRouteError(f"no path from {source} to {target}")


def _build_route(came_from, source, target, cost, expanded) -> Route:
    """Walk came_from pointers backward from target to source."""
    path, distance = [target], 0.0
    node = target
    while node != source:
        prev, length = came_from[node]
        distance += length
        path.append(prev)
        node = prev
    path.reverse()
    return Route(path=path, distance_m=distance, cost=cost, nodes_expanded=expanded)
