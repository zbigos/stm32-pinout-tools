"""One STM32 part, read from the extracted database."""
import json
import re
import sqlite3
import zlib
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class PartError(Exception):
    """Unknown part, or a file it needs is absent."""


@dataclass
class Function:
    """One way of getting a signal onto a pin."""
    signal: str
    af: str | None = None                 # per-pin alternate function (all families but F1)
    remaps: tuple[str, ...] = ()          # F1: remap settings that route the signal here


@dataclass
class Pin:
    """One package pin and what it can do."""
    position: str                         # "17" or "C4"
    name: str                             # as ST writes it, e.g. "PA0-WKUP"
    type: str                             # I/O, Power, Boot, Reset, MonoIO, NC
    signals: list[str] = field(default_factory=list)
    functions: list[Function] = field(default_factory=list)

    @property
    def port(self) -> str | None:
        """The GPIO name of the pin, such as PA9, or an empty string."""
        match = re.match(r"P[A-Z]\d+", self.name)
        return match.group() if match else None


@dataclass
class Part:
    """One orderable part number family and its pins."""
    name: str
    family: str
    package: str
    die: str
    clock_tree: str
    ips: dict[str, str]                   # instance -> IP version
    pins: list[Pin]

    def pin(self, key: str) -> Pin:
        """Look up by position, full name or port name."""
        for p in self.pins:
            if key in (p.position, p.name, p.port):
                return p
        raise PartError(f"{self.name} has no pin {key}")


def _open(data: Path) -> sqlite3.Connection:
    """Open the database read-only."""
    path = data / "stm32.db"
    if not path.is_file():
        raise PartError(f"no {path}: run 'stm32pinout extract' first")
    return sqlite3.connect(path)


def _blob(db: sqlite3.Connection, number: int) -> Any:
    """Unpack one stored value."""
    return json.loads(zlib.decompress(db.execute("SELECT data FROM blob WHERE id = ?", (number,)).fetchone()[0]))


def _map_to_grid(db: sqlite3.Connection, name: str, part: Part) -> None:
    """Module packages number their pins; packageViews says where on the grid each number is."""
    row = db.execute("SELECT tree FROM doc WHERE path = ?", (f"packageViews/{part.package}_{name}.xml",)).fetchone()
    if not row:
        return
    _, _, _, children = _blob(db, row[0])
    grid = {a["Position"]: a["LGAmapping"] for tag, a, _, _ in children if tag == "Mapping"}
    for pin in part.pins:
        pin.position = grid.get(pin.position, pin.position)


def load_doc(data: Path, path: str) -> Any:
    """A file that has no table of its own, as [tag, attributes, text, children]."""
    with closing(_open(data)) as db:
        row = db.execute("SELECT tree FROM doc WHERE path = ?", (path,)).fetchone()
        if not row:
            raise PartError(f"{path} is not in the database: extract from a full STM32CubeMX install")
        return _blob(db, row[0])


def find_docs(data: Path, pattern: str) -> list[str]:
    """Paths of the stored files matching an SQL LIKE pattern."""
    with closing(_open(data)) as db:
        return [row[0] for row in db.execute("SELECT path FROM doc WHERE path LIKE ? ORDER BY path", (pattern,))]


def part_names(data: Path) -> list[str]:
    """Names of all extracted parts."""
    with closing(_open(data)) as db:
        return [row[0] for row in db.execute("SELECT name FROM part ORDER BY name")]


def load_part(data: Path, name: str) -> Part:
    """Read a part with its pins and alternate functions."""
    with closing(_open(data)) as db:
        row = db.execute("SELECT refname, family, package, die, clock_tree, gpio, ips, pins FROM part "
                         "WHERE name = ?", (name,)).fetchone()
        if not row:
            raise PartError(f"unknown part {name}")
        refname, family, package, die, clock_tree, gpio, ips, pins = row
        ports = db.execute("SELECT ports FROM gpio WHERE version = ?", (gpio,)).fetchone()
        if not ports:
            raise PartError(f"GPIO table {gpio} is not in the database: run extract again")
        table = _blob(db, ports[0])
        part = Part(refname, family, package, die, clock_tree, _blob(db, ips), [Pin(*p) for p in _blob(db, pins)])
        _map_to_grid(db, name, part)
    for pin in part.pins:
        if pin.port:
            pin.functions = [Function(signal, af, tuple(remaps)) for signal, af, remaps in table.get(pin.port, [])]
    return part
