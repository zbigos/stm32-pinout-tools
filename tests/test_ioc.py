"""The CubeMX export, on a made-up F103 with made-up modes files."""
import shutil
from pathlib import Path

import pytest

from stm32pinout import ioc, plan
from stm32pinout.db import Function, Part, PartError, Pin
from stm32pinout.iocmodes import Mode, cover

SIGNALS = {"PA9": "USART1_TX", "PA10": "USART1_RX", "PB1": "TIM3_CH4", "PA0": "ADC1_IN0", "PA5": "TIM3_CH1"}
MODES = {"USART1": [[Mode("Asynchronous", frozenset({"TX", "RX"}), {"VirtualMode": "VM_ASYNC"})]]}


def part() -> Part:
    """A handful of pins."""
    pins = [Pin(str(n), port, "I/O", [signal], [Function(signal)])
            for n, (port, signal) in enumerate(SIGNALS.items(), 1)]
    return Part("STM32F103C(8-B)Tx", "STM32F1", "LQFP48", "", "", {"USART1": "x", "TIM3": "x", "ADC1": "x"}, pins)


def exported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *words: str) -> dict[str, str]:
    """The keys of the project for these requests."""
    monkeypatch.setattr(plan, "load_channels", lambda data, part: None)
    monkeypatch.setattr(ioc, "load_modes", lambda data, instance, version: MODES[instance])
    made = plan.make(Path(), part(), plan.gather(list(words), None, swd=False))
    ioc.write_ioc(Path(), made, tmp_path / "p.ioc", "STM32F103C8T6")
    lines = (tmp_path / "p.ioc").read_text().splitlines()[1:]
    return dict(line.split("=", 1) for line in lines)


@pytest.mark.skipif(not shutil.which("swipl"), reason="needs SWI-Prolog")
def test_modes_shared_signals_and_parameters(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A peripheral with a mode, a PWM channel and an ADC input."""
    keys = exported(tmp_path, monkeypatch, "uart", "pwm:1@PB1", "adc:1@PA0")
    assert keys["PA9.Signal"] == "USART1_TX" and keys["PA9.Mode"] == "Asynchronous"
    assert keys["USART1.VirtualMode"] == "VM_ASYNC"
    assert keys["PB1.Signal"] == "S_TIM3_CH4"
    assert keys["SH.S_TIM3_CH4.0"] == "TIM3_CH4,PWM Generation4 CH4"
    assert keys["TIM3.Channel-PWM\\ Generation4\\ CH4"] == "TIM_CHANNEL_4"
    assert keys["SH.ADCx_IN0.0"] == "ADC1_IN0,IN0"
    assert keys["Mcu.UserName"] == "STM32F103C8Tx" and keys["Mcu.CPN"] == "STM32F103C8T6"


@pytest.mark.skipif(not shutil.which("swipl"), reason="needs SWI-Prolog")
def test_nothing_is_written_when_something_cannot_be_said(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A timer used as something other than PWM has no export yet."""
    monkeypatch.setitem(SIGNALS, "PA6", "TIM3_ETR")
    with pytest.raises(PartError, match="only PWM"):
        exported(tmp_path, monkeypatch, "TIM3_ETR")
    assert not (tmp_path / "p.ioc").exists()


def test_cover_prefers_the_crystal() -> None:
    """Two clock modes use the same pins; a mode that does not fit leaves nothing chosen."""
    both = frozenset({"OSC_IN", "OSC_OUT"})
    modes = [[Mode("HSE-External-Clock-Source", both, {}), Mode("HSE-External-Oscillator", both, {})]]
    chosen = cover(modes, both)
    assert chosen and chosen[0].name == "HSE-External-Oscillator"
    assert cover(modes, frozenset({"OSC_IN"})) is None
