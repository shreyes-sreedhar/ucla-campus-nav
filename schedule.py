"""Command-line schedule checker: flag tight walks between back-to-back classes.

    python schedule.py examples/schedule.csv
    python schedule.py examples/schedule.csv --accessible --speed-mph 2.5

CSV columns: course, building, days, start, end
    days: letters MTWRF (R = Thursday; "TTh" and "Tu/Th" also work)
    times: 13:50 or 1:50pm
"""

import argparse
import sys
from pathlib import Path

from campus_nav.astar import WALKING_SPEED_MPS
from campus_nav.buildings import load_buildings
from campus_nav.graph import load_graph
from campus_nav.schedule import (CONFLICT, DAY_NAMES, DEFAULT_BUFFER_MIN, LATE, TIGHT,
                                 ScheduleError, analyze, format_time, load_schedule, summarize)
from campus_nav.units import format_distance, m_to_mi

EXIT_BAD_SCHEDULE = 1
MPH_TO_MPS = 1609.344 / 3600

LABEL = {"OK": "ok", TIGHT: "TIGHT", LATE: "LATE", CONFLICT: "CONFLICT"}


def describe(t, units: str) -> str:
    if t.status == CONFLICT:
        return f"CONFLICT: these classes overlap by {-t.gap_min:.0f} min"
    if t.route is None:
        return f"same building, {t.gap_min:.0f} min break"
    walk = f"{format_distance(t.route.door_to_door_m, units)}, {t.walk_min:.0f} min walk, {t.gap_min:.0f} min gap"
    if t.status == LATE:
        return f"{walk}  -> LATE by ~{-t.spare_min:.0f} min"
    if t.status == TIGHT:
        return f"{walk}  -> TIGHT ({t.spare_min:.0f} min to spare)"
    return f"{walk}  -> ok ({t.spare_min:.0f} min to spare)"


def format_report(analysis, accessible: bool, units: str) -> str:
    lines = []
    mode = "step-free routes" if accessible else "walking routes"
    for day, transitions in analysis.items():
        lines.append(f"{DAY_NAMES[day]}  ({mode})")
        for i, t in enumerate(transitions):
            if i == 0:
                b = t.before
                lines.append(f"  {format_time(b.start):>7}-{format_time(b.end):<7} {b.course:<12} {b.building.name}")
            lines.append(f"  {'':16} | {describe(t, units)}")
            if t.route is not None and accessible:
                for limited, b in ((t.route.origin_limited, t.before.building),
                                   (t.route.destination_limited, t.after.building)):
                    if limited:
                        lines.append(f"  {'':16} | note: the path next to {b.name} has stairs; "
                                     f"time includes reaching the nearest step-free point")
            a = t.after
            lines.append(f"  {format_time(a.start):>7}-{format_time(a.end):<7} {a.course:<12} {a.building.name}")
        lines.append("")

    counts = summarize(analysis)
    flagged = counts[TIGHT] + counts[LATE] + counts[CONFLICT]
    lines.append(f"{sum(counts.values())} transitions: {counts['OK']} ok, {counts[TIGHT]} tight, "
                 f"{counts[LATE]} late, {counts[CONFLICT]} conflicts")
    if flagged and not accessible:
        lines.append("Tip: add --accessible to check step-free routes.")
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Flag tight walks between back-to-back UCLA classes.")
    p.add_argument("schedule", type=Path, help="CSV: course,building,days,start,end")
    p.add_argument("--accessible", action="store_true", help="use step-free routes (never stairs)")
    p.add_argument("--metric", action="store_true", help="meters instead of feet/miles")
    p.add_argument("--speed-mph", type=float, default=round(WALKING_SPEED_MPS / MPH_TO_MPS, 1),
                   help="walking or rolling speed in mph (default 3.1)")
    p.add_argument("--buffer", type=float, default=DEFAULT_BUFFER_MIN,
                   help="minutes to pack up and find the room (default 2)")
    args = p.parse_args(argv)
    if args.speed_mph <= 0:
        p.error("--speed-mph must be positive")

    G, buildings = load_graph(), load_buildings()
    try:
        sessions = load_schedule(args.schedule, buildings)
    except (ScheduleError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return EXIT_BAD_SCHEDULE

    analysis = analyze(G, buildings, sessions, accessible=args.accessible,
                       speed_mps=args.speed_mph * MPH_TO_MPS, buffer_min=args.buffer)
    print(format_report(analysis, args.accessible, "metric" if args.metric else "imperial"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
