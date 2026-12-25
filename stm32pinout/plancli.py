"""The plan command."""
import argparse
from pathlib import Path

from .db import Part, PartError, load_part
from .design import load
from .ioc import write_ioc
from .plan import gather, make, write_csv
from .query import resolve


def add_plan(parser: argparse.ArgumentParser) -> None:
    """Declare the arguments of the plan and design commands."""
    parser.add_argument("want", nargs="*", help="uart, spi2+dma, adc:4, uart@PA9,PA10, USART1_TX@PB6, ...")
    parser.add_argument("--keep", type=Path, help="pinout CSV to check and keep as it is")
    parser.add_argument("--no-swd", action="store_true", help="don't reserve the debug pins")
    parser.add_argument("--ioc", action="store_true", help="also write a STM32CubeMX project (STM32F103 only)")
    parser.add_argument("--out", type=Path, default=Path("out"))


def design_args(data: Path, args: argparse.Namespace) -> None:
    """Turn a design file into the arguments of plan."""
    design = load(args.file)
    args.title, args.want = design.name, [*design.words, *args.want]
    args.no_swd = args.no_swd or not design.swd
    args.part = design.part
    name = resolve(data, design.part)
    run_plan(data, load_part(data, name), args)


def run_plan(data: Path, part: Part, args: argparse.Namespace) -> None:
    """Plan, print the result, write pinout.csv and draw it."""
    if not args.want and not args.keep:
        raise PartError("say what you need, or give --keep pinout.csv to check")
    project = args.out / "pinout.ioc"
    if args.ioc:
        project.unlink(missing_ok=True)                 # a failed run must not leave an older project behind
    plan = make(data, part, gather(args.want, args.keep, not args.no_swd))
    for pin, signal, group, _, via in sorted(plan.rows(), key=lambda r: r[2]):
        print(f"  {group:8} {signal:16} {pin:5} {via}")
    for note in plan.notes:
        print(f"note: {note}")
    write_csv(plan, args.out / "pinout.csv")
    from .cli import read_assignments                  # cli imports this module
    from .render import draw                           # matplotlib is slow to import
    draw(part, args.out / "pinout", *read_assignments(part, args.out / "pinout.csv"),
         title=getattr(args, "title", ""))
    print(f"{args.out}/pinout.csv\n{args.out}/pinout.png")
    if args.ioc:
        for note in write_ioc(data, plan, project, args.part):
            print(f"note: {note}")
        print(project)
