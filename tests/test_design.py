"""Design files."""
from pathlib import Path

import pytest

from stm32pinout.db import PartError
from stm32pinout.design import load


def test_yaml_and_json_read_the_same(tmp_path: Path) -> None:
    """Names become the groups of the requests."""
    (tmp_path / "a.yaml").write_text("part: STM32F103C8T6\npins:\n  log: uart+dma\n")
    (tmp_path / "a.json").write_text('{"part": "STM32F103C8T6", "pins": {"log": "uart+dma"}}')
    assert load(tmp_path / "a.yaml") == load(tmp_path / "a.json")
    assert load(tmp_path / "a.yaml").words == ["log=uart+dma"]


@pytest.mark.parametrize("text, reason", [
    ("part: X\npins:\n  a: uart\n  a: spi\n", "twice"),
    ("part: X\nswdd: false\npins:\n  a: uart\n", "unknown field"),
    ("part: X\npins:\n  a: uart spi\n", "one request"),
    ("pins:\n  a: uart\n", "needs `part`"),
])
def test_mistakes_are_reported(tmp_path: Path, text: str, reason: str) -> None:
    """Nothing is dropped silently."""
    (tmp_path / "bad.yaml").write_text(text)
    with pytest.raises(PartError, match=reason):
        load(tmp_path / "bad.yaml")
