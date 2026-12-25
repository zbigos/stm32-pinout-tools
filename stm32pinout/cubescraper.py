"""Convert what the tools need from an STM32CubeMX database into one compact file, and account for the rest.

Run as:   stm32pinout extract <STM32CubeMX install directory>

It only reads the CubeMX directory, writes only into the output directory, and never touches the network.
It prints every file as it handles it.

Every file under db/ ends up as exactly one of
  taken       converted into <out>/stm32.db (SQLite, compressed, identical tables stored once)
  skipped     left out, for the reason given in cuberules.RULES
  unjudged    no rule matches: listed in report.txt, one example of each kind goes into samples.zip
"""
import argparse
import functools
import json
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
import zlib
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .cubereport import write_report, write_samples
from .cuberules import HELP_REASON, HELP_ROOT, NEEDED, RULES

SCHEMA = """
CREATE TABLE blob (id INTEGER PRIMARY KEY, data BLOB UNIQUE);          -- zlib-compressed JSON
CREATE TABLE part (name TEXT PRIMARY KEY, refname TEXT, family TEXT, package TEXT, die TEXT, clock_tree TEXT,
                   gpio TEXT, ips INTEGER, pins INTEGER);
CREATE TABLE gpio (version TEXT PRIMARY KEY, ports INTEGER);
CREATE TABLE doc (path TEXT PRIMARY KEY, tree INTEGER);                -- files without a table of their own yet
"""


class ExtractError(Exception):
    """The source is not a CubeMX database, or a file in it cannot be read."""


def parse(path: Path) -> ET.Element:
    """An XML file without its namespaces (CubeMX and ST's public data use different ones)."""
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as error:
        raise ExtractError(f"{path}: {error}") from error
    for element in root.iter():
        element.tag = element.tag.rpartition("}")[2]
    return root


def store(db: sqlite3.Connection, value: Any) -> int:
    """Put a value in the blob table unless an identical one is there. Returns its id."""
    data = zlib.compress(json.dumps(value, separators=(",", ":"), sort_keys=True).encode(), 9)
    db.execute("INSERT OR IGNORE INTO blob (data) VALUES (?)", (data,))
    return int(db.execute("SELECT id FROM blob WHERE data = ?", (data,)).fetchone()[0])


def tree(element: ET.Element) -> list[Any]:
    """[tag, attributes, text, children]: everything in the XML but its comments and layout."""
    return [element.tag, element.attrib, (element.text or "").strip(), [tree(child) for child in element]]


def add_part(db: sqlite3.Connection, name: str, root: ET.Element) -> None:
    """Store one part's pins and peripheral versions."""
    ips = {e.get("InstanceName", ""): e.get("Version", "") for e in root.findall("IP")}
    pins = [[e.get("Position", ""), e.get("Name", ""), e.get("Type", ""),
             [s.get("Name", "") for s in e.findall("Signal")]] for e in root.findall("Pin")]
    db.execute("INSERT INTO part VALUES (?,?,?,?,?,?,?,?,?)", (
        name, root.get("RefName", name), root.get("Family", ""), root.get("Package", ""), root.findtext("Die", ""),
        root.get("ClockTree", ""), ips.get("GPIO", ""), store(db, ips), store(db, pins)))


def add_gpio(db: sqlite3.Connection, version: str, root: ET.Element) -> None:
    """{port: [[signal, alternate function or null, [F1 remap names]]]}"""
    ports: dict[str, list[Any]] = {}
    for gpio_pin in root.findall("GPIO_Pin"):
        match = re.match(r"P[A-Z]\d+", gpio_pin.get("Name", ""))
        if not match:
            continue
        for sig in gpio_pin.findall("PinSignal"):
            ports.setdefault(match.group(), []).append([
                sig.get("Name", ""), sig.findtext("SpecificParameter[@Name='GPIO_AF']/PossibleValue"),
                [r.get("Name", "") for r in sig.findall("RemapBlock")]])
    db.execute("INSERT INTO gpio VALUES (?,?)", (version, store(db, ports)))


def convert(db: sqlite3.Connection, name: str, path: Path) -> None:
    """Add one taken file, known by its path relative to the CubeMX db directory."""
    root = parse(path)
    part = re.fullmatch(r"mcu/(STM32[^/]*)\.xml", name)
    gpio = re.fullmatch(r"mcu/IP/GPIO-(.*)_Modes\.xml", name)
    if part and root.tag == "Mcu":
        add_part(db, part[1], root)
    elif gpio:
        add_gpio(db, gpio[1], root)
    else:
        db.execute("INSERT INTO doc VALUES (?,?)", (name, store(db, tree(root))))


