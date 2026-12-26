"""Ranks routes in the order the brief gives and explains the choice in words."""


def whole_miles(miles):
    """Whole miles, except that a stretch under a mile still counts as one, never as none."""
    return max(1, round(miles)) if miles > 0 else 0


def rank_key(summary):
    """No Travel first, then the brief's order: Severe, High, average risk, time.

    Average risk is compared to one decimal place. Without that, a difference too small to
    mean anything in a forecast would always outrank hours of driving.
    """
    miles = summary["miles_by_level"]
    return (
        whole_miles(miles[4]),
        whole_miles(miles[3]),
        whole_miles(miles[2]),
        round(summary["average_risk"], 1),
        summary["hours"],
    )


def _duration(hours):
    minutes = round(hours * 60)
    h, m = divmod(minutes, 60)
    return " ".join(filter(None, [f"{h} h" if h else "", f"{m} min" if m or not h else ""]))


def recommend(routes):
    """`routes` is a list of {"id", "summary"}. Returns the recommendation block."""
    order = sorted(routes, key=lambda r: rank_key(r["summary"]))
    best = order[0]
    fastest = min(routes, key=lambda r: r["summary"]["hours"])
    safe = best["summary"]["miles_by_level"][4] == 0
    return {
        "route_id": best["id"],
        "ranking": [r["id"] for r in order],
        "travel_advised": safe,
        "reason": _reason(best, fastest, order, safe),
        "caution": _caution(best) if safe else None,
    }


def _caution(best):
    """Being the best of three does not make a route safe, so say what is left on it."""
    miles = best["summary"]["miles_by_level"]
    parts = [f"{whole_miles(miles[level])} {name}" for level, name in ((3, "Severe"), (2, "High")) if miles[level] > 0]
    if not parts:
        return None
    text = f"This route still has {' and '.join(parts)} risk miles."
    return text + " Consider another departure time." if miles[3] > 0 else text


def _reason(best, fastest, order, safe):
    mine = best["summary"]["miles_by_level"]
    if not safe:
        return (
            f"Every route meets No Travel conditions at this departure time. Route {best['id']} has the "
            f"fewest No Travel miles ({whole_miles(mine[4])}), but the trip should be delayed."
        )
    if len(order) == 1:
        return "This is the only truck route found for this trip."
    if best is fastest:
        if mine[3] == mine[2] == 0:
            return f"Route {best['id']} is the fastest option and has no High or Severe miles."
        return f"Route {best['id']} is the fastest option, and no other route is safer by the ranking rules."
    theirs = fastest["summary"]["miles_by_level"]
    extra = _duration(best["summary"]["hours"] - fastest["summary"]["hours"])
    for level, name in ((4, "No Travel"), (3, "Severe"), (2, "High risk")):
        saved = whole_miles(theirs[level]) - whole_miles(mine[level])
        if saved > 0:
            return (
                f"Route {best['id']} takes {extra} longer than Route {fastest['id']}, "
                f"but has {saved} fewer {name} {'mile' if saved == 1 else 'miles'}."
            )
    return (
        f"Route {best['id']} takes {extra} longer than Route {fastest['id']}, but its average risk is lower "
        f"({best['summary']['average_risk']:.1f} against {fastest['summary']['average_risk']:.1f})."
    )
