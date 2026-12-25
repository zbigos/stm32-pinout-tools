"""Plan or check a pinout: gather the requests, solve, and explain the result."""
import csv
from dataclasses import dataclass, replace
from pathlib import Path

from .db import Part, PartError
from .dma import load_channels
from .placement import SIDES, spread
from .planmodel import Alternative, Model, instance_of
from .kinds import FIXED, KINDS, POOLS
from .planrequest import Request, kept, parse, parse_all
from .prolog import Solution, solve
from .query import natural


@dataclass
class Plan:
    """A solved design."""
    part: Part
    requests: list[Request]
    solution: Solution
    notes: list[str]

    def rows(self) -> list[tuple[str, str, str, str, str]]:
        """(pin, signal, group, locked, via) for every placed signal, in request order."""
        out = []
        for i, c in self.solution.places:
            pin, request = self.part.pins[c.pin], self.requests[i]
            af = next((f.af for f in pin.functions if f.signal == c.signal and f.af), "")
            if c.signal.startswith("RCC_OSC"):
                af = ""                                  # an oscillator is not an alternate function
            given = not request.kept and c.pin in {self.part.pins.index(self.part.pin(p)) for p in request.pins}
            locked = "yes" if request.locked or given or request.kind in FIXED else ""
            out.append((pin.port or pin.name, c.signal, request.name, locked,
                        c.remap or (af or "").removeprefix("GPIO_")))
        return out


def gather(words: list[str], keep: Path | None, swd: bool) -> list[Request]:
    """Kept rows first, then SWD unless something already covers it, then what was asked for."""
    old = kept(keep) if keep else []
    new = parse_all(words)
    taken = {r.name for r in old}
    for request in new:
        base, n = request.name, 1
        while request.name in taken and request.kind != "signal":
            n += 1
            request.name = f"{base}{n}"
        taken.add(request.name)
    covered = any(s.replace("DEBUG_", "SYS_") in FIXED["swd"] for r in old + new if r.kind == "signal" for s in r.signals)
    if swd and not covered and not any(r.kind == "swd" for r in old + new):
        old.append(parse("swd"))
    return old + new


def make(data: Path, part: Part, requests: list[Request]) -> Plan:
    """Solve the requests. Requests marked "together" are tried on each side, and the tightest group wins."""
    grouped = [r for r in requests if r.side == "together"]
    if not grouped:
        return _make(data, part, requests)
    best: tuple[float, str, Plan] | None = None
    for side in SIDES:
        trial = _make(data, part, [replace(r, side=side) if r in grouped else r for r in requests])
        pins = [c.pin for i, c in trial.solution.places if requests[i] in grouped]
        score = spread(part, pins)
        if best is None or score < best[0]:
            best = score, side, trial
    assert best
    best[2].notes.append(f"{', '.join(r.name for r in grouped)}: grouped best towards the {best[1]}")
    return best[2]


def _make(data: Path, part: Part, requests: list[Request]) -> Plan:
    """Solve the requests. Raises PartError with the reason if they can't all be met."""
    model = Model(part)
    channels = load_channels(data, part)
    alternatives, musts, notes = [], [], []
    used_pins: dict[int, str] = {}
    used = {instance_of(s) for r in requests if r.kept for s in r.signals}
    for request in requests:
        found = model.alternatives(request)
        if request.kind in KINDS and not request.instance:
            found = [a for a in found if a.claim not in used]     # don't share a peripheral with kept rows
            if not found:
                raise PartError(f"{request.name}: your kept pins already use every {request.kind} there is")
        if request.dma and channels is None:
            notes.append(f"{request.name}: DMA not checked, only STM32F1 channel maps are understood")
        if channels is None:
            for a in found:
                a.dma = []
        else:
            found = [a for a in found if all(k in channels for k in a.dma)]
            if not found:
                raise PartError(f"{request.name}: no {request.kind} on {part.name} has that DMA request")
        must = [model.pin_index(p) for p in request.pins]
        for pin in must:
            if pin in used_pins:
                raise PartError(f"pin {part.pins[pin].port} is given to both {used_pins[pin]} and {request.name}")
            used_pins[pin] = request.name
        alternatives.append(found)
        musts.append(must)
    solution = solve(part, musts, alternatives, channels or {})
    plan = Plan(part, requests, solution, notes)
    if solution.failed is not None:
        failed = alternatives[solution.failed]
        if requests[solution.failed].kind in POOLS and requests[solution.failed].count > 1:
            raise PartError(how_many(plan, musts, alternatives, channels or {}))
        raise PartError(explain(plan, failed, channels or {}))
    plan.notes += _advice(plan)
    return plan


