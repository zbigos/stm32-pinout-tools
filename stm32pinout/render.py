"""Draw the pin map: top view, one marker per pin or ball, coloured by the signal group assigned to it."""
from itertools import cycle
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Rectangle
from matplotlib.path import Path as Outline

from .db import Part
from .layout import Layout, Spot, layout
from .packages import ball_ratio

plt.switch_backend("Agg")                 # files only, no display needed

PALETTE = ["#1c7ed6", "#2f9e44", "#7048e8", "#d6336c", "#0c8599", "#a16207", "#4dabf7", "#74b816", "#c2255c",
           "#e67700", "#087f5b", "#862e9c", "#20c997", "#1e3a8a", "#f783ac", "#854d0e", "#65a30d", "#0ea5e9",
           "#7f1d1d", "#c084fc", "#14532d", "#f59e0b", "#0f766e", "#db2777", "#a3a830"]
# Pins without a signal: (legend label, scatter arguments)
UNUSED: dict[str, tuple[str, dict[str, Any]]] = {
    "io": ("free I/O", dict(s=60, c="white", edgecolors="#555555", marker="o")),
    "pwr": ("power", dict(s=34, c="#e03131", marker="o")),
    "gnd": ("GND", dict(s=30, c="#6c757d", marker="o")),
    "boot": ("boot / reset", dict(s=60, c="#ae3ec9", marker="P")),
    "other": ("NC / other", dict(s=40, c="#adb5bd", marker="X")),
}

LEAD, WIDTH = 0.8, 0.6                    # perimeter pin, in pin pitches

def _padlock() -> Outline:
    """A marker: a square body with a shackle over it."""
    body = [(-0.7, -1.0), (0.7, -1.0), (0.7, 0.1), (-0.7, 0.1), (-0.7, -1.0)]
    shackle = [(-0.5, 0.1), (-0.5, 0.55), (-0.3, 0.95), (0.3, 0.95), (0.5, 0.55), (0.5, 0.1),
               (0.28, 0.1), (0.28, 0.5), (0.16, 0.72), (-0.16, 0.72), (-0.28, 0.5), (-0.28, 0.1), (-0.5, 0.1)]
    codes: list[Any] = []
    for part in (body, shackle):
        codes += [Outline.MOVETO] + [Outline.LINETO] * (len(part) - 2) + [Outline.CLOSEPOLY]
    return Outline(body + shackle, codes)


PADLOCK = _padlock()
LOCK_LOOK: dict[str, Any] = dict(marker=PADLOCK, c="white", edgecolors="black", linewidths=0.5)
Assignments = dict[str, tuple[str, str]]  # pin position -> (signal, group)


def kind(spot: Spot) -> str:
    """Colour class of a pin."""
    pin = spot.pins[0]
    if pin.type in ("Boot", "Reset"):
        return "boot"
    if pin.name.startswith("VSS"):
        return "gnd"
    if pin.type == "Power" or pin.name.startswith(("VREF", "VDD", "VCAP")):
        return "pwr"
    return "io" if pin.type in ("I/O", "MonoIO") else "other"


def draw(part: Part, path: Path, assignments: Assignments | None = None,
         locked: frozenset[str] = frozenset(), title: str = "") -> None:
    """Write path.png and path.pdf."""
    assignments = assignments or {}
    plan = layout(part)
    groups = dict.fromkeys(group for _, group in assignments.values())
    colours = dict(zip(groups, cycle(PALETTE)))
    grid = bool(plan.row_names)
    scale = 0.95 if grid else 0.27
    margin = 0.8 if grid else 9.0         # perimeter packages carry their names outside
    width, height = plan.cols + 1 + 2 * margin, plan.rows + 1 + 2 * margin
    fig, ax = plt.subplots(figsize=(width * scale + 1, height * scale + 1))
    ax.set(xlim=(-margin, plan.cols + 1 + margin), ylim=(plan.rows + 1 + margin, -margin), aspect="equal")
    heading = f"{title}\n" if title else ""
    ratio, measured = ball_ratio(part.package)
    note = ", ball size approximate" if grid and not measured else ""
    ax.set_title(f"{heading}{part.name}\n{part.package}, top view{note}", fontsize=11)
    if grid:
        _grid_axes(ax, plan)
    else:
        ax.axis("off")
        ax.add_patch(Rectangle((0.4, 0.4), plan.cols + 0.2, plan.rows + 0.2, fc="#f1f3f5", ec="#868e96"))
        ax.scatter(1, 1, s=25, c="#212529")               # pin 1 dot
    for spot in plan.spots:
        assigned = assignments.get(spot.pins[0].position)
        look = (dict(s=90, c=colours[assigned[1]], edgecolors="black", linewidths=0.4) if assigned
                else UNUSED[kind(spot)][1])
        if grid:
            _ball(ax, spot, ratio, look)
        elif spot.side == "pad":
            ax.scatter(spot.x, spot.y, zorder=3, **look)
        else:
            _lead(ax, spot, look)
        _name(ax, spot, assigned, colours, ratio / 2)
        if spot.pins[0].position in locked:
            ax.scatter(spot.x, spot.y, s=55 if grid else 70, zorder=4, **LOCK_LOOK)
    _legend(ax, plan, colours, bool(locked))
    path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in (".png", ".pdf"):
        fig.savefig(path.with_suffix(suffix), dpi=130, bbox_inches="tight")
    plt.close(fig)


