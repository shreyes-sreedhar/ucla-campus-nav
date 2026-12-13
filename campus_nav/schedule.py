"""Schedule-aware routing: flag class transitions you can't comfortably make.

A schedule is a list of class sessions (course, building, days, start, end).
For each day, consecutive classes become a Transition: we route between the
two buildings with plan_route and compare the walk to the gap between them.

    status   meaning
    ------   -----------------------------------------------------------
    OK       walk + buffer fits in the gap
    TIGHT    the walk fits, but with less than `buffer` minutes to spare
    LATE     the walk alone is longer than the gap
    CONFLICT the classes overlap in time
"""

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

from campus_nav.astar import WALKING_SPEED_MPS
from campus_nav.buildings import Building, BuildingNotFound, resolve
from campus_nav.router import RouteResult, plan_route

DAY_ORDER = "MTWRF"
DAY_NAMES = {"M": "Monday", "T": "Tuesday", "W": "Wednesday", "R": "Thursday", "F": "Friday"}

# Minutes to pack up, get out of the building, and find the next room.
DEFAULT_BUFFER_MIN = 2.0

OK, TIGHT, LATE, CONFLICT = "OK", "TIGHT", "LATE", "CONFLICT"


class ScheduleError(ValueError):
    """A schedule row can't be parsed or its building can't be found."""


@dataclass(frozen=True)
class ClassSession:
    course: str
    building: Building
    days: frozenset          # subset of "MTWRF"
    start: int               # minutes after midnight
    end: int


@dataclass
class Transition:
    day: str                 # "M", "T", ...
    before: ClassSession
    after: ClassSession
    gap_min: float           # minutes between end of `before` and start of `after`
    status: str
    walk_min: float = 0.0
    route: RouteResult | None = None   # None for same building or conflict

    @property
    def spare_min(self) -> float:
        return self.gap_min - self.walk_min


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------

_TIME = re.compile(r"^\s*(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)?\s*$", re.IGNORECASE)


def parse_time(s: str) -> int:
    """'9:00', '09:00', '13:50', '1:50pm', '2 PM' -> minutes after midnight."""
    m = _TIME.match(s)
    if not m:
        raise ScheduleError(f"can't read time {s!r} (use 13:50 or 1:50pm)")
    hour, minute, ampm = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ampm:
        if not 1 <= hour <= 12:
            raise ScheduleError(f"bad 12-hour time {s!r}")
        hour = hour % 12 + (12 if ampm.lower().startswith("p") else 0)
    if hour > 23 or minute > 59:
        raise ScheduleError(f"bad time {s!r}")
    return hour * 60 + minute


def parse_days(s: str) -> frozenset:
    """'MWF', 'TR', 'TTh', 'Tu/Th', 'M W' -> frozenset of day letters (R = Thursday)."""
    t = re.sub(r"[\s,/]+", "", s)
    t = re.sub(r"th", "R", t, flags=re.IGNORECASE)   # Th -> R (before T handling)
    t = re.sub(r"tu", "T", t, flags=re.IGNORECASE)   # Tu -> T
    days = set(t.upper())
    if not days or not days <= set(DAY_ORDER):
        raise ScheduleError(f"can't read days {s!r} (use letters MTWRF, R = Thursday)")
    return frozenset(days)


def format_time(minutes: int) -> str:
    """Minutes after midnight -> '1:50pm'."""
    h, m = divmod(minutes, 60)
    suffix = "am" if h < 12 else "pm"
    return f"{(h - 1) % 12 + 1}:{m:02d}{suffix}"


def load_schedule(path: Path, buildings: list[Building]) -> list[ClassSession]:
    """Read a CSV with columns: course, building, days, start, end."""
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    return parse_schedule_rows(rows, buildings)


def parse_schedule_rows(rows: list[dict], buildings: list[Building]) -> list[ClassSession]:
    sessions = []
    for i, row in enumerate(rows, start=2):   # row 1 is the CSV header
        where = f"row {i} ({row.get('course', '?')})"
        try:
            missing = [k for k in ("course", "building", "days", "start", "end") if not row.get(k)]
            if missing:
                raise ScheduleError(f"missing {', '.join(missing)}")
            start, end = parse_time(row["start"]), parse_time(row["end"])
            if end <= start:
                raise ScheduleError("end time must be after start time")
            sessions.append(ClassSession(
                course=row["course"].strip(),
                building=resolve(row["building"], buildings),
                days=parse_days(row["days"]),
                start=start,
                end=end,
            ))
        except (ScheduleError, BuildingNotFound) as e:
            raise ScheduleError(f"{where}: {e}") from None
    return sessions


# --------------------------------------------------------------------------
# Analysis
# --------------------------------------------------------------------------

def analyze(G, buildings, sessions: list[ClassSession], accessible: bool = False,
            speed_mps: float = WALKING_SPEED_MPS,
            buffer_min: float = DEFAULT_BUFFER_MIN) -> dict[str, list[Transition]]:
    """Check every back-to-back pair of classes on each day.

    Returns {day letter: [Transition, ...]} for days with 2+ classes.
    Routes are cached, so a pair of buildings repeated on MWF is routed once.
    """
    cache: dict[tuple, RouteResult] = {}
    out = {}
    for day in DAY_ORDER:
        today = sorted((s for s in sessions if day in s.days), key=lambda s: s.start)
        transitions = []
        for before, after in zip(today, today[1:]):
            gap = after.start - before.end
            if gap < 0:
                transitions.append(Transition(day, before, after, gap, CONFLICT))
                continue
            if before.building == after.building:
                transitions.append(Transition(day, before, after, gap, OK))
                continue

            key = (before.building.name, after.building.name, accessible)
            if key not in cache:
                cache[key] = plan_route(G, buildings, key[0], key[1], accessible=accessible)
            result = cache[key]
            walk = result.door_to_door_m / speed_mps / 60

            if walk > gap:
                status = LATE
            elif walk + buffer_min > gap:
                status = TIGHT
            else:
                status = OK
            transitions.append(Transition(day, before, after, gap, status, walk, result))
        if transitions:
            out[day] = transitions
    return out


def summarize(analysis: dict[str, list[Transition]]) -> dict[str, int]:
    counts = {OK: 0, TIGHT: 0, LATE: 0, CONFLICT: 0}
    for transitions in analysis.values():
        for t in transitions:
            counts[t.status] += 1
    return counts
