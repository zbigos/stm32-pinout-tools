"""Where each pin sits in the top view."""
import re
from dataclasses import dataclass

from .db import Part, Pin

TWO_SIDED = ("TSSOP", "SO")


class LayoutError(Exception):
    """A package this code cannot draw."""


@dataclass
class Spot:
    """Where one pin is drawn."""
    x: float
    y: float                              # grows downwards
    pins: list[Pin]                       # bonded pins can share one position
    side: str = ""                        # left, bottom, right, top; empty on a grid


@dataclass
class Layout:
    """Positions of all pins of a package."""
    spots: list[Spot]
    cols: int
    rows: int
    row_names: list[str]                  # empty for perimeter packages


def layout(part: Part) -> Layout:
    """Perimeter or grid positions, depending on the package."""
    by_position: dict[str, list[Pin]] = {}
    for pin in part.pins:
        by_position.setdefault(pin.position, []).append(pin)
    if all(p.isdigit() for p in by_position):
        return _perimeter(part.package, by_position)
    return _grid(part.package, by_position)


def _row_key(name: str) -> tuple[int, str]:
    """Order ball row letters A..Z, AA.."""
    return len(name), name                # A..Z before AA


def _grid(package: str, by_position: dict[str, list[Pin]]) -> Layout:
    """Positions for ball and module packages."""
    cells = {}
    for position, pins in by_position.items():
        match = re.fullmatch(r"([A-Z]+)(\d+)", position)
        if not match:
            raise LayoutError(f"{package}: position {position!r} is not a grid ball")
        cells[match[1], int(match[2])] = pins
    rows = sorted({r for r, _ in cells}, key=_row_key)
    spots = [Spot(col, rows.index(row) + 1, pins) for (row, col), pins in cells.items()]
    return Layout(spots, max(col for _, col in cells), len(rows), rows)


def _perimeter(package: str, by_position: dict[str, list[Pin]]) -> Layout:
    """Pin 1 top left, numbering anticlockwise. A position past the last pin is the exposed pad."""
    match = re.search(r"(\d+)", package)
    if not match:
        raise LayoutError(f"{package}: cannot tell the pin count")
    count = int(match[1])
    sides = 2 if package.startswith(TWO_SIDED) else 4
    if count % sides:
        raise LayoutError(f"{package}: {count} pins do not divide over {sides} sides")
    per_side = count // sides
    end = per_side + 3                    # one empty step at each corner keeps the pin numbers apart
    width = end - 1 if sides == 4 else max(4, per_side // 2)
    spots = []
    for position, pins in by_position.items():
        side, i = divmod(int(position) - 1, per_side)
        i += 2
        if int(position) > count:
            spots.append(Spot((width + 1) / 2, end / 2, pins, "pad"))
        elif sides == 2:
            spots.append(Spot(0, i, pins, "left") if side == 0 else Spot(width + 1, end - i, pins, "right"))
        else:
            x, y, name = [(0, i, "left"), (i, end, "bottom"), (end, end - i, "right"), (end - i, 0, "top")][side]
            spots.append(Spot(x, y, pins, name))
    return Layout(spots, width, end - 1, [])
