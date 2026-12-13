"""High-level routing: building names in, Route out, with accessibility mode.

Accessibility policy
--------------------
accessible=True means the route must NEVER use stairs: stair edges are
removed, not penalized. If the path next to a building needs stairs, we
don't just say "no route": we route to the closest point that IS reachable
without stairs, and flag it (destination_limited / origin_limited) so the
user is told the route stops short of the building and by how much.

All distances are meters internally; convert for display with units.py.
"""

from collections import deque
from dataclasses import dataclass
from functools import lru_cache

from campus_nav.astar import WALKING_SPEED_MPS, NoRouteError, Route, astar, length_cost
from campus_nav.buildings import Building, resolve
from campus_nav.geo import nearest_node, nodes_within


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
    # True when the building's surroundings are stairs-only, so an accessible
    # route starts/ends at the closest step-free point instead.
    origin_limited: bool = False
    destination_limited: bool = False

    @property
    def total_m(self) -> float:
        """Walking distance, including the short walks to/from the buildings.

        If the route stops short of a building (limited), that remaining
        straight-line gap is NOT counted: it isn't a step-free walk we know of.
        """
        total = self.route.distance_m
        if not self.origin_limited:
            total += self.origin_snap_m
        if not self.destination_limited:
            total += self.destination_snap_m
        return total

    @property
    def door_to_door_m(self) -> float:
        """Path plus BOTH building gaps, even when limited.

        Use this for time estimates (e.g. making it to class): a person still
        has to cover a limited gap somehow (an inside elevator, a longer way
        around), so leaving it out would underestimate. Conservative.
        """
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

def endpoints(G, building: Building, accessible: bool) -> tuple[dict, bool]:
    """Candidate graph nodes where a route may start/end for this building.

    Returns ({node_id: straight-line meters from the building point}, limited).

    The candidates are every step-free-network node within SNAP_SLACK_M of
    the nearest one, so a route can use whichever side of the building is
    cheapest. A* adds the straight-line meters to the cost, so a farther
    candidate only wins if it saves more walking than it costs.

    Why step-free-network nodes, in BOTH modes:
      * Accessible mode needs this: 29 buildings (Boelter, Powell, Math
        Sciences, ...) have a nearest node only reachable by stairs, so every
        accessible route to them would wrongly fail.
      * Normal mode uses the same candidates so the modes are comparable:
        with identical endpoints, accessible cost >= normal cost always holds
        (removing edges can't make the best path cheaper). It also stops
        normal routes from ending on a stair landing.

    Exception: if the building's nearest path node is NOT on the step-free
    network, the path right next to the building needs stairs (29 of 255
    buildings, e.g. Boelter Hall):
      * normal mode uses the closest nodes of any kind (stairs are fine);
      * accessible mode uses the closest step-free points instead and sets
        limited=True, so the user is told the route stops short of the
        building and how far away it ends.
    """
    main = _main_step_free_nodes(G)
    nearest_any, any_d = nearest_node(G, building.lat, building.lon)

    if nearest_any not in main:                     # stairs next to the building
        if not accessible:
            return nodes_within(G, building.lat, building.lon, any_d + SNAP_SLACK_M), False
        _, d = nearest_node(G, building.lat, building.lon, allowed=main)
        return nodes_within(G, building.lat, building.lon, d + SNAP_SLACK_M, allowed=main), True

    candidates = nodes_within(G, building.lat, building.lon, any_d + SNAP_SLACK_M, allowed=main)
    return candidates, False


def plan_route(G, buildings, origin_query: str, destination_query: str,
               accessible: bool = False) -> RouteResult:
    """Resolve two building names and find the shortest walking route.

    Raises BuildingNotFound for an unknown/ambiguous name, and NoRouteError
    if normal mode finds the buildings disconnected.

    Accessible mode always returns a route: every accessible endpoint lies on
    the main step-free network, which is connected without stairs by
    construction. When a building's own nearest path needs stairs, the route
    ends at the closest step-free point and destination_limited /
    origin_limited tells the caller to say so.
    """
    origin = resolve(origin_query, buildings)
    destination = resolve(destination_query, buildings)

    sources, origin_limited = endpoints(G, origin, accessible)
    targets, destination_limited = endpoints(G, destination, accessible)

    cost = step_free_cost if accessible else length_cost
    try:
        route = astar(G, sources, targets, edge_cost=cost)
    except NoRouteError:
        raise NoRouteError(
            f"No route available from {origin.name} to {destination.name}."
        ) from None

    return RouteResult(origin, destination, route, accessible,
                       sources[route.path[0]], targets[route.path[-1]],
                       origin_limited, destination_limited)


# --------------------------------------------------------------------------
# Describing a route (shared by the CLI and the web API)
# --------------------------------------------------------------------------

def edge_used(G, u, v, accessible: bool) -> dict:
    """The edge A* actually used between u and v (cheapest allowed parallel edge)."""
    options = [d for d in G[u][v].values() if not (accessible and is_steps(d))]
    return min(options, key=lambda d: d["length"])


def describe_path(G, result: RouteResult) -> tuple[list[str], int]:
    """Named walkways along the route (in order), and number of staircases."""
    names, staircases, on_stairs = [], 0, False
    path = result.route.path
    for u, v in zip(path, path[1:]):
        d = edge_used(G, u, v, result.accessible)
        # A staircase is a run of consecutive stair edges; count each run once.
        if is_steps(d) and not on_stairs:
            staircases += 1
        on_stairs = is_steps(d)

        name = d.get("name")
        if isinstance(name, list):      # merged edge with several names
            name = name[0]
        if name and (not names or names[-1] != name) and name not in names:
            names.append(name)
    return names, staircases