def _lead(ax: Axes, spot: Spot, look: dict[str, Any]) -> None:
    """A rectangular pin lying against the package body, long side pointing away from it."""
    w, h = (LEAD, WIDTH) if spot.side in ("left", "right") else (WIDTH, LEAD)
    ax.add_patch(Rectangle((spot.x - w / 2, spot.y - h / 2), w, h, fc=look["c"],
                           ec=look.get("edgecolors", look["c"]), lw=0.8, zorder=3))


def _wrap(signal: str, width: int = 13) -> str:
    """Break a long signal name at an underscore so neighbouring balls' labels stay apart."""
    if len(signal) <= width or "_" not in signal:
        return signal
    cut = min((i for i, c in enumerate(signal) if c == "_"), key=lambda i: abs(i - len(signal) / 2))
    return f"{signal[:cut]}\n{signal[cut:]}"


def _ball(ax: Axes, spot: Spot, ratio: float, look: dict[str, Any]) -> None:
    """A ball to scale: the grid step is one pitch."""
    ax.add_patch(Circle((spot.x, spot.y), ratio / 2, fc=look["c"], ec=look.get("edgecolors", look["c"]), lw=0.8,
                        zorder=3))


def _grid_axes(ax: Axes, plan: Layout) -> None:
    """Label rows and columns of a ball map."""
    ax.set_xticks(range(1, plan.cols + 1))
    ax.set_yticks(range(1, plan.rows + 1))
    ax.set_yticklabels(plan.row_names)
    ax.tick_params(labelsize=8)
    ax.grid(alpha=0.15)


def _name(ax: Axes, spot: Spot, assigned: tuple[str, str] | None, colours: dict[str, str],
          radius: float) -> None:
    """Text shown for a pin."""
    name = "/".join(p.name for p in spot.pins)
    colour = colours[assigned[1]] if assigned else "#212529"
    weight = "bold" if assigned else "normal"
    if not spot.side:                                     # grid: name under the ball, signal under that
        short = (spot.pins[0].port or name.split("-")[0])[:7]
        text = f"{short}\n{_wrap(assigned[0])}" if assigned else short
        ax.text(spot.x, spot.y + radius + 0.03, text, fontsize=5.5, ha="center", va="top", color=colour, weight=weight)
        return
    if spot.side == "pad":
        ax.text(spot.x, spot.y + 0.6, f"pad: {name}", fontsize=7, ha="center")
        return
    text = f"{assigned[0]}  {name}" if assigned else name
    if spot.side in ("right", "bottom") and assigned:
        text = f"{name}  {assigned[0]}"
    dx, dy, ha, va, angle = {"left": (-1, 0, "right", "center", 0), "right": (1, 0, "left", "center", 0),
                             "top": (0, -1, "center", "bottom", 90),
                             "bottom": (0, 1, "center", "top", 90)}[spot.side]
    ax.text(spot.x + 0.6 * dx, spot.y + 0.6 * dy, text, fontsize=7, ha=ha, va=va, rotation=angle, color=colour, weight=weight)
    ax.text(spot.x - 0.75 * dx, spot.y - 0.75 * dy, spot.pins[0].position, fontsize=5, ha="center", va="center",
            color="#868e96")


def _legend(ax: Axes, plan: Layout, colours: dict[str, str], locks: bool) -> None:
    """Explain the colours and the padlock."""
    shape = None if plan.row_names else "s"              # squares stand for the rectangular pins
    handles = [Line2D([], [], ls="", marker=shape or "o", color=colour, label=group) for group, colour in colours.items()]
    for key in UNUSED:
        if any(kind(s) == key for s in plan.spots):
            label, look = UNUSED[key]
            handles.append(Line2D([], [], ls="", marker=shape or look["marker"], markerfacecolor=look["c"],
                                  markeredgecolor=look.get("edgecolors", look["c"]), label=label))
    if locks:
        handles.append(Line2D([], [], ls="", marker=PADLOCK, markersize=9, markerfacecolor="white",
                              markeredgecolor="black", markeredgewidth=0.6, label="locked"))
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.03), ncol=4, frameon=False, fontsize=8)
