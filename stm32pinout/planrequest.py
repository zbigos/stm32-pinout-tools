"""What the user asks for, parsed from words such as "uart", "spi2+dma@PB13" or "console=USART1_TX@PA9"."""
import csv
from dataclasses import dataclass, field
from pathlib import Path

from .db import PartError
from .kinds import ALIASES, DMA_KINDS, FIXED, KINDS, POOLS, of_instance
from .placement import SIDES

@dataclass
class Request:
    """One thing to place."""
    name: str                                   # label in the outputs
    kind: str                                   # a key of KINDS, FIXED or POOLS, or "signal"
    instance: str = ""                          # e.g. "USART2", if the user picked one
    signals: tuple[str, ...] = ()               # full signal names, for "signal" and FIXED
    mode: str = ""                              # a mode of the kind; empty takes its first
    roles: tuple[str, ...] = ()                 # or just these roles
    count: int = 1                              # for pools
    dma: bool = False
    pins: list[str] = field(default_factory=list)
    kept: bool = False                          # read from a pinout CSV
    locked: bool = False                        # marked as not to be moved
    side: str = ""                              # one of SIDES or "together": where on the package it goes


def parse(word: str) -> Request:
    """One request from [name=]what[:signals or count][+dma][@pin,pin]."""
    name, _, rest = word.rpartition("=")
    rest, _, pins = rest.partition("@")
    dma = rest.lower().endswith("+dma")
    rest = rest[:-4] if dma else rest
    what, _, extra = rest.partition(":")
    low = ALIASES.get(what.lower(), what.lower())
    places = [p for p in pins.split(",") if p]
    sides = [p.lower() for p in places if p.lower() in (*SIDES, "together")]
    if len(sides) > 1:
        raise PartError(f"{word}: pick one of {', '.join(sides)}")
    request = Request(name or what.lower(), low, dma=dma, side="".join(sides),
                      pins=[p.upper() for p in places if p.lower() not in sides])
    if low in POOLS:
        if extra and not extra.isdigit():
            raise PartError(f"{word}: write {low}:<count>")
        request.count = int(extra or 1)
    elif low in FIXED:
        request.signals = FIXED[low]
    elif low in KINDS:
        _roles(request, extra)
    elif kind := of_instance(what.upper()):
        request.kind, request.instance = kind, what.upper()
        _roles(request, extra)
    else:                                       # a signal, or a peripheral without a kind of its own
        request.kind, request.instance, request.signals = "signal", what.upper(), (what.upper(),)
        request.roles = tuple(extra.upper().split(",")) if extra else ()
        request.name = name or what.split("_")[0].lower()
    if dma and request.kind not in DMA_KINDS:
        raise PartError(f"{word}: +dma works with {', '.join(DMA_KINDS)}")
    return request


def _roles(request: Request, extra: str) -> None:
    """What follows the colon: a mode such as rmii, or a list of roles."""
    modes = KINDS[request.kind].modes
    if extra.lower() in modes:
        request.mode = extra.lower()
    elif extra:
        request.roles = tuple(extra.upper().split(","))


def parse_all(words: list[str]) -> list[Request]:
    """Parse every word and number repeated names: uart, uart2, ..."""
    out = [parse(word) for word in words]
    seen: dict[str, int] = {}
    for request in out:
        if request.kind != "signal":
            seen[request.name] = seen.get(request.name, 0) + 1
            if seen[request.name] > 1:
                request.name += str(seen[request.name])
    return out


def kept(path: Path) -> list[Request]:
    """Every row of a pinout CSV (pin, signal, group) as a request pinned where it is."""
    out = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            signal, pin = row["signal"].strip().upper(), row["pin"].strip().upper()
            group = row.get("group") or signal.split("_")[0].lower()
            kind = signal.lower() if signal in ("GPIO", "EXTI") else "signal"
            locked = (row.get("locked") or "").strip().lower() in ("1", "yes", "true")
            signals = (signal,) if kind == "signal" else ()
            out.append(Request(group, kind, signals=signals, pins=[pin], kept=True, locked=locked))
    return out
