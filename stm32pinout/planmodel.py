"""Turn requests on a part into the alternatives the solver chooses between."""
import re
from dataclasses import dataclass, field

from .db import Part, PartError, Pin
from .kinds import FIXED, KINDS, POOLS, claimed
from .placement import SIDES, distances
from .planrequest import Request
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
    keen: bool = False                          # cares where it lands, so it chooses its pins first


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
        self.away: dict[int, float] = {}            # distance from the side the current request prefers

    def candidates(self, signal: str) -> list[Candidate]:
        """Every way to get a signal out, best first."""
        out = []
        for pin in self.signals.get(signal, []):
            remaps = [r for f in pin.functions if f.signal == signal for r in f.remaps] or [""]
            out += [Candidate(self.index[id(pin)], signal, r) for r in remaps]
        return sorted(out, key=self._rank)

    def _rank(self, c: Candidate) -> tuple[int, float, bool, str, list[object]]:
        pin = self.part.pins[c.pin]
        return penalty(pin), self.away.get(c.pin, 0), bool(c.remap) and not c.remap.endswith("REMAP0"), c.remap, natural(pin.name)

    def pin_index(self, name: str) -> int:
        """Index of a pin given by port name or package position."""
        return self.index[id(self.part.pin(name))]

    def alternatives(self, request: Request) -> list[Alternative]:
        """All ways to meet a request, preferred first. Raises if there is none, saying why."""
        must = {self.pin_index(p) for p in request.pins}
        self.away = distances(self.part, request.side) if request.side in SIDES else {}
        if request.kind == "signal":
            found = self._single(request)
        elif request.kind in KINDS:
            found = self._peripheral(request)
        elif request.kind in FIXED:
            found = [Alternative([self.candidates(s if s in self.signals else s.replace("SYS_", "DEBUG_"))
                                  for s in request.signals])]
        else:
            found = self._pool(request)
        found = [a for a in found if a.slots and all(a.slots) and len(must) <= len(a.slots)
                 and must <= {c.pin for slot in a.slots for c in slot}]
        if not found:
            where = f" on {', '.join(request.pins)}" if request.pins else ""
            what = " ".join(filter(None, [request.instance or request.kind, request.mode, "/".join(request.roles)]))
            raise PartError(f"{request.name}: {self.part.name} has no {what}{where}")
        if self.away:                            # the instance whose pins are nearest goes first
            for a in found:
                a.keen = True
            found.sort(key=lambda a: sum(min(self.away.get(c.pin, 0) for c in slot) for slot in a.slots))
        return found

    def _single(self, request: Request) -> list[Alternative]:
        """A signal by name, or a whole peripheral that has no kind of its own."""
        signal = request.signals[0]
        if signal not in self.signals:
            return self._unnamed(request)
        options = self.candidates(signal)
        if request.pins:
            pin = self.pin_index(request.pins[0])
            options = [c for c in options if c.pin == pin]
            if not options:
                able = ", ".join(p.port or p.name for p in self.signals[signal])
                raise PartError(f"{request.pins[0]} can't carry {signal}; it can go on {able}")
        return [Alternative([options])]

    def _unnamed(self, request: Request) -> list[Alternative]:
        """Every signal of an instance, or the listed ones."""
        name = request.instance
        theirs = {s[len(name) + 1:]: s for s in sorted(self.signals, key=natural) if s.startswith(f"{name}_")}
        wanted = request.roles or tuple(theirs)
        if not theirs or any(role not in theirs for role in wanted):
            have = f"its {name} has {', '.join(theirs)}" if theirs else f"it knows {', '.join([*KINDS, *POOLS])}"
            raise PartError(f"{self.part.name} has no {name} {'/'.join(request.roles)}; {have}")
        return [Alternative([self.candidates(theirs[role]) for role in wanted], claim=name)]

    def _peripheral(self, request: Request) -> list[Alternative]:
        """One alternative per instance that has every role."""
        kind = KINDS[request.kind]
        instances: dict[str, dict[str, str]] = {}
        for signal in self.signals:
            if split := kind.split(signal):
                instances.setdefault(split[0], {})[split[1]] = signal
        roles = request.roles or kind.modes[request.mode or next(iter(kind.modes))]
        out = []
        for name in sorted(instances, key=_order):
            if request.instance and request.instance not in (name, name.rsplit("_", 1)[0]):
                continue
            banks = ("0", "1") if any("{bank}" in role for role in roles) else ("",)
            for bank in banks:                  # clock enable and chip select have to be of one bank
                slots = []
                for role in (r.replace("{bank}", bank) for r in roles):
                    signals = [s for r, s in instances[name].items() if re.fullmatch(role.lstrip("~"), r)]
                    if signals or not role.startswith("~"):
                        slots.append(sorted((c for s in signals for c in self.candidates(s)), key=self._rank))
                out.append(Alternative(slots, claim=claimed(request.kind, name), dma=_dma(request, name, roles)))
        return out

    def _pool(self, request: Request) -> list[Alternative]:
        """A count of interchangeable signals."""
        if request.kind in ("gpio", "exti"):
            ios = [Candidate(i, request.kind.upper()) for i, p in enumerate(self.part.pins)
                   if p.port and p.type == "I/O"]
            ios.sort(key=self._rank)
            if request.pins:
                ios = [c for c in ios if c.pin in {self.pin_index(p) for p in request.pins}]
                request.count = max(request.count, len(request.pins))
            return [Alternative([ios] * request.count, ordered=True)]
        if request.kind == "com":                # not interchangeable: 1/4 duty is COM0 to COM3
            return [Alternative([self.candidates(f"LCD_COM{n}") for n in range(request.count)])]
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


def _dma(request: Request, instance: str, roles: tuple[str, ...]) -> list[str]:
    """DMA requests of a peripheral: transmit and receive, as far as the roles go."""
    if not request.dma:
        return []
    if request.kind == "i2c":
        return [f"{instance}_TX", f"{instance}_RX"]
    names = {"TX": "TX", "RX": "RX", "MOSI": "TX", "MISO": "RX"}
    return [f"{instance}_{names[role]}" for role in roles if role in names]
