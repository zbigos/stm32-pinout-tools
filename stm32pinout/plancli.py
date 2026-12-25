"""The plan command."""
import argparse
from pathlib import Path

from .db import Part, PartError
from .plan import gather, make, write_csv


def add_plan(parser: argparse.ArgumentParser) -> None:
    """Declare the arguments of the plan command."""
    parser.add_argument("want", nargs="*", help="uart, spi2+dma, adc:4, uart@PA9,PA10, USART1_TX@PB6, ...")
    parser.add_argument("--keep", type=Path, help="pinout CSV to check and keep as it is")
    parser.add_argument("--no-swd", action="store_true", help="don't reserve the debug pins")
    parser.add_argument("--out", type=Path, default=Path("out"))


def run_plan(data: Path, part: Part, args: argparse.Namespace) -> None:
    """Plan, print the result, write pinout.csv and draw it."""
    if not args.want and not args.keep:
        raise PartError("say what you need, or give --keep pinout.csv to check")
    plan = make(data, part, gather(args.want, args.keep, not args.no_swd))
    for pin, signal, group, _, via in sorted(plan.rows(), key=lambda r: r[2]):
        print(f"  {group:8} {signal:16} {pin:5} {via}")
    for note in plan.notes:
        print(f"note: {note}")
    write_csv(plan, args.out / "pinout.csv")
    from .cli import read_assignments                  # cli imports this module
    from .render import draw                           # matplotlib is slow to import
    draw(part, args.out / "pinout", *read_assignments(part, args.out / "pinout.csv"))
    print(f"{args.out}/pinout.csv\n{args.out}/pinout.png")
