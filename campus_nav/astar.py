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

Multiple sources / targets
--------------------------
A building doesn't touch the path network at one exact node; it has several
nearby nodes (different sides, different entrances). So source and target can
also be dicts {node: extra_cost}, where extra_cost is the straight-line walk
between the building and that node:
  * every source starts in the queue with g = its extra cost
  * every target connects to a virtual SINK node with an edge of its extra cost
A* then finds the cheapest building-to-building route over all combinations
in a single search. With a single node and cost 0 it's ordinary A*.
"""

import heapq
import itertools
import math
from dataclasses import dataclass
from typing import Callable, Optional

from campus_nav.geo import haversine_m

# Average adult walking speed: 1.4 m/s (about 5 km/h).
WALKING_SPEED_MPS = 1.4

# edge_cost(u, v, edge_data) -> cost, or None if the edge may not be used.
EdgeCost = Callable[[int, int, dict], Optional[float]]

# Virtual goal node. Each target has an edge to it; reaching SINK = done.
_SINK = object()


def length_cost(u, v, data) -> float:
    """Default edge cost: physical length in meters."""
    return data["length"]


class NoRouteError(Exception):
    """Raised when the target cannot be reached from the source."""


@dataclass
class Route:
    path: list            # node ids, first node is a source, last is a target
    distance_m: float     # walking distance along graph edges (sum of edge lengths)
    cost: float           # total cost minimized: edge costs + source/target extra costs
    nodes_expanded: int   # how many nodes A* popped and expanded (search effort)

    @property
    def time_s(self) -> float:
        return self.distance_m / WALKING_SPEED_MPS

    @property
    def time_min(self) -> float:
        return self.time_s / 60


def astar(G, source, target, edge_cost: EdgeCost = length_cost, use_heuristic: bool = True) -> Route:
    """Find the cheapest path from source to target.

    source, target: a node id, or a dict {node id: extra cost}.
    use_heuristic=False makes h(n) = 0, which turns A* into Dijkstra's
    algorithm. Handy for checking correctness and measuring A*'s speedup.
    """
    sources = source if isinstance(source, dict) else {source: 0.0}
    targets = target if isinstance(target, dict) else {target: 0.0}
    if not sources or not targets:
        raise ValueError("need at least one source and one target")
    for n in itertools.chain(sources, targets):
        if n not in G:
            raise KeyError(f"node {n} not in graph")

    target_pts = [(G.nodes[t]["y"], G.nodes[t]["x"], extra) for t, extra in targets.items()]

    def h(n) -> float:
        # Lower bound on the remaining cost: straight line to the closest
        # target, plus that target's extra cost. Still never overestimates,
        # because any real route must end at some target t and pay at least
        # straight_line(n, t) + extra(t).
        if not use_heuristic or n is _SINK:
            return 0.0
        d = G.nodes[n]
        return min(haversine_m(d["y"], d["x"], ty, tx) + extra for ty, tx, extra in target_pts)

    # g_score[n]: cheapest cost found so far from (any) source to n.
    g_score = dict(sources)
    # came_from[n] = (previous node, length of the edge used). Lets us rebuild
    # the path and its true length in meters at the end. Sources have no entry.
    came_from = {}
    # Nodes whose optimal cost is final. Never expand a node twice.
    closed = set()

    # Priority queue of (f, tiebreak, node). heapq is a binary min-heap: push
    # and pop are O(log n). The counter breaks ties between equal f values so
    # Python never has to compare node ids, and gives first-in-first-out order.
    counter = itertools.count()
    open_heap = [(g + h(n), next(counter), n) for n, g in sources.items()]
    heapq.heapify(open_heap)
    expanded = 0

    while open_heap:
        f, _, current = heapq.heappop(open_heap)

        if current is _SINK:
            # The first time SINK is popped, its cost is optimal (same
            # argument as for any node in A*).
            return _build_route(came_from, g_score[_SINK], expanded)

        # "Lazy deletion": heapq can't lower a key in place, so when we find a
        # cheaper path to a node we push it again. The stale, more expensive
        # copies stay in the heap and get skipped here.
        if current in closed:
            continue
        closed.add(current)
        expanded += 1

        # Reaching a target: relax its virtual edge to SINK.
        if current in targets:
            total = g_score[current] + targets[current]
            if total < g_score.get(_SINK, math.inf):
                g_score[_SINK] = total
                came_from[_SINK] = (current, 0.0)
                heapq.heappush(open_heap, (total, next(counter), _SINK))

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

    raise NoRouteError(f"no path from {list(sources)} to {list(targets)}")


def _build_route(came_from, cost, expanded) -> Route:
    """Walk came_from pointers backward from SINK until reaching a source."""
    path, distance = [], 0.0
    node = came_from[_SINK][0]          # the target node that was used
    path.append(node)
    while node in came_from:            # sources have no came_from entry
        prev, length = came_from[node]
        distance += length
        path.append(prev)
        node = prev
    path.reverse()
    return Route(path=path, distance_m=distance, cost=cost, nodes_expanded=expanded)
