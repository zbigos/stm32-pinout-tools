"""The clock command."""
import argparse
from pathlib import Path

from .clocktree import load_clock_tree
from .db import Part
from .solver import ALIASES, SEMAPHORES, ClockError, Solver


def add_clock(parser: argparse.ArgumentParser) -> None:
    """Declare the arguments of the clock command."""
    parser.add_argument("--hse", type=float, help="crystal or clock on OSC_IN, MHz")
    parser.add_argument("--lse", action="store_true", help="a 32.768 kHz crystal is fitted")
    parser.add_argument("--use", nargs="+", default=[], choices=list(SEMAPHORES), help="clocks that must be legal")
    parser.add_argument("--want", nargs="+", default=[], metavar="NAME=MHZ",
                        help=f"targets, e.g. sysclk=72 adc=12. Names: {', '.join(ALIASES)}")
    parser.add_argument("--out", type=Path, default=Path("out"))


def run_clock(part: Part, name: str, args: argparse.Namespace) -> None:
    """Solve the tree for the targets, print the settings and draw it."""
    from .clockdraw import draw_clock, megahertz       # matplotlib is slow to import
    crystals = {"HSE": args.hse * 1e6} if args.hse else {}
    if args.lse:
        crystals["LSE"] = 32768.0
    targets = {}
    for item in args.want:
        key, _, value = item.partition("=")
        try:
            targets[key] = float(value) * 1e6
        except ValueError:
            raise ClockError(f"--want takes name=MHz, not {item!r}") from None
    tree = load_clock_tree(args.data, part)
    if args.hse:
        limits = tree.param("HSE_VALUE", {}, frozenset()).attrs
        low, high = float(limits.get("Min", 0)), float(limits.get("Max", 1e12))
        if not low <= args.hse * 1e6 <= high:
            raise ClockError(f"HSE must be {megahertz(low)} to {megahertz(high)}")
    solver = Solver(tree, crystals, args.use)
    state = solver.solve(targets)
    print("settings:")
    for param, setting in state.choice.items():
        print(f"  {param:28} {setting}")
    print("clocks:")
    for alias in ALIASES:
        for node in solver.find(alias):
            if node in state.freq:
                print(f"  {alias:8} {megahertz(state.freq[node])}")
    target = args.out / (name.replace("(", "_").replace(")", "") + "_clock")
    draw_clock(tree, state, target)
    print(f"{target}.png\n{target}.pdf")
