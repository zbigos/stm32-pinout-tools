"""The README keeps its promise: every kind of request is used in an example."""
import re
from pathlib import Path

from stm32pinout.design import Design, load
from stm32pinout.kinds import FIXED, KINDS, POOLS
from stm32pinout.planrequest import parse

README = Path(__file__).parent.parent / "README.md"
DESIGNS = README.parent / "examples" / "designs"


def designs() -> list[Design]:
    """The example boards."""
    return [load(path) for path in sorted(DESIGNS.glob("*.yaml"))]


def test_every_kind_has_an_example() -> None:
    """Named peripherals, counted pins and fixed pins alike. SWD is in every plan without being asked for."""
    used = {parse(word).kind for design in designs() for word in design.words}
    assert set(KINDS) | set(POOLS) | set(FIXED) - {"swd"} <= used


def test_every_design_is_in_the_readme() -> None:
    """With its description, part and pins as written in the file."""
    text = README.read_text()
    assert designs()
    for path in DESIGNS.glob("*.yaml"):
        assert f"examples/designs/{path.name}" in text
        assert load(path).description in text
        source = path.read_text()
        assert f"```yaml\n{source[source.index(chr(10) + 'part:') + 1:].rstrip()}\n```" in text, path.name


def test_variants_in_the_table_exist() -> None:
    """Each `kind` | `variant` row matches the code."""
    for name, cell in re.findall(r"^\| [^|]*\| `(\w+)`[^|]*\| (`\w+`(?: `\w+`)*) \|$", README.read_text(), re.M):
        if name in KINDS:
            assert set(re.findall(r"`(\w+)`", cell)) == set(KINDS[name].modes), name
