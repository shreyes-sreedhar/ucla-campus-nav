"""End-to-end routing tests: building names in, routes out."""

import random

import pytest

from campus_nav.astar import NoRouteError
from campus_nav.router import endpoints, is_steps, plan_route
from tests.conftest import make_graph


def stair_hops(G, path):
    """Hops in the path where the only way between the two nodes is stairs."""
    return sum(
        all(is_steps(d) for d in G[u][v].values())
        for u, v in zip(path, path[1:])
    )


# --------------------------------------------------------------------------
# 1. Building to itself
# --------------------------------------------------------------------------

@pytest.mark.parametrize("accessible", [False, True])
def test_route_from_building_to_itself(G, buildings, accessible):
    r = plan_route(G, buildings, "Royce Hall", "Royce Hall", accessible=accessible)
    assert len(r.route.path) == 1
    assert r.route.distance_m == 0
    assert r.time_min < 1


# --------------------------------------------------------------------------
# 2. Known nearby pairs (ranges checked against a map: Powell and Royce face
#    each other across Dickson Plaza; Royce to Boelter is a ~6-8 min walk)
# --------------------------------------------------------------------------

def test_powell_to_royce_is_short(G, buildings):
    r = plan_route(G, buildings, "Powell Library", "Royce Hall")
    assert 100 < r.total_m < 400
    assert r.time_min < 5


def test_royce_to_boelter(G, buildings):
    r = plan_route(G, buildings, "Royce Hall", "Boelter Hall")
    assert 400 < r.total_m < 800
    assert 4 < r.time_min < 10


def test_route_is_symmetric_in_distance(G, buildings):
    # Every edge goes both ways with the same length, so A->B == B->A.
    ab = plan_route(G, buildings, "Kerckhoff Hall", "Young Hall")
    ba = plan_route(G, buildings, "Young Hall", "Kerckhoff Hall")
    assert ab.route.cost == pytest.approx(ba.route.cost)


# --------------------------------------------------------------------------
# 3. Accessible vs normal
# --------------------------------------------------------------------------

def test_known_pair_avoids_stairs(G, buildings):
    # Pauley -> Kerckhoff normally takes a staircase; the step-free route is longer.
    normal = plan_route(G, buildings, "Pauley", "Kerckhoff Hall")
    accessible = plan_route(G, buildings, "Pauley", "Kerckhoff Hall", accessible=True)
    assert any(is_steps(min(G[u][v].values(), key=lambda d: d["length"]))
               for u, v in zip(normal.route.path, normal.route.path[1:]))
    assert stair_hops(G, accessible.route.path) == 0
    assert accessible.route.path != normal.route.path
    assert accessible.total_m > normal.total_m


def test_accessible_routes_never_use_stairs_and_are_never_cheaper(G, buildings):
    rng = random.Random(1)
    differed = 0
    for _ in range(150):
        a, b = rng.sample(buildings, 2)
        normal = plan_route(G, buildings, a.name, b.name)
        acc = plan_route(G, buildings, a.name, b.name, accessible=True)

        # Never a stair: every hop must have at least one non-stairs edge.
        assert stair_hops(G, acc.route.path) == 0, (a.name, b.name)

        # Removing edges can't make the best route cheaper (same endpoints).
        if not (acc.origin_limited or acc.destination_limited):
            assert acc.route.cost >= normal.route.cost - 1e-6, (a.name, b.name)
        differed += acc.route.path != normal.route.path
    assert differed > 0   # the accessibility mode actually changes routes


def test_stairs_next_to_building_is_flagged_not_failed(G, buildings):
    # Boelter Hall's nearest mapped path needs stairs. Accessible mode must
    # still return a route, ending at the closest step-free point, and flag it.
    boelter = next(b for b in buildings if b.name == "Boelter Hall")
    _, limited = endpoints(G, boelter, accessible=True)
    assert limited
    r = plan_route(G, buildings, "Royce Hall", "Boelter Hall", accessible=True)
    assert r.destination_limited and not r.origin_limited
    assert stair_hops(G, r.route.path) == 0
    assert r.destination_snap_m < 150


# --------------------------------------------------------------------------
# 4. Unreachable cases (hand-built graphs; the campus graph is connected)
# --------------------------------------------------------------------------
#   West Hall                                   East Hall
#      1 ------- footway 185 m ------- 2 ==steps 46 m== 3

def stairs_only_graph():
    return make_graph(
        {1: (34.0, -118.0), 2: (34.0, -117.998), 3: (34.0, -117.9975)},
        [(1, 2, 185, "footway"), (2, 3, 46.2, "steps")],
    )


def test_normal_route_uses_the_stairs(toy_buildings):
    r = plan_route(stairs_only_graph(), toy_buildings, "West Hall", "East Hall")
    assert r.route.path == [1, 2, 3]
    assert not r.destination_limited


def test_accessible_route_stops_at_closest_step_free_point(toy_buildings):
    T = stairs_only_graph()
    r = plan_route(T, toy_buildings, "West Hall", "East Hall", accessible=True)
    assert r.route.path == [1, 2]                 # stops before the stairs
    assert stair_hops(T, r.route.path) == 0
    assert r.destination_limited                  # caller must tell the user
    assert r.destination_snap_m == pytest.approx(46.2, abs=1)


def test_disconnected_buildings_raise_no_route(toy_buildings):
    #   West Hall: 1 -- 4        East Hall: 3 -- 5   (no link between them)
    T = make_graph(
        {1: (34.0, -118.0), 4: (34.001, -118.0), 3: (34.0, -117.9975), 5: (34.001, -117.9975)},
        [(1, 4, 111, "footway"), (3, 5, 111, "footway")],
    )
    with pytest.raises(NoRouteError, match="No route available"):
        plan_route(T, toy_buildings, "West Hall", "East Hall")
