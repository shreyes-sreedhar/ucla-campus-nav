"""Tests for building name lookup and unit conversion."""

import pytest

from campus_nav.buildings import BuildingNotFound, normalize, resolve
from campus_nav.geo import haversine_m
from campus_nav.units import format_distance, ft_to_m, m_to_ft, m_to_mi, m_to_yd


# ---------------- building lookup ----------------

def test_buildings_loaded(buildings):
    names = {b.name for b in buildings}
    assert len(buildings) > 200
    assert {"Royce Hall", "Boelter Hall", "Powell Library"} <= names


@pytest.mark.parametrize("query, expected", [
    ("Royce Hall", "Royce Hall"),        # exact
    ("royce hall", "Royce Hall"),        # case
    ("  ROYCE-HALL! ", "Royce Hall"),    # punctuation / spaces
    ("boelter", "Boelter Hall"),         # word prefix
    ("math sci", "Math Sciences"),       # multi-word prefix
    ("Boelterr Hal", "Boelter Hall"),    # typo
    ("Royse Hall", "Royce Hall"),        # typo with a close runner-up (Rolfe Hall)
    ("Kerkhoff", "Kerckhoff Hall"),      # typo, generic word omitted
])
def test_resolve(buildings, query, expected):
    assert resolve(query, buildings).name == expected


def test_ambiguous_name_lists_options(buildings):
    with pytest.raises(BuildingNotFound) as err:
        resolve("young", buildings)
    assert "Young Hall" in err.value.suggestions
    assert "Charles E. Young Research Library" in err.value.suggestions


def test_made_up_name_is_not_silently_matched(buildings):
    # Shares " hall" with real buildings, but isn't one. Must ask, not guess.
    with pytest.raises(BuildingNotFound) as err:
        resolve("Nowhere Hall", buildings)
    assert err.value.suggestions        # offers options instead


@pytest.mark.parametrize("query", ["zzzz", "", "   ", "Hogwarts", "Smith Hall"])
def test_unknown_name_raises(buildings, query):
    with pytest.raises(BuildingNotFound):
        resolve(query, buildings)


def test_normalize():
    assert normalize("Boelter  Hall!") == "boelter hall"


# ---------------- distance + units ----------------

def test_haversine_one_degree_latitude():
    # One degree of latitude is ~111.2 km everywhere.
    assert haversine_m(34.0, -118.0, 35.0, -118.0) == pytest.approx(111_195, rel=1e-3)


def test_unit_conversions_exact():
    assert m_to_ft(0.3048) == pytest.approx(1)
    assert m_to_yd(0.9144) == pytest.approx(1)
    assert m_to_mi(1609.344) == pytest.approx(1)
    assert ft_to_m(m_to_ft(523.7)) == pytest.approx(523.7)


@pytest.mark.parametrize("meters, imperial, metric", [
    (12, "39 ft (13 yd)", "12 m"),
    (160, "525 ft (175 yd)", "160 m"),
    (400, "0.25 mi (1,312 ft)", "400 m"),
    (1609.344, "1.00 mi (5,280 ft)", "1.61 km"),
])
def test_format_distance(meters, imperial, metric):
    assert format_distance(meters) == imperial          # imperial is the default
    assert format_distance(meters, "metric") == metric


def test_format_distance_rejects_unknown_units():
    with pytest.raises(ValueError):
        format_distance(10, "furlongs")
