"""The planner, on a made-up F1-like part."""
import shutil
from pathlib import Path

import pytest

from stm32pinout import plan
from stm32pinout.db import Function, Part, PartError, Pin
from stm32pinout.planmodel import Model
from stm32pinout.planrequest import parse, parse_all

pytestmark = pytest.mark.skipif(not shutil.which("swipl"), reason="needs SWI-Prolog")

# port -> signals, each with its remap setting
PINS = {
    "PA2": [("USART2_TX", "")], "PA3": [("USART2_RX", "")],
    "PA9": [("USART1_TX", "USART1_REMAP0")], "PA10": [("USART1_RX", "USART1_REMAP0")],
    "PB6": [("USART1_TX", "USART1_REMAP1"), ("I2C1_SCL", "")],
    "PB7": [("USART1_RX", "USART1_REMAP1"), ("I2C1_SDA", "")],
    "PA13": [("SYS_JTMS-SWDIO", "")], "PA14": [("SYS_JTCK-SWCLK", "")],
    "PB0": [("ADC1_IN8", "")], "PC0": [],
}


@pytest.fixture(autouse=True)
def channels(monkeypatch: pytest.MonkeyPatch) -> None:
    """A DMA map in which both UARTs want the same transmit channel."""
    table = {"USART1_TX": ["DMA1_Channel4"], "USART1_RX": ["DMA1_Channel5"],
             "USART2_TX": ["DMA1_Channel4"], "USART2_RX": ["DMA1_Channel6"]}
    monkeypatch.setattr(plan, "load_channels", lambda data, part: table)


def part() -> Part:
    """The fake part."""
    pins = [Pin(str(i + 1), port, "I/O", [s for s, _ in found],
                [Function(s, None, (r,) if r else ()) for s, r in found])
            for i, (port, found) in enumerate(PINS.items())]
    return Part("STM32F1xx", "STM32F1", "LQFP10", "", "", {}, pins)


def placed(*words: str, keep: Path | None = None) -> dict[str, str]:
    """signal -> pin for a plan of these words."""
    made = plan.make(Path(), part(), plan.gather(list(words), keep, swd=True))
    return {signal: pin for pin, signal, *_ in made.rows()}


def test_words() -> None:
    """The request syntax."""
    request = parse("console=usart2+dma@pa2,pa3")
    assert (request.name, request.kind, request.instance, request.dma) == ("console", "uart", "USART2", True)
    assert request.pins == ["PA2", "PA3"]
    assert parse("adc:4").count == 4
    assert parse("dac:2").kind == "dac"
    assert [r.name for r in parse_all(["uart", "uart"])] == ["uart", "uart2"]
    with pytest.raises(PartError):
        parse("teapot+dma")


def test_preferred_pins_and_swd() -> None:
    """Without constraints: the first instance, no remap, debug pins reserved."""
    got = placed("uart")
    assert (got["USART1_TX"], got["USART1_RX"], got["SYS_JTMS-SWDIO"]) == ("PA9", "PA10", "PA13")


def test_pins_are_obeyed_and_remap_moves_both() -> None:
    """Pinning one signal of a remapped UART drags the other along."""
    got = placed("uart@PB6")
    assert (got["USART1_TX"], got["USART1_RX"]) == ("PB6", "PB7")
    assert placed("USART1_TX@PB6", "USART1_RX@PB7")["USART1_RX"] == "PB7"
    with pytest.raises(PartError, match="does not fit"):
        placed("USART1_TX@PB6", "USART1_RX@PA10")           # two remap settings at once


def test_solver_backtracks_to_another_instance() -> None:
    """I2C only has the pins the first UART would otherwise be free to use."""
    got = placed("uart@PB6,PB7", "uart")
    assert got["USART2_TX"] == "PA2"
    with pytest.raises(PartError, match="i2c does not fit"):
        placed("uart@PB6,PB7", "i2c")


def test_dma_channels_are_not_shared() -> None:
    """The two UARTs collide on DMA, not on pins."""
    assert "USART2_TX" in placed("uart", "uart")
    with pytest.raises(PartError, match="DMA1_Channel4 taken"):
        placed("uart+dma", "uart+dma")


def test_counts() -> None:
    """A count that can't be met says how many can."""
    made = plan.make(Path(), part(), plan.gather(["gpio:3"], None, swd=True))
    assert len(made.rows()) == 3 + 2
    with pytest.raises(PartError, match="only 8 of 9"):
        placed("gpio:9")


def test_keep_checks_and_preserves(tmp_path: Path) -> None:
    """A kept pinout stays put, its UART is not reused, and a wrong row is named."""
    csv = tmp_path / "pinout.csv"
    csv.write_text("pin,signal,group,locked\nPB6,USART1_TX,console,\n")
    got = placed("uart", keep=csv)
    assert got["USART1_TX"] == "PB6" and got["USART2_RX"] == "PA3"
    csv.write_text("pin,signal,group,locked\nPC0,USART1_TX,console,\n")
    with pytest.raises(PartError, match="PC0 can't carry USART1_TX"):
        placed(keep=csv)


def test_side_and_together_are_not_pin_names() -> None:
    """They say where, and leave the pins free."""
    request = parse("seg:4@left")
    assert request.side == "left" and not request.pins
    assert parse("uart@together,PA9").side == "together" and parse("uart@together,PA9").pins == ["PA9"]


def test_commons_are_taken_in_order() -> None:
    """A 4-way LCD drives COM0 to COM3, never a later one."""
    pins = [Pin(position=str(n), name=f"PA{n}", type="I/O", signals=[f"LCD_COM{n}"]) for n in range(6)]
    part = Part("TEST", "F1", "LQFP32", "", "", {}, pins)
    slots = Model(part).alternatives(parse("com:4"))[0].slots
    assert [s[0].signal for s in slots] == [f"LCD_COM{n}" for n in range(4)]


def test_sdram_enables_come_from_one_bank() -> None:
    """SDCKE0 goes with SDNE0; mixing the banks would not work on a board."""
    names = [f"FMC_{n}" for n in [*(f"D{i}" for i in range(16)), *(f"A{i}" for i in range(12)), "BA0", "BA1", "SDCLK",
                                 "SDCKE0", "SDCKE1", "SDNE0", "SDNE1", "SDNRAS", "SDNCAS", "SDNWE", "NBL0", "NBL1"]]
    pins = [Pin(position=str(n), name=f"PA{n}", type="I/O", signals=[s]) for n, s in enumerate(names)]
    part = Part("TEST", "F4", "LQFP100", "", "", {}, pins)
    found = Model(part).alternatives(parse("fmc:sdram16"))
    used = [{slot[0].signal for slot in a.slots} for a in found]
    assert [sorted(s for s in u if s.startswith(("FMC_SDCKE", "FMC_SDNE"))) for u in used] == [
        ["FMC_SDCKE0", "FMC_SDNE0"], ["FMC_SDCKE1", "FMC_SDNE1"]]
