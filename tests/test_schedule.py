"""Tests for schedule parsing and tight-transition detection."""

import pytest

import schedule as schedule_cli
from campus_nav.schedule import (CONFLICT, LATE, OK, TIGHT, ScheduleError, analyze,
                                 format_time, parse_days, parse_schedule_rows, parse_time, summarize)


def rows(*entries):
    return [dict(zip(("course", "building", "days", "start", "end"), e)) for e in entries]


# ---------------- parsing ----------------

@pytest.mark.parametrize("text, minutes", [
    ("9:00", 540), ("09:00", 540), ("13:50", 830), ("1:50pm", 830),
    ("1:50 PM", 830), ("12:00pm", 720), ("12:15am", 15), ("2 pm", 840),
])
def test_parse_time(text, minutes):
    assert parse_time(text) == minutes


@pytest.mark.parametrize("bad", ["25:00", "9:75", "13pm", "noon", ""])
def test_parse_time_rejects_bad(bad):
    with pytest.raises(ScheduleError):
        parse_time(bad)


@pytest.mark.parametrize("text, days", [
    ("MWF", {"M", "W", "F"}), ("TR", {"T", "R"}), ("TTh", {"T", "R"}),
    ("Tu/Th", {"T", "R"}), ("m w", {"M", "W"}),
])
def test_parse_days(text, days):
    assert parse_days(text) == days


def test_format_time():
    assert format_time(540) == "9:00am" and format_time(830) == "1:50pm" and format_time(720) == "12:00pm"


def test_unknown_building_reports_row(buildings):
    with pytest.raises(ScheduleError, match="row 2 .*CS 31"):
        parse_schedule_rows(rows(("CS 31", "Hogwarts", "MWF", "9:00", "9:50")), buildings)


def test_end_before_start_rejected(buildings):
    with pytest.raises(ScheduleError, match="end time"):
        parse_schedule_rows(rows(("CS 31", "Boelter Hall", "MWF", "10:00", "9:50")), buildings)


# ---------------- analysis ----------------

def test_classifies_ok_tight_late_conflict_and_same_building(G, buildings):
    # Royce -> Boelter is ~6 min at normal speed.
    sessions = parse_schedule_rows(rows(
        ("A", "Royce Hall",   "M", "8:00",  "8:50"),
        ("B", "Boelter Hall", "M", "9:00",  "9:50"),    # 10 min gap: OK
        ("C", "Royce Hall",   "M", "9:57",  "10:30"),   # 7 min gap: TIGHT
        ("D", "Boelter Hall", "M", "10:33", "11:00"),   # 3 min gap: LATE
        ("E", "Boelter Hall", "M", "11:10", "11:30"),   # same building: OK
        ("F", "Royce Hall",   "M", "11:20", "12:00"),   # starts before E ends: CONFLICT
    ), buildings)
    statuses = [t.status for t in analyze(G, buildings, sessions)["M"]]
    assert statuses == [OK, TIGHT, LATE, OK, CONFLICT]


def test_only_days_with_classes_are_reported(G, buildings):
    sessions = parse_schedule_rows(rows(
        ("A", "Royce Hall", "TR", "9:00", "9:50"),
        ("B", "Boelter Hall", "TR", "10:00", "10:50"),
        ("C", "Kerckhoff Hall", "F", "9:00", "9:50"),     # alone on Friday
    ), buildings)
    analysis = analyze(G, buildings, sessions)
    assert set(analysis) == {"T", "R"}
    assert summarize(analysis)[OK] == 2


def test_slower_speed_can_make_a_transition_late(G, buildings):
    sessions = parse_schedule_rows(rows(
        ("A", "Royce Hall", "M", "9:00", "9:50"),
        ("B", "Boelter Hall", "M", "10:00", "10:50"),
    ), buildings)
    assert analyze(G, buildings, sessions)["M"][0].status == OK
    assert analyze(G, buildings, sessions, speed_mps=0.5)["M"][0].status == LATE


def test_accessible_schedule_uses_step_free_routes(G, buildings):
    from tests.test_router import stair_hops
    sessions = parse_schedule_rows(rows(
        ("A", "Pauley", "M", "9:00", "9:50"),
        ("B", "Kerckhoff Hall", "M", "10:00", "10:50"),
    ), buildings)
    normal = analyze(G, buildings, sessions)["M"][0]
    acc = analyze(G, buildings, sessions, accessible=True)["M"][0]
    assert stair_hops(G, acc.route.route.path) == 0
    assert acc.walk_min > normal.walk_min


def test_timing_counts_gaps_even_when_route_is_limited(G, buildings):
    # Boelter and Math Sciences both have stairs next to them; their step-free
    # route can be 0 m of path, but the timing must still include the gaps.
    sessions = parse_schedule_rows(rows(
        ("A", "Boelter Hall", "M", "9:00", "9:50"),
        ("B", "Math Sciences", "M", "10:00", "10:50"),
    ), buildings)
    t = analyze(G, buildings, sessions, accessible=True)["M"][0]
    assert t.walk_min > 0


# ---------------- CLI ----------------

def test_schedule_cli_example(capsys):
    assert schedule_cli.main(["examples/schedule.csv"]) == 0
    out = capsys.readouterr().out
    assert "TIGHT" in out and "LATE" in out
    assert "15 transitions" in out


def test_schedule_cli_bad_file(capsys, tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("course,building,days,start,end\nX,Nowhere Hall,MWF,9:00,9:50\n")
    assert schedule_cli.main([str(bad)]) == schedule_cli.EXIT_BAD_SCHEDULE
    assert "row 2" in capsys.readouterr().err
