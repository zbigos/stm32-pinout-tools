"""Write a plan as a STM32CubeMX project (.ioc). Only the STM32F103 is supported.

Nothing is written unless every placed signal can be expressed: a file CubeMX half understands is worse than none.
"""
import re
from collections import defaultdict
from pathlib import Path

from .db import PartError, Pin
from .iocmodes import cover, load_modes
from .iocsections import SYSTEM_IRQS, USB_CLOCK, dma_lines, irq
from .plan import Plan
from .query import natural

CHANNEL = re.compile(r"(TIM\d+)_CH([1-4])(N?)")


class _Project:
    """The lines of one .ioc, and what they add up to."""

    def __init__(self, data: Path, plan: Plan):
        self.data, self.plan = data, plan
        self.keys: dict[str, str] = {}
        self.pins: dict[int, str] = {}                  # pin index -> signal as CubeMX names it
        self.ips = {"NVIC", "RCC", "SYS"}
        self.used: dict[str, dict[str, int]] = defaultdict(dict)   # instance -> signal without it -> pin
        self.timers: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
        self.notes: list[str] = []

    def key(self, pin: Pin, what: str, value: str) -> None:
        """A setting of one pin."""
        self.keys[f"{pin.name}.{what}"] = value

    def signal(self, index: int, name: str) -> None:
        """Put a signal on a pin."""
        pin = self.plan.part.pins[index]
        self.pins[index] = pin.name
        self.key(pin, "Signal", name)
        self.key(pin, "Locked", "true")

    def shared(self, index: int, name: str, value: str) -> None:
        """A signal that more than one peripheral or mode could use: CubeMX records which."""
        self.signal(index, name)
        self.keys[f"SH.{name}.0"] = value
        self.keys[f"SH.{name}.ConfNb"] = "1"

    def place(self) -> None:
        """Sort every placed signal into its form."""
        for i, c in self.plan.solution.places:
            kind = self.plan.requests[i].kind
            instance, _, role = c.signal.partition("_")
            if c.signal == "GPIO":
                self.signal(c.pin, "GPIO_Input")
                self.notes.append("GPIO pins are written as inputs: change the direction in CubeMX")
            elif c.signal == "EXTI":
                port = self.plan.part.pins[c.pin].port or ""
                self.signal(c.pin, f"GPXTI{port[2:]}")
            elif instance.startswith("ADC") and re.fullmatch(r"IN\d+", role):
                self.ips.add(instance)
                self.shared(c.pin, f"ADCx_{role}", f"{c.signal},{role}")
            elif match := CHANNEL.fullmatch(c.signal):
                if kind not in ("pwm", "signal"):
                    raise PartError(f"{c.signal}: only PWM outputs of the timers can be exported so far")
                timer, number, inverted = match.groups()
                self.ips.add(timer)
                self.timers[timer][number].add(f"CH{number}{inverted}")
                self.used[timer][f"CH{number}{inverted}"] = c.pin
            elif instance.startswith("TIM"):
                raise PartError(f"{c.signal}: only PWM outputs of the timers can be exported so far")
            else:
                self.ips.add(instance)
                self.used[instance][role] = c.pin

    def pwm(self) -> None:
        """Timer channels: a mode per channel, named after its outputs."""
        for timer, channels in self.timers.items():
            names = []
            for number, outputs in sorted(channels.items()):
                mode = f"PWM Generation{number} {' '.join(sorted(outputs))}"
                key = f"Channel-PWM Generation{number} {' '.join(sorted(outputs))}"
                names.append(key)
                self.keys[f"{timer}.{key}".replace(" ", "\\ ")] = f"TIM_CHANNEL_{number}"
                for output in outputs:
                    index = self.used[timer][output]
                    if output.endswith("N"):
                        self.signal(index, f"{timer}_{output}")
                        self.key(self.plan.part.pins[index], "Mode", mode)
                    else:
                        self.shared(index, f"S_{timer}_{output}", f"{timer}_{output},{mode}")
            self.keys[f"{timer}.IPParameters"] = ",".join(names)

    def peripherals(self) -> None:
        """Everything that has modes: find the ones that use exactly these pins."""
        for instance, roles in self.used.items():
            if instance in self.timers:
                continue
            version = self.plan.part.ips.get(instance)
            if not version:
                raise PartError(f"{instance}: not a peripheral of this part that can be exported")
            modes = cover(load_modes(self.data, instance, version), frozenset(roles))
            if modes is None:
                raise PartError(f"{instance}: CubeMX has no mode that uses just {', '.join(sorted(roles))}")
            fixed: dict[str, str] = {}
            for mode in modes:
                fixed |= mode.fixed
                for role in mode.signals:
                    index = roles[role]
                    self.signal(index, f"{instance}_{role}")
                    self.key(self.plan.part.pins[index], "Mode", mode.name)
            if fixed and instance not in ("RCC", "SYS"):
                self.keys |= {f"{instance}.{name}": value for name, value in fixed.items()}
                self.keys[f"{instance}.IPParameters"] = ",".join(fixed)

    def clocks_and_interrupts(self) -> None:
        """The system tick, DMA with its interrupts, and a clock setup when USB needs one."""
        self.keys["VP_SYS_VS_Systick.Mode"] = "SysTick"
        self.keys["VP_SYS_VS_Systick.Signal"] = "SYS_VS_Systick"
        self.keys |= {f"NVIC.{name}": value for name, value in SYSTEM_IRQS.items()}
        dma = sorted(self.plan.solution.dma.items(), key=lambda item: natural(item[0]))
        if dma:
            self.ips.add("DMA")
            self.keys |= dma_lines(dma)
            self.keys |= {f"NVIC.{channel}_IRQn": irq(0, True) for _, channel in dma}
        if "USB" in self.used:
            if "OSC_IN" in self.used.get("RCC", {}):
                self.keys |= USB_CLOCK
                self.notes.append("clocks set for an 8 MHz crystal: 48 MHz system and USB")
            else:
                self.notes.append("USB needs a crystal: ask for hse, or set the clocks in CubeMX")

    def text(self, cpn: str) -> str:
        """The whole file."""
        part = self.plan.part
        ips = sorted(self.ips)
        pins = [self.pins[i] for i in sorted(self.pins, key=lambda i: natural(part.pins[i].position))]
        pins.append("VP_SYS_VS_Systick")
        user = cpn[:-1].upper() + "x" if cpn else part.name
        self.keys |= {f"Mcu.IP{n}": name for n, name in enumerate(ips)}
        self.keys |= {f"Mcu.Pin{n}": name for n, name in enumerate(pins)}
        self.keys |= {
            "File.Version": "6", "KeepUserPlacement": "false", "board": "custom", "PinOutPanel.RotationAngle": "0",
            "Mcu.Family": part.family, "Mcu.Name": part.name, "Mcu.UserName": user, "Mcu.Package": part.package,
            "Mcu.IPNb": str(len(ips)), "Mcu.PinsNb": str(len(pins)), "Mcu.ThirdPartyNb": "0",
            "Mcu.UserConstants": "", "MxCube.Version": "6.19.0", "MxDb.Version": "DB.6.0.190",
        }
        if cpn:
            self.keys["Mcu.CPN"] = cpn.upper()
        lines = [f"{key}={value}" for key, value in sorted(self.keys.items())]
        return "\n".join(["#MicroXplorer Configuration settings - do not modify", *lines]) + "\n"


def write_ioc(data: Path, plan: Plan, path: Path, cpn: str = "") -> list[str]:
    """Write the project. Returns what the user should know about it; raises instead of writing a partial one."""
    if not plan.part.name.startswith("STM32F103"):
        raise PartError("--ioc only handles the STM32F103 so far")
    orderable = cpn if re.fullmatch(r"STM32F103\w{4}", cpn, re.IGNORECASE) else ""
    project = _Project(data, plan)
    project.place()
    project.pwm()
    project.peripherals()
    project.clocks_and_interrupts()
    path.write_text(project.text(orderable), encoding="utf-8")
    return list(dict.fromkeys(project.notes))
