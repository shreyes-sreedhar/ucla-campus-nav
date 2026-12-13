"""Command-line interface for UCLA walking routes.

    python route.py "Royce Hall" "Boelter Hall"
    python route.py "Royce Hall" "Boelter Hall" --accessible
    python route.py royce boelter --metric
    python route.py --stats

This file only parses arguments and formats output. All routing logic lives
in the campus_nav package, so tests (and the Phase 3 web API) can call it
directly without going through the command line.
"""

import argparse
import sys

from campus_nav.astar import NoRouteError
from campus_nav.buildings import BuildingNotFound, load_buildings
from campus_nav.graph import graph_stats, load_graph
from campus_nav.router import RouteResult, is_steps, plan_route
from campus_nav.units import format_distance, format_minutes

# Exit codes, so scripts can tell failures apart (0 = success).
EXIT_NOT_FOUND = 1
EXIT_NO_ROUTE = 3


def chosen_edge(G, u, v, accessible: bool) -> dict:
    """The edge A* actually used between u and v (cheapest allowed parallel edge)."""
    options = [d for d in G[u][v].values() if not (accessible and is_steps(d))]
    return min(options, key=lambda d: d["length"])


def describe_path(G, result: RouteResult) -> tuple[list[str], int]:
    """Named walkways along the route (in order), and number of staircases."""
    names, staircases, on_stairs = [], 0, False
    path = result.route.path
    for u, v in zip(path, path[1:]):
        d = chosen_edge(G, u, v, result.accessible)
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


def format_result(G, result: RouteResult, units: str, compare: RouteResult | None = None) -> str:
    o, d = result.origin.name, result.destination.name
    mode = "step-free route" if result.accessible else "walking route"
    lines = [f"{o} -> {d}  ({mode})", ""]
    to_point = " (to the step-free point, see note)" if (result.origin_limited or result.destination_limited) else ""
    lines.append(f"  Distance:   {format_distance(result.total_m, units)}{to_point}")
    lines.append(f"  Walk time:  about {format_minutes(result.time_min)}")

    names, staircases = describe_path(G, result)
    if names:
        lines.append(f"  Via:        {', '.join(names[:5])}")
    if not result.accessible:
        if staircases:
            s = "staircase" if staircases == 1 else "staircases"
            lines.append(f"  Stairs:     {staircases} {s} (use --accessible for a step-free route)")
        else:
            lines.append("  Stairs:     none")
    else:
        lines.append("  Stairs:     none (step-free)")
        if compare is not None and not (result.origin_limited or result.destination_limited):
            extra = result.total_m - compare.total_m
            if extra > 1:
                lines.append(f"              {format_distance(extra, units)} longer than the route with stairs")

    # Tell the user plainly when a step-free route can't reach the building itself.
    if result.origin_limited:
        lines += ["",
                  f"  Note: the path next to {o} has stairs. This route starts at a",
                  f"  step-free point {format_distance(result.origin_snap_m, units)} from the building."]
    if result.destination_limited:
        lines += ["",
                  f"  Note: the path next to {d} has stairs. This route ends at a",
                  f"  step-free point {format_distance(result.destination_snap_m, units)} from the building.",
                  "  Look for the building's accessible entrance from there."]
    if result.accessible:
        lines += ["",
                  "  Step-free routing uses OpenStreetMap data, which may miss slopes, curbs",
                  "  and elevators. See ACCESSIBILITY.md."]
    return "\n".join(lines)


def format_stats(G, buildings) -> str:
    s = graph_stats(G)
    return "\n".join([
        "UCLA walking graph (OpenStreetMap)",
        f"  Nodes (intersections / endpoints): {s['nodes']:,}",
        f"  Path segments:                     {s['path_segments']:,}",
        f"  Total path length:                 {s['total_path_km']} km",
        f"  Staircase segments:                {s['steps_directed_edges'] // 2:,}",
        f"  Named buildings:                   {len(buildings):,}",
    ])


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Shortest walking route between two UCLA buildings.",
        epilog='Example: python route.py "Royce Hall" "Boelter Hall" --accessible',
    )
    p.add_argument("origin", nargs="?", help='starting building, e.g. "Royce Hall"')
    p.add_argument("destination", nargs="?", help='destination building, e.g. "Boelter"')
    p.add_argument("--accessible", action="store_true",
                   help="step-free route: never uses stairs")
    p.add_argument("--metric", action="store_true",
                   help="show meters/kilometers instead of feet/miles")
    p.add_argument("--stats", action="store_true",
                   help="print graph and building counts, then exit")
    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    units = "metric" if args.metric else "imperial"

    G, buildings = load_graph(), load_buildings()

    if args.stats:
        print(format_stats(G, buildings))
        return 0
    if not (args.origin and args.destination):
        parser.error("give an origin and a destination building (or --stats)")

    try:
        result = plan_route(G, buildings, args.origin, args.destination, accessible=args.accessible)
        # In accessible mode, also compute the regular route to show the detour.
        compare = (plan_route(G, buildings, args.origin, args.destination)
                   if args.accessible else None)
    except BuildingNotFound as e:
        print(f"Error: {e}", file=sys.stderr)
        return EXIT_NOT_FOUND
    except NoRouteError as e:
        print(f"Error: {e}", file=sys.stderr)
        return EXIT_NO_ROUTE

    print(format_result(G, result, units, compare))
    return 0


if __name__ == "__main__":
    sys.exit(main())
