"""The README keeps its promise: every kind of request is used in an example."""
import re
from pathlib import Path

from stm32pinout.kinds import FIXED, KINDS, POOLS
from stm32pinout.planrequest import parse

README = Path(__file__).parent.parent / "README.md"


def commands() -> list[str]:
    """Arguments of every `stm32pinout plan` in the README."""
    text = README.read_text().replace("\\\n", " ")
    return [word for line in re.findall(r"stm32pinout plan \S+ (.+)", text)
            for word in line.split("#")[0].split() if not word.startswith(("-", "examples/"))]


def test_every_kind_has_an_example() -> None:
    """Named peripherals, counted pins and fixed pins alike. SWD is in every plan without being asked for."""
    used = {parse(word).kind for word in commands()}
    assert set(KINDS) | set(POOLS) | set(FIXED) - {"swd"} <= used


def test_variants_in_the_table_exist() -> None:
    """Each `kind` | `variant` row matches the code."""
    for name, cell in re.findall(r"^\| [^|]*\| `(\w+)`[^|]*\| (`\w+`(?: `\w+`)*) \|$", README.read_text(), re.M):
        if name in KINDS:
            assert set(re.findall(r"`(\w+)`", cell)) == set(KINDS[name].modes), name
