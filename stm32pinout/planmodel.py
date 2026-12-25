"""Turn requests on a part into the alternatives the solver chooses between."""
import re
from dataclasses import dataclass, field

from .db import Part, PartError, Pin
from .planrequest import BUSES, FIXED, POOLS, Request
from .query import natural, signal_pins


@dataclass(frozen=True)
class Candidate:
    """One signal on one pin, with the F1 remap setting that puts it there."""
    pin: int                                    # index into part.pins
    signal: str
    remap: str = ""


@dataclass
class Alternative:
    """One way to meet a request: a peripheral instance and what each of its pins may be."""
    slots: list[list[Candidate]]
    claim: str = ""                             # instance no other request may then take
    ordered: bool = False                       # the slots are interchangeable
    dma: list[str] = field(default_factory=list)  # DMA requests needed, e.g. "SPI1_TX"


def instance_of(signal: str) -> str:
    """USB_OTG_FS_DM -> USB_OTG_FS."""
    return signal.rsplit("_", 1)[0]


def _order(instance: str) -> tuple[bool, list[object]]:
    """USART1 before UART4 before LPUART1: by number, low-power peripherals last."""
    return instance.startswith("LP"), [int(n) for n in re.findall(r"\d+", instance)] + natural(instance)


def penalty(pin: Pin) -> int:
    """How reluctant the planner is to use a pin: boot, JTAG and oscillator pins come last."""
    if "BOOT" in pin.name.upper():
        return 3
    if pin.port in ("PA15", "PB3", "PB4"):      # JTAG out of reset
        return 2
    return 1 if "OSC" in pin.name else 0


class Model:
    """The candidates of one part."""

    def __init__(self, part: Part):
        self.part = part
        self.signals = signal_pins(part)
        self.index = {id(pin): i for i, pin in enumerate(part.pins)}

    def candidates(self, signal: str) -> list[Candidate]:
        """Every way to get a signal out, best first."""
        out = []
        for pin in self.signals.get(signal, []):
            remaps = [r for f in pin.functions if f.signal == signal for r in f.remaps] or [""]
            out += [Candidate(self.index[id(pin)], signal, r) for r in remaps]
        return sorted(out, key=self._rank)

    def _rank(self, c: Candidate) -> tuple[int, bool, str, list[object]]:
        pin = self.part.pins[c.pin]
        return penalty(pin), bool(c.remap) and not c.remap.endswith("REMAP0"), c.remap, natural(pin.name)

    def pin_index(self, name: str) -> int:
        """Index of a pin given by port name or package position."""
        return self.index[id(self.part.pin(name))]

    def alternatives(self, request: Request) -> list[Alternative]:
        """All ways to meet a request, preferred first. Raises if there is none, saying why."""
        must = {self.pin_index(p) for p in request.pins}
        if request.kind == "signal":
            found = self._single(request)
        elif request.kind in BUSES:
            found = self._bus(request)
        elif request.kind in FIXED:
            found = [Alternative([self.candidates(s) for s in request.signals])]
        else:
            found = self._pool(request)
        found = [a for a in found if all(a.slots) and len(must) <= len(a.slots)
                 and must <= {c.pin for slot in a.slots for c in slot}]
        if not found:
            where = f" on {', '.join(request.pins)}" if request.pins else ""
            raise PartError(f"{request.name}: {self.part.name} has no {request.instance or request.kind} "
                            f"{'/'.join(request.signals)}{where}")
        return found

    def _single(self, request: Request) -> list[Alternative]:
        signal = request.signals[0]
        if signal not in self.signals:
            near = [s for s in sorted(self.signals, key=natural) if s.startswith(instance_of(signal))]
            raise PartError(f"{self.part.name} has no signal {signal}; it has {', '.join(near[:8]) or 'no such'}")
        options = self.candidates(signal)
        if request.pins:
            pin = self.pin_index(request.pins[0])
            options = [c for c in options if c.pin == pin]
            if not options:
                able = ", ".join(p.port or p.name for p in self.signals[signal])
                raise PartError(f"{request.pins[0]} can't carry {signal}; it can go on {able}")
        return [Alternative([options])]

    def _bus(self, request: Request) -> list[Alternative]:
        pattern = BUSES[request.kind][0]
        instances = sorted({instance_of(s) for s in self.signals if re.fullmatch(pattern, instance_of(s))},
                           key=_order)
        out = []
        for name in instances:
            if request.instance in ("", name):
                slots = [self.candidates(f"{name}_{role}") for role in request.signals]
                out.append(Alternative(slots, claim=name, dma=_dma(request, name)))
        return out

    def _pool(self, request: Request) -> list[Alternative]:
        if request.kind in ("gpio", "exti"):
            ios = [Candidate(i, request.kind.upper()) for i, p in enumerate(self.part.pins)
                   if p.port and p.type == "I/O"]
            ios.sort(key=self._rank)
            slot = [c for c in ios if not request.pins or c.pin in {self.pin_index(p) for p in request.pins}]
            if request.pins and request.count == 1:
                request.count = len(request.pins)
            return [Alternative([slot if request.pins else ios] * request.count, ordered=True)]
        names = sorted((s for s in self.signals if re.fullmatch(POOLS[request.kind], s)), key=natural)
        groups = [""]
        if request.dma:                          # one DMA stream serves one ADC, so take them all from it
            groups = sorted({instance_of(s) for s in names}, key=natural)
        out = []
        for group in groups:
            options = sorted((c for s in names if not group or instance_of(s) == group for c in self.candidates(s)),
                             key=self._rank)
            out.append(Alternative([options] * request.count, ordered=True, dma=[group] if group else []))
        return out


def _dma(request: Request, instance: str) -> list[str]:
    """DMA requests of a bus: transmit and receive, as far as the listed signals go."""
    if not request.dma:
        return []
    if request.kind == "i2c":
        return [f"{instance}_TX", f"{instance}_RX"]
    names = {"TX": "TX", "RX": "RX", "MOSI": "TX", "MISO": "RX"}
    return [f"{instance}_{names[role]}" for role in request.signals if role in names]
