"""What the user asks for, parsed from words such as "uart", "spi2+dma@PB13" or "console=USART1_TX@PA9"."""
import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

from .db import PartError

# kind -> (instance names it accepts, signals when none are listed)
BUSES: dict[str, tuple[str, tuple[str, ...]]] = {
    "uart": (r"(LPUART|USART|UART)\d*", ("TX", "RX")),
    "spi": (r"SPI\d*", ("SCK", "MISO", "MOSI")),
    "i2c": (r"I2C\d*", ("SCL", "SDA")),
    "can": (r"(FD)?CAN\d*", ("RX", "TX")),
    "usb": (r"USB(_OTG_[FH]S|_DRD_FS)?", ("DM", "DP")),
}
FIXED = {"swd": ("SYS_JTMS-SWDIO", "SYS_JTCK-SWCLK"), "hse": ("RCC_OSC_IN", "RCC_OSC_OUT"),
         "lse": ("RCC_OSC32_IN", "RCC_OSC32_OUT")}
POOLS = {"adc": r"ADC\d*_IN[NP]?\d+", "pwm": r"(LP)?TIM\d+_CH\d", "gpio": "", "exti": ""}


@dataclass
class Request:
    """One thing to place."""
    name: str                                   # label in the outputs
    kind: str                                   # a key of BUSES, FIXED or POOLS, or "signal"
    instance: str = ""                          # e.g. "USART2", if the user picked one
    signals: tuple[str, ...] = ()               # roles for a bus, full names otherwise
    count: int = 1                              # for pools
    dma: bool = False
    pins: list[str] = field(default_factory=list)
    kept: bool = False                          # read from a pinout CSV
    locked: bool = False                        # marked as not to be moved


def parse(word: str) -> Request:
    """One request from [name=]what[:signals or count][+dma][@pin,pin]."""
    name, _, rest = word.rpartition("=")
    rest, _, pins = rest.partition("@")
    dma = rest.lower().endswith("+dma")
    rest = rest[:-4] if dma else rest
    what, _, extra = rest.partition(":")
    low = what.lower()
    request = Request(name or low, low, dma=dma, pins=[p.upper() for p in pins.split(",") if p])
    if low in POOLS:
        if extra and not extra.isdigit():
            raise PartError(f"{word}: write {low}:<count>")
        request.count = int(extra or 1)
    elif low in FIXED:
        request.signals = FIXED[low]
    elif low in BUSES:
        request.signals = tuple(extra.upper().split(",")) if extra else BUSES[low][1]
    elif "_" in what:
        request.kind, request.signals = "signal", (what.upper(),)
        request.name = name or what.split("_")[0].lower()
    else:
        for kind, (pattern, default) in BUSES.items():
            if re.fullmatch(pattern, what, re.IGNORECASE):
                request.kind, request.instance = kind, what.upper()
                request.signals = tuple(extra.upper().split(",")) if extra else default
                return request
        known = ", ".join([*BUSES, *FIXED, *POOLS])
        raise PartError(f"don't know what {word!r} is: use {known}, an instance such as usart2, or a signal")
    if dma and request.kind not in ("uart", "spi", "i2c", "adc"):
        raise PartError(f"{word}: +dma works with uart, spi, i2c and adc")
    return request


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
