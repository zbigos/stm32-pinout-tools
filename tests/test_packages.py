"""Balls are drawn to scale when their datasheet figures are known."""
import pytest

from stm32pinout import packages


def test_ratio_from_the_table(monkeypatch: pytest.MonkeyPatch) -> None:
    """Diameter over pitch, else the stand-in, flagged as such."""
    monkeypatch.setitem(packages.SIZES, "TEST", packages.Balls(diameter=0.4, pitch=0.8))
    assert packages.ball_ratio("TEST") == (0.5, True)
    assert packages.ball_ratio("unlisted") == (packages.TYPICAL, False)
