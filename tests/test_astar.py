"""Tests for the A* implementation itself, independent of campus data."""

import math
import random

import networkx as nx
import pytest

from campus_nav.astar import NoRouteError, astar
from campus_nav.geo import haversine_m
from tests.conftest import make_graph


# --------------------------------------------------------------------------
# The 5-node whiteboard example
# --------------------------------------------------------------------------
#        D
#        |3
#        A ---4--- C ---5--- E        goal = E
#         \       /
#          2     1
#           \   /
#             B
#
# Nodes sit on a north-south line, 1 unit = 0.001 deg latitude = 111.195 m,
# so the haversine heuristic gives h = straight-line units to E:
#   A=8  B=6  C=5  D=11  E=0   (never more than the true remaining cost)

def whiteboard_graph():
    m = 111.195  # meters per unit (0.001 deg latitude)
    nodes = {
        "A": (0.000, 0.0),
        "B": (0.002, 0.0),
        "C": (0.003, 0.0),
        "E": (0.008, 0.0),
        "D": (-0.003, 0.0),     # dead end pointing away from E
    }
    edges = [
        ("A", "B", 2 * m, "footway"),
        ("A", "C", 4 * m, "footway"),
        ("B", "C", 1 * m, "footway"),
        ("C", "E", 5 * m, "footway"),
        ("A", "D", 3 * m, "footway"),
    ]
    return make_graph(nodes, edges)


def test_whiteboard_example_finds_optimal_path():
    T = whiteboard_graph()
    route = astar(T, "A", "E")
    assert route.path == ["A", "B", "C", "E"]
    assert route.distance_m == pytest.approx(8 * 111.195)


def test_heuristic_skips_dead_end_that_dijkstra_explores():
    T = whiteboard_graph()
    with_h = astar(T, "A", "E")
    without_h = astar(T, "A", "E", use_heuristic=False)
    assert with_h.path == without_h.path
    # A* expands A, B, C, E and never D (it points away from E).
    # Dijkstra expands A, B, D, C, E: D's cost (3) ties C's, and D was queued
    # first. (E counts: it is expanded before the virtual SINK is popped.)
    assert with_h.nodes_expanded == 4
    assert without_h.nodes_expanded == 5


# --------------------------------------------------------------------------
# Edge cases
# --------------------------------------------------------------------------

def test_source_equals_target():
    T = whiteboard_graph()
    route = astar(T, "C", "C")
    assert route.path == ["C"]
    assert route.distance_m == 0
    assert route.time_s == 0


def test_disconnected_graph_raises():
    T = make_graph(
        {1: (34.0, -118.0), 2: (34.0, -117.999), 3: (34.01, -118.0), 4: (34.01, -117.999)},
        [(1, 2, 100, "footway"), (3, 4, 100, "footway")],   # two islands
    )
    with pytest.raises(NoRouteError):
        astar(T, 1, 4)


def test_all_edges_disallowed_raises():
    T = whiteboard_graph()
    with pytest.raises(NoRouteError):
        astar(T, "A", "E", edge_cost=lambda u, v, d: None)


def test_unknown_node_raises():
    with pytest.raises(KeyError):
        astar(whiteboard_graph(), "A", "Z")


def test_cheapest_parallel_edge_is_used():
    # Two parallel edges between the same nodes: stairs (short) and a ramp (long).
    T = make_graph({1: (34.0, -118.0), 2: (34.0, -117.9995)},
                   [(1, 2, 50, "steps"), (1, 2, 80, "footway")])
    assert astar(T, 1, 2).distance_m == 50
    no_stairs = astar(T, 1, 2, edge_cost=lambda u, v, d: None if d["highway"] == "steps" else d["length"])
    assert no_stairs.distance_m == 80


def test_multi_source_multi_target_picks_cheapest_combination():
    # Line 1 - 2 - 3 - 4, 100 m each. Start at 1 (extra 50) or 2 (extra 200);
    # end at 3 (extra 0) or 4 (extra 10).
    T = make_graph({n: (34.0 + 0.001 * n, -118.0) for n in range(1, 5)},
                   [(1, 2, 111.2, "footway"), (2, 3, 111.2, "footway"), (3, 4, 111.2, "footway")])
    route = astar(T, {1: 50, 2: 200}, {3: 0, 4: 10})
    # 1->2->3: 50 + 222.4 + 0 = 272.4   beats   2->3: 200 + 111.2 = 311.2
    assert route.path == [1, 2, 3]
    assert route.cost == pytest.approx(272.4)
    assert route.distance_m == pytest.approx(222.4)


# --------------------------------------------------------------------------
# Against an independent implementation, on the real campus graph
# --------------------------------------------------------------------------

def test_heuristic_is_admissible_on_every_edge(G):
    # A* is only guaranteed optimal if h never overestimates. Since h is the
    # straight-line distance, that holds if no edge is shorter than the
    # straight line between its endpoints.
    for u, v, d in G.edges(data=True):
        straight = haversine_m(G.nodes[u]["y"], G.nodes[u]["x"], G.nodes[v]["y"], G.nodes[v]["x"])
        assert d["length"] >= straight - 0.01


def test_matches_networkx_dijkstra_on_random_pairs(G):
    # networkx is used here ONLY as an independent answer key, never in the
    # routing code itself.
    rng = random.Random(42)
    nodes = list(G.nodes)
    for _ in range(200):
        s, t = rng.sample(nodes, 2)
        expected = nx.shortest_path_length(G, s, t, weight="length")
        assert astar(G, s, t).distance_m == pytest.approx(expected, abs=1e-6)


def test_astar_expands_fewer_nodes_than_dijkstra(G):
    rng = random.Random(7)
    nodes = list(G.nodes)
    a = d = 0
    for _ in range(100):
        s, t = rng.sample(nodes, 2)
        a += astar(G, s, t).nodes_expanded
        d += astar(G, s, t, use_heuristic=False).nodes_expanded
    assert a < 0.5 * d   # measured: ~68% fewer


def test_path_is_connected_and_length_adds_up(G):
    rng = random.Random(3)
    s, t = rng.sample(list(G.nodes), 2)
    route = astar(G, s, t)
    total = 0.0
    for u, v in zip(route.path, route.path[1:]):
        assert G.has_edge(u, v)
        total += min(d["length"] for d in G[u][v].values())
    assert total == pytest.approx(route.distance_m)
    assert not math.isinf(route.cost)
