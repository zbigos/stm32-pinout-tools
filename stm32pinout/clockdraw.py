"""Draw a clock tree as CubeMX arranges it, the clocks in use picked out."""
import re
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.patches import FancyBboxPatch, Patch, Polygon

from .clockroute import Box, Point, Router, box, separate
from .clocktree import SOURCES, ClockTree
from .solver import State

plt.switch_backend("Agg")

COLOURS = {"HSIRC": "#1c7ed6", "HSEOSC": "#e8590c", "LSIRC": "#2f9e44", "LSEOSC": "#7048e8"}
UNITS_PER_INCH = 44.0


def megahertz(hz: float) -> str:
    """A frequency in Hz as text in MHz."""
    return f"{hz / 1e6:g} MHz" if hz >= 1e6 else f"{hz / 1e3:g} kHz"


def place(tree: ClockTree) -> dict[str, Box]:
    """Size every block and decide which way it faces."""
    consumers: dict[str, list[str]] = {name: [] for name in tree.nodes}
    for name, node in tree.nodes.items():
        for source, _ in node.inputs:
            consumers[source].append(name)
    boxes = {}
    for name, node in tree.nodes.items():
        ahead = consumers[name] or [source for source, _ in node.inputs]
        behind = all(tree.nodes[other].at[0] < node.at[0] for other in ahead)
        if not consumers[name]:
            behind = all(tree.nodes[other].at[0] > node.at[0] for other in ahead)
        mux = len(node.inputs) if node.kind == "multiplexor" else 0
        boxes[name] = box(node.at, mux, -1 if ahead and behind else 1)
    separate(boxes)
    return boxes


def draw_clock(tree: ClockTree, state: State, path: Path) -> None:
    """Write the solved tree to <path>.png and .pdf."""
    boxes = place(tree)
    wires = _wires(tree, state, boxes)
    points = [p for line, _, _ in wires for p in line]
    points += [(b.x + dx * b.w / 2, b.y + dy * b.h / 2) for b in boxes.values() for dx in (-1, 1) for dy in (-1, 1)]
    left, right = min(x for x, _ in points) - 8, max(x for x, _ in points) + 8
    top, bottom = min(y for _, y in points) - 8, max(y for _, y in points) + 8
    fig, ax = plt.subplots(figsize=((right - left) / UNITS_PER_INCH, (bottom - top) / UNITS_PER_INCH + 0.5))
    ax.set(xlim=(left, right), ylim=(bottom, top), aspect="equal")
    ax.axis("off")
    ax.set_title(f"{tree.part.name} clock tree", fontsize=14)
    for line, colour, live in wires:
        ax.plot([x for x, _ in line], [y for _, y in line], color=colour, lw=1.6 if live else 0.8,
                zorder=2 if live else 1, solid_capstyle="butt")
    for name, node in tree.nodes.items():
        b = boxes[name]
        live = name in state.freq
        colour = COLOURS.get(_origin(state, name), "#495057") if live else "#adb5bd"
        x0, x1, y0, y1 = b.x - b.w / 2, b.x + b.w / 2, b.y - b.h / 2, b.y + b.h / 2
        shape: Patch
        if node.kind == "multiplexor":                  # a trapezoid, narrowing towards its output
            back, front = (x0, x1) if b.face > 0 else (x1, x0)
            shape = Polygon([(back, y0), (front, y0 + 8), (front, y1 - 8), (back, y1)])
        else:
            style = f"round,pad=0,rounding_size={b.h / 2}" if node.kind in SOURCES else "square,pad=0"
            shape = FancyBboxPatch((x0, y0), b.w, b.h, boxstyle=style)
        shape.set(facecolor="white", edgecolor=colour, linewidth=1.8 if live else 0.8, zorder=3)
        ax.add_patch(shape)
        label = _label(tree, state, name)
        if node.kind == "multiplexor":                  # narrow: break the name before its last word
            label = re.sub(r"(?<=[a-z0-9])(?=Source|Clk|Mult|Src)", "\n", label)
        ax.text(b.x, b.y, label, ha="center", va="center", zorder=4,
                fontsize=4.6 if node.kind == "multiplexor" else 6.0, color="#212529" if live else "#868e96")
    path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in (".png", ".pdf"):
        fig.savefig(path.with_suffix(suffix), dpi=180, bbox_inches="tight")
    plt.close(fig)


def _wires(tree: ClockTree, state: State, boxes: dict[str, Box]) -> list[tuple[list[Point], str, bool]]:
    """Every connection as (points, colour, in use). Those in use are routed first and get the straight runs."""
    router = Router(boxes)
    edges = []
    for name, node in tree.nodes.items():
        mux = node.kind == "multiplexor"
        for i, (source, _) in enumerate(node.inputs):
            edges.append((source, name, i if mux else 0, len(node.inputs) if mux else 1))
    edges.sort(key=lambda e: (state.source.get(e[1]) != e[0],
                              abs(boxes[e[0]].x - boxes[e[1]].x) + abs(boxes[e[0]].y - boxes[e[1]].y)))
    out = []
    for source, name, index, count in edges:
        live = state.source.get(name) == source
        colour = COLOURS.get(_origin(state, source), "#495057") if live else "#ced4da"
        out.append((router.route(source, name, index, count), colour, live))
    return out


def _label(tree: ClockTree, state: State, name: str) -> str:
    """Text inside a block."""
    node = tree.nodes[name]
    lines = [name]
    setting = state.choice.get(node.param)
    if name in state.freq:
        if node.kind in ("devisor", "multiplicator") and setting:
            factor = next((c for v, c in tree.param(node.param, state.choice, frozenset()).values
                           if v == setting), setting)
            lines.append(("/" if node.kind == "devisor" else "x") + f"{factor}  →  {megahertz(state.freq[name])}")
        else:
            lines.append(megahertz(state.freq[name]))
    return "\n".join(lines)


def _origin(state: State, name: str) -> str:
    """The oscillator a block's clock comes from."""
    while name in state.source:
        name = state.source[name]
    return name
