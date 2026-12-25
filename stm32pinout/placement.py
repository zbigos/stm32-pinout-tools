"""Preferences about where on the package a request should land."""
from .db import Part
from .layout import Spot, layout

SIDES = ("left", "right", "top", "bottom")


def _spots(part: Part) -> dict[int, Spot]:
    """Where each pin of the part is drawn, by its index."""
    index = {id(pin): i for i, pin in enumerate(part.pins)}
    return {index[id(pin)]: spot for spot in layout(part).spots for pin in spot.pins}


def distances(part: Part, side: str) -> dict[int, float]:
    """How far each pin is from the middle of a side: smaller is better, everything on the side comes first."""
    spots = _spots(part)
    xs, ys = [s.x for s in spots.values()], [s.y for s in spots.values()]
    x, y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    out = {}
    for i, s in spots.items():
        depth = {"left": s.x - min(xs), "right": max(xs) - s.x, "top": s.y - min(ys), "bottom": max(ys) - s.y}[side]
        along = abs(s.y - y) if side in ("left", "right") else abs(s.x - x)
        out[i] = 2 * depth + along          # depth counts double, so a ball grid fills from the edge inwards
    return out


def spread(part: Part, pins: list[int]) -> float:
    """How scattered some pins are: the shortest arc of a perimeter holding them, or a grid's bounding box."""
    spots = _spots(part)
    used = [spots[i] for i in pins]
    if not used:
        return 0
    if not all(s.side in SIDES for s in used):                              # balls
        return (max(s.x for s in used) - min(s.x for s in used)
                + max(s.y for s in used) - min(s.y for s in used))
    count = max(int(p.position) for p in part.pins)
    at = sorted(int(part.pins[i].position) for i in pins)
    return count - max((b - a) % count or count for a, b in zip(at, at[1:] + at[:1]))
