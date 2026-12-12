"""Shared pytest fixtures.

Campus tests use the committed data/ files, so they run offline and give the
same answers on every machine (and in CI later).
"""

import networkx as nx
import pytest

from campus_nav.buildings import Building, load_buildings
from campus_nav.graph import load_graph


@pytest.fixture(scope="session")
def G():
    # scope="session": load the 2.8 MB graph once for the whole test run.
    return load_graph()


@pytest.fixture(scope="session")
def buildings():
    return load_buildings()


def make_graph(nodes: dict, edges: list) -> nx.MultiDiGraph:
    """Build a small walking graph by hand.

    nodes: {id: (lat, lon)}
    edges: [(u, v, length_m, highway)], added in both directions like OSMnx does.
    """
    T = nx.MultiDiGraph()
    for n, (lat, lon) in nodes.items():
        T.add_node(n, y=lat, x=lon)
    for u, v, length, hw in edges:
        T.add_edge(u, v, length=length, highway=hw)
        T.add_edge(v, u, length=length, highway=hw)
    return T


@pytest.fixture
def toy_buildings():
    """Two buildings ~230 m apart on the toy graphs below."""
    return [
        Building("West Hall", 34.0, -118.0, "toy/1"),
        Building("East Hall", 34.0, -117.9975, "toy/2"),
    ]
