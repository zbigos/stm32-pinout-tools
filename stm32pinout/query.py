"""Questions about one part: which peripherals it has and where their signals can go."""
import itertools
import re
from pathlib import Path

from .db import Part, PartError, Pin, part_names

IGNORED = ("GPIO",)                       # every I/O pin has it


def resolve(data: Path, query: str) -> str:
    """Accept ST's file name, or an ordinary part number such as STM32F103C8T6."""
    names = part_names(data)
    if query in names:
        return query
    hits = []
    for name in names:
        pattern = re.sub(r"\(([^)]*)\)", lambda m: f"[{m[1].replace('-', '')}]", name).replace("x", ".")
        if re.fullmatch(pattern, query, re.IGNORECASE):
            hits.append(name)
    if len(hits) == 1:
        return hits[0]
    near = hits or [n for n in names if query.upper() in n.upper()]
    hint = f": could be {', '.join(near[:8])}" if near else ""
    raise PartError(f"no single part matches {query!r}{hint}")


def search(data: Path, text: str) -> list[str]:
    """Parts whose name contains the text. ST's "(8-B)" stands for either letter and "x" for any."""
    found = []
    for name in part_names(data):
        pieces = [list(p.strip("()").replace("-", "")) if p.startswith("(") else [p]
                  for p in re.split(r"(\([^)]*\))", name)]
        variants = ["".join(choice) for choice in itertools.product(*pieces)]
        if any(text.upper() in v.upper() or re.fullmatch(v.replace("x", "."), text, re.IGNORECASE)
               for v in [name, *variants]):
            found.append(name)
    return found


def signal_pins(part: Part) -> dict[str, list[Pin]]:
    """Every peripheral signal bonded out on this part -> the pins that can carry it."""
    out: dict[str, list[Pin]] = {}
    for pin in part.pins:
        for signal in pin.signals:
            if signal not in IGNORED:
                out.setdefault(signal, []).append(pin)
    return out


def peripheral(signal: str) -> str:
    """The peripheral a signal belongs to."""
    return signal.split("_")[0]


def matches(query: str, signal: str) -> bool:
    """query is a signal (USART1_TX), a peripheral (USART1) or a kind of peripheral (USART)."""
    query, signal = query.upper(), signal.upper()
    name = peripheral(signal)
    if signal == query or signal.startswith(query + "_") or name.rstrip("0123456789") == query:
        return True
    shared = re.fullmatch(r"ADC(\d+)", name)          # ADC12_IN0 belongs to ADC1 and to ADC2
    wanted = re.fullmatch(r"ADC(\d)", query)
    return bool(shared and wanted and wanted[1] in shared[1])


def how(pin: Pin, signal: str) -> str:
    """What selects this signal on this pin: an alternate function, F1 remap settings, or nothing."""
    for f in pin.functions:
        if f.signal == signal:
            return f.af.replace("GPIO_", "").split("_")[0] if f.af else " | ".join(f.remaps)
    return ""


def natural(text: str) -> list[object]:
    """Sort PA2 before PA10."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", text)]


def info(part: Part) -> str:
    """Summary of a part and its peripherals."""
    kinds: dict[str, list[str]] = {}
    for name in sorted({peripheral(s) for s in signal_pins(part)}, key=natural):
        kinds.setdefault(name.rstrip("0123456789"), []).append(name)
    io = sum(p.type in ("I/O", "MonoIO") for p in part.pins)
    lines = [f"{part.name}  {part.package}  {part.family}  {part.die}  {io} I/O pins",
             "peripherals with pins:"]
    lines += [f"  {kind:10} {' '.join(names)}" for kind, names in sorted(kinds.items())]
    internal = sorted(set(part.ips) - {n for names in kinds.values() for n in names}, key=natural)
    lines.append(f"without pins: {' '.join(internal) or 'none'}")
    return "\n".join(lines)


def mapping(part: Part, query: str) -> str:
    """Each matching signal and every pin it can use."""
    found = {s: pins for s, pins in signal_pins(part).items() if matches(query, s)}
    if not found:
        raise PartError(f"{part.name} has no signal matching {query!r}")
    width = max(map(len, found))
    lines = []
    for signal in sorted(found, key=natural):
        places = []
        for pin in sorted(found[signal], key=lambda p: natural(p.name)):
            via = how(pin, signal)
            places.append(f"{pin.port or pin.name} (pin {pin.position}{', ' + via if via else ''})")
        lines.append(f"{signal:{width}}  {',  '.join(places)}")
    sets = _remap_sets(found)
    if sets:
        lines += ["", "remap settings (one choice per peripheral moves all its signals):"]
        lines += [f"  {name:22} {'  '.join(members)}" for name, members in sorted(sets.items())]
    return "\n".join(lines)


def _remap_sets(found: dict[str, list[Pin]]) -> dict[str, list[str]]:
    """F1 only: remap setting -> signal=pin for everything it routes."""
    sets: dict[str, list[str]] = {}
    for signal in sorted(found, key=natural):
        for pin in found[signal]:
            for f in pin.functions:
                if f.signal == signal:
                    for name in f.remaps:
                        sets.setdefault(name, []).append(f"{signal}={pin.port}")
    return sets


def describe_pin(part: Part, key: str) -> str:
    """Everything one pin can do."""
    pin = part.pin(key.upper())
    lines = [f"{pin.name}  position {pin.position}  {pin.type}"]
    for signal in sorted((s for s in pin.signals if s not in IGNORED), key=natural):
        lines.append(f"  {signal:22} {how(pin, signal)}".rstrip())
    return "\n".join(lines)