def how_many(plan: Plan, musts: list[list[int]], alternatives: list[list[Alternative]],
             channels: dict[str, list[str]]) -> str:
    """For a counted request that does not fit: the largest count that does."""
    failed = plan.solution.failed or 0
    request = plan.requests[failed]
    for count in range(request.count - 1, 0, -1):
        fewer = [replace(a, slots=a.slots[:count]) for a in alternatives[failed]]
        trial = solve(plan.part, musts[:failed + 1], [*alternatives[:failed], fewer], channels)
        if trial.failed is None:
            return f"{request.name}: only {count} of {request.count} fit next to what was asked before it"
    return f"{request.name}: none of the {request.count} fit next to what was asked before it"


def explain(plan: Plan, alternatives: list[Alternative], channels: dict[str, list[str]]) -> str:
    """Why the failing request does not fit next to the ones placed before it."""
    failed = plan.solution.failed or 0
    request = plan.requests[failed]
    if not failed:
        return f"{request.name} is impossible on its own (two of its signals need the same pin or remap)"
    holders = {c.pin: (c.signal, plan.requests[i].name) for i, c in plan.solution.places}
    before = "the request" if failed == 1 else f"the {failed} requests"
    lines = [f"{request.name} does not fit with {before} before it. Its options:"]
    shown: set[str] = set()
    for alternative in alternatives:
        for slot in alternative.slots:
            for c in slot:
                pin, key = plan.part.pins[c.pin], f"{c.signal} {c.pin}"
                if key in shown or c.signal in ("GPIO", "EXTI"):
                    continue
                shown.add(key)
                holder = holders.get(c.pin)
                state = f"taken by {holder[0]} ({holder[1]})" if holder else "pin is free"
                via = f" [{c.remap}]" if c.remap else ""
                lines.append(f"  {c.signal:12} {pin.port or pin.name:5}{via}  {state}")
    users = {channel: name for name, channel in plan.solution.dma.items()}
    for key in dict.fromkeys(k for a in alternatives for k in a.dma):
        states = [f"{c} {'taken by ' + users[c] if c in users else 'free'}" for c in channels[key]]
        lines.append(f"  DMA {key}: {', '.join(states)}")
    return "\n".join(lines[:30])


def _advice(plan: Plan) -> list[str]:
    """What firmware or the schematic has to do for the plan to work."""
    notes = []
    remaps = sorted({c.remap for _, c in plan.solution.places if c.remap and not c.remap.endswith("REMAP0")})
    if remaps:
        notes.append(f"enable in AFIO: {', '.join(remaps)}")
    jtag = sorted(p for p, signal, *_ in plan.rows() if p in ("PA15", "PB3", "PB4") and not signal.startswith("SYS"))
    if jtag:
        notes.append(f"{', '.join(jtag)}: JTAG pins out of reset, set debug to Serial Wire")
    boot = [p for p, *_ in plan.rows() if "BOOT" in plan.part.pin(p).name]
    if boot:
        notes.append(f"{', '.join(boot)}: boot pin, check what drives it at reset")
    signals = {signal.split("_")[0] for _, signal, *_ in plan.rows()}
    if plan.part.name.startswith("STM32F103") and "USB" in signals and signals & {"CAN", "CAN1"}:
        notes.append("CAN and USB share their RAM on the F103: they can't run at the same time")
    for name, channel in sorted(plan.solution.dma.items(), key=lambda item: natural(item[0])):
        notes.append(f"DMA {instance_of(name) if '_' in name else name}"
                     f"{' ' + name.rsplit('_', 1)[1] if '_' in name else ''}: {channel}")
    return notes


def write_csv(plan: Plan, path: Path) -> None:
    """The pinout, in the form that render and --keep read."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["pin", "signal", "group", "locked"])
        writer.writerows(row[:4] for row in plan.rows())
