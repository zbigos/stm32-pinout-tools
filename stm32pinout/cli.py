"""Command line: extract, parts, info, periph, pin, plan, design, render, clock."""
import argparse
import csv
import sys
from pathlib import Path

from .clockcli import add_clock, run_clock
from .db import Part, PartError, load_part
from .cubescraper import ExtractError, extract
from .layout import LayoutError
from .plancli import add_plan, design_args, run_plan
from .query import describe_pin, info, mapping, resolve, search
from .solver import ClockError


def read_assignments(part: Part, path: Path) -> tuple[dict[str, tuple[str, str]], frozenset[str]]:
    """CSV with columns pin, signal and optionally group, locked. A pin is a position or a name such as PA9."""
    out: dict[str, tuple[str, str]] = {}
    locked = set()
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            pin = part.pin(row["pin"])
            if pin.position in out:
                raise PartError(f"{path}: pin {row['pin']} is assigned twice")
            out[pin.position] = row["signal"], row.get("group") or row["signal"].split("_")[0]
            if (row.get("locked") or "").strip().lower() in ("1", "yes", "true"):
                locked.add(pin.position)
    return out, frozenset(locked)


def _run(args: argparse.Namespace) -> None:
    """Carry out one parsed command."""
    if args.command == "extract":
        extract(args.source, args.data, print)
        print((args.data / "report.txt").read_text(encoding="utf-8"), end="")
    elif args.command == "parts":
        print("\n".join(search(args.data, args.filter)))
    elif args.command == "design":
        design_args(args.data, args)
    else:
        name = resolve(args.data, args.part)
        part = load_part(args.data, name)
        if args.command == "plan":
            run_plan(args.data, part, args)
        elif args.command == "clock":
            run_clock(part, name, args)
        elif args.command == "info":
            print(info(part))
        elif args.command == "periph":
            print(mapping(part, args.query))
        elif args.command == "pin":
            print(describe_pin(part, args.pin))
        else:
            _render(part, name, args)


def _render(part: Part, name: str, args: argparse.Namespace) -> None:
    """Draw the package and say where the files went."""
    from .render import draw                           # matplotlib is slow to import
    assignments, locked = read_assignments(part, args.pinout) if args.pinout else ({}, frozenset())
    target = args.out / name.replace("(", "_").replace(")", "")
    draw(part, target, assignments, locked)
    print(f"{target}.png\n{target}.pdf")


def main(argv: list[str] | None = None) -> int:
    """Entry point of the stm32pinout command. Returns the exit code."""
    parser = argparse.ArgumentParser(prog="stm32pinout")
    parser.add_argument("--data", type=Path, default=Path("data"), help="extracted database (default: data/)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("extract", help="copy what is needed from STM32CubeMX").add_argument("source", type=Path)
    sub.add_parser("parts", help="list parts").add_argument("filter", nargs="?", default="")
    def on_part(command: str, text: str) -> argparse.ArgumentParser:
        """A subcommand whose first argument is a part."""
        p = sub.add_parser(command, help=text)
        p.add_argument("part", help="part number (STM32F103C8T6) or ST's file name")
        return p

    add_plan(on_part("plan", "choose pins for what you need, or check a pinout"))
    design = sub.add_parser("design", help="plan a board described in a YAML or JSON file")
    design.add_argument("file", type=Path)
    add_plan(design)
    add_clock(on_part("clock", "solve and draw the clock tree"))
    on_part("info", "list a part's peripherals")
    on_part("periph", "where signals can go").add_argument("query", help="USART, USART1 or USART1_TX")
    on_part("pin", "what one pin can do").add_argument("pin", help="PA9, or a position such as 30 or C4")
    render = on_part("render", "draw a package")
    render.add_argument("--pinout", type=Path, help="CSV: pin,signal,group,locked")
    render.add_argument("--out", type=Path, default=Path("out"))
    try:
        _run(parser.parse_args(argv))
    except (ClockError, ExtractError, PartError, LayoutError, OSError, KeyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
