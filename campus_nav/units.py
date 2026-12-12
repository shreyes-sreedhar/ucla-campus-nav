"""Unit conversion and display formatting.

All internal math is in meters (OpenStreetMap lengths and haversine are
metric). Convert only at the edge, when showing a number to a person.
"""

METERS_PER_FOOT = 0.3048      # exact, by international definition (1959)
FEET_PER_YARD = 3
FEET_PER_MILE = 5280

UNITS = ("imperial", "metric")


def m_to_ft(m: float) -> float:
    return m / METERS_PER_FOOT


def m_to_yd(m: float) -> float:
    return m_to_ft(m) / FEET_PER_YARD


def m_to_mi(m: float) -> float:
    return m_to_ft(m) / FEET_PER_MILE


def ft_to_m(ft: float) -> float:
    return ft * METERS_PER_FOOT


def format_distance(m: float, units: str = "imperial") -> str:
    """Human-friendly distance, like a phone map app.

    imperial:  under 0.1 mi -> "450 ft (150 yd)",  else "0.32 mi (1,690 ft)"
    metric:    under 1 km   -> "420 m",            else "1.25 km"
    """
    if units == "metric":
        return f"{m:,.0f} m" if m < 1000 else f"{m / 1000:.2f} km"
    if units != "imperial":
        raise ValueError(f"units must be one of {UNITS}, got {units!r}")
    ft = m_to_ft(m)
    if ft < 0.1 * FEET_PER_MILE:  # 528 ft
        return f"{ft:,.0f} ft ({m_to_yd(m):,.0f} yd)"
    return f"{m_to_mi(m):.2f} mi ({ft:,.0f} ft)"


def format_minutes(minutes: float) -> str:
    if minutes < 1:
        return "under 1 min"
    return f"{round(minutes)} min"