def find_db(source: Path) -> Path:
    """Accept a CubeMX install directory, its db directory, or a checkout of STM32_open_pin_data."""
    for db in (source / "db", source / "Contents/Resources/db", source):
        if (db / "mcu").is_dir():
            return db
    raise ExtractError(f"no mcu/ directory under {source}: point at the STM32CubeMX install directory")


def root_tag(path: Path) -> str:
    """Name of the XML root element, without namespace. Empty for anything else."""
    if path.suffix.lower() != ".xml":
        return ""
    try:
        with path.open("rb") as f:
            for _, element in ET.iterparse(f, events=("start",)):
                return str(element.tag).rpartition("}")[2]
    except ET.ParseError:
        return "unreadable"
    return ""


def classify(db: Path, path: Path) -> tuple[bool | None, str]:
    """(True taken / False skipped / None unjudged, reason)."""
    name = path.relative_to(db).as_posix()
    if root_tag(path) == HELP_ROOT:
        return False, HELP_REASON
    for pattern, taken, reason in RULES:
        if re.fullmatch(pattern, name):
            return taken, reason
    return None, ""


def kind_of(db: Path, path: Path) -> str:
    """Files that look alike: same directory, suffix and XML root."""
    where = path.relative_to(db).parent.as_posix()
    tag = root_tag(path)
    return f"{where}/*{path.suffix}" + (f" <{tag}>" if tag else "")


def extract(source: Path, dest: Path, say: Callable[[str], None] = lambda _: None) -> dict[str, object]:
    """Write stm32.db, manifest.json, report.txt and samples.zip into dest. Returns the manifest."""
    db = find_db(source)
    if not any((db / "mcu").glob("STM32*.xml")):
        raise ExtractError(f"no MCU descriptions in {db / 'mcu'}")
    taken: list[str] = []
    skipped: Counter[str] = Counter()
    unjudged: defaultdict[str, list[Path]] = defaultdict(list)
    say(f"reading  {db}  (nothing there is changed)")
    say(f"writing  {dest.resolve()}")
    say("network  not used")
    say("listing files...")
    paths = sorted(p for p in db.rglob("*") if p.is_file())
    dest.mkdir(parents=True, exist_ok=True)
    partial = dest / "stm32.db.partial"                      # a failed run leaves the old database alone
    partial.unlink(missing_ok=True)
    out = sqlite3.connect(partial)
    out.executescript(SCHEMA)
    for number, path in enumerate(paths, 1):
        verdict, reason = classify(db, path)
        label = {True: "take", False: "skip", None: "????"}[verdict]
        say(f"[{number}/{len(paths)}] {label}  {path.relative_to(db).as_posix()}"
            + (f"  ({reason})" if reason else "  (no rule yet)"))
        if verdict:
            convert(out, path.relative_to(db).as_posix(), path)
            taken.append(path.relative_to(db).as_posix())
        elif verdict is False:
            skipped[reason] += 1
        else:
            unjudged[kind_of(db, path)].append(path)
    out.commit()
    out.close()
    partial.replace(dest / "stm32.db")
    say(f"wrote {dest / 'stm32.db'}: {(dest / 'stm32.db').stat().st_size / 1e6:.1f} MB")
    missing = [what for what, pattern in NEEDED.items() if not any(re.match(pattern, t) for t in taken)]
    manifest: dict[str, object] = {
        "source": str(db), "taken": len(taken), "skipped": dict(skipped),
        "unjudged": {kind: len(files) for kind, files in unjudged.items()}, "missing": missing}
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    write_report(db, dest, taken, skipped, unjudged, missing)
    say("packing samples.zip:")
    for name in write_samples(db, dest, unjudged):
        say(f"  {name}")
    return manifest


def main(argv: list[str] | None = None) -> int:
    """Run an extraction from the command line."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path, help="STM32CubeMX install directory")
    parser.add_argument("--out", type=Path, default=Path("data"))
    parser.add_argument("--quiet", action="store_true", help="print the summary only")
    args = parser.parse_args(argv)
    try:
        extract(args.source, args.out, (lambda _: None) if args.quiet else functools.partial(print, flush=True))
    except (ExtractError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print((args.out / "report.txt").read_text(encoding="utf-8"), end="")
    print(f"\nexamples of unjudged files: {args.out / 'samples.zip'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
