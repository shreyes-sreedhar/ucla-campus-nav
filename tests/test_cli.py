"""Tests for the command-line interface (route.py), called in-process."""

import pytest

import route


def run(capsys, *argv):
    code = route.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_basic_route_in_imperial(capsys):
    code, out, _ = run(capsys, "Royce Hall", "Boelter Hall")
    assert code == 0
    assert "Royce Hall -> Boelter Hall" in out
    assert " mi " in out or " ft " in out
    assert "staircase" in out          # the regular route uses stairs


def test_accessible_route_has_no_stairs_and_explains_limit(capsys):
    code, out, _ = run(capsys, "Royce Hall", "Boelter Hall", "--accessible")
    assert code == 0
    assert "step-free route" in out
    assert "Stairs:     none (step-free)" in out
    assert "Note: the path next to Boelter Hall has stairs" in out


def test_accessible_shows_detour_vs_stairs_route(capsys):
    code, out, _ = run(capsys, "Pauley", "Kerckhoff Hall", "--accessible")
    assert code == 0
    assert "longer than the route with stairs" in out


def test_metric_flag(capsys):
    _, out, _ = run(capsys, "Powell Library", "Royce Hall", "--metric")
    assert " m\n" in out and " ft" not in out


def test_ambiguous_building_exit_code_and_suggestions(capsys):
    code, out, err = run(capsys, "young", "Royce Hall")
    assert code == route.EXIT_NOT_FOUND
    assert "Did you mean" in err and "Young Hall" in err
    assert out == ""


def test_missing_arguments_is_usage_error(capsys):
    with pytest.raises(SystemExit) as e:
        route.main([])
    assert e.value.code == 2


def test_stats(capsys):
    code, out, _ = run(capsys, "--stats")
    assert code == 0
    assert "Nodes" in out and "Named buildings" in out
