"""High-level routing: building names in, Route out, with accessibility mode.

Accessibility policy
--------------------
accessible=True means the route must NEVER use stairs. There is no penalty
or fallback mode: if no step-free route exists in the map data, we raise
NoRouteError and tell the user, rather than sending someone with a mobility
disability toward a staircase.
"""

from collections import deque
from dataclasses import dataclass
from functools import lru_cache

from campus_nav.astar import WALKING_SPEED_MPS, NoRouteError, Route, astar, length_cost
from campus_nav.buildings import Building, resolve
from campus_nav.geo import nearest_node, nodes_within

# If the nearest step-free path node is farther than this from a building,
# we don't trust that it really serves the building. Normal snaps are at most
# ~110 m (median 25 m), so this is generous.
MAX_ACCESSIBLE_SNAP_M = 150

# Consider every path node up to this much farther than the nearest one as a
# possible start/end point for a building (other sides, other entrances).
SNAP_SLACK_M = 40


def is_steps(data: dict) -> bool:
    # After simplification (edge_attrs_differ=["highway"]) highway is a single
    # string per edge, but handle a list defensively: any stairs means stairs.
    hw = data.get("highway")
    return hw == "steps" or (isinstance(hw, list) and "steps" in hw)


def step_free_cost(u, v, data):
    """Edge cost for accessible mode: stairs are not allowed at all."""
    return None if is_steps(data) else data["length"]


@dataclass
class RouteResult:
    origin: Building
    destination: Building
    route: Route
    accessible: bool
    origin_snap_m: float        # straight-line meters from building point to the start node used
    destination_snap_m: float   # ... and from the end node used to the destination building

    @property
    def total_m(self) -> float:
        """Path distance plus the short walks to/from the building points."""
        return self.route.distance_m + self.origin_snap_m + self.destination_snap_m

    @property
    def time_min(self) -> float:
        return self.total_m / WALKING_SPEED_MPS / 60


# --------------------------------------------------------------------------
# Step-free connectivity
# --------------------------------------------------------------------------

def step_free_components(G) -> dict:
    """Label each node with a component id, using only non-stair edges.

    Two nodes share a label exactly when a step-free path connects them.
    Every edge in the walking graph has a reverse edge (checked: 0 missing),
    so plain BFS finds the components; no need for Tarjan/Kosaraju.
    O(V + E).
    """
    label = {}
    next_id = 0
    for start in G.nodes:
        if start in label:
            continue
        label[start] = next_id
        queue = deque([start])
        while queue:
            u = queue.popleft()
            for v, edges in G[u].items():
                if v not in label and any(not is_steps(d) for d in edges.values()):
                    label[v] = next_id
                    queue.append(v)
        next_id += 1
    return label


@lru_cache(maxsize=4)
def _main_step_free_nodes(G) -> frozenset:
    """Nodes in the largest step-free component (the campus-wide network).

    Cached per graph object: computing it is O(V + E), ~10 ms here.
    """
    label = step_free_components(G)
    sizes = {}
    for comp in label.values():
        sizes[comp] = sizes.get(comp, 0) + 1
    main = max(sizes, key=sizes.get)
    return frozenset(n for n, c in label.items() if c == main)


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def endpoints(G, building: Building, accessible: bool) -> dict:
    """Candidate graph nodes where a route may start/end for this building.

    Returns {node_id: straight-line meters from the building point}. The
    candidates are every step-free-network node within SNAP_SLACK_M of the
    nearest one, so a route can use whichever side of the building is
    cheapest. A* adds the straight-line meters to the cost, so a farther
    candidate only wins if it saves more walking than it costs.

    Why only step-free-network nodes, in BOTH modes:
      * Accessible mode needs this: 29 buildings (Boelter, Powell, Math
        Sciences, ...) have a nearest node only reachable by stairs, so every
        accessible route to them would wrongly fail.
      * Normal mode uses the same candidates so the modes are comparable:
        with identical endpoints, accessible cost >= normal cost always holds
        (removing edges can't make the best path cheaper). It also stops
        normal routes from ending on a stair landing.
    If no step-free node is within MAX_ACCESSIBLE_SNAP_M, normal mode falls
    back to the nearest node of any kind; accessible mode reports no route.
    """
    main = _main_step_free_nodes(G)
    _, nearest_d = nearest_node(G, building.lat, building.lon, allowed=main)
    if nearest_d > MAX_ACCESSIBLE_SNAP_M:
        if not accessible:
            node, d = nearest_node(G, building.lat, building.lon)
            return {node: d}
        raise NoRouteError(
            f"No step-free route available: the nearest step-free path to "
            f"{building.name} is {nearest_d:.0f} m away."
        )
    return nodes_within(G, building.lat, building.lon, nearest_d + SNAP_SLACK_M, allowed=main)


def plan_route(G, buildings, origin_query: str, destination_query: str,
               accessible: bool = False) -> RouteResult:
    """Resolve two building names and find the shortest walking route.

    Raises BuildingNotFound for an unknown/ambiguous name, and NoRouteError
    when no route (or no step-free route, if accessible) exists.
    """
    origin = resolve(origin_query, buildings)
    destination = resolve(destination_query, buildings)

    sources = endpoints(G, origin, accessible)
    targets = endpoints(G, destination, accessible)

    cost = step_free_cost if accessible else length_cost
    try:
        route = astar(G, sources, targets, edge_cost=cost)
    except NoRouteError:
        kind = "step-free route" if accessible else "route"
        raise NoRouteError(
            f"No {kind} available from {origin.name} to {destination.name}."
        ) from None

    return RouteResult(origin, destination, route, accessible,
                       sources[route.path[0]], targets[route.path[-1]])
