"""Sides of a package."""
from stm32pinout.db import Part, Pin
from stm32pinout.placement import distances, spread


def quad() -> Part:
    """A 16 pin square package, four pins a side."""
    pins = [Pin(position=str(n), name=f"PA{n}", type="I/O", functions=[]) for n in range(1, 17)]
    return Part("TEST", "F1", "LQFP16", "", "", {}, pins)


def test_a_side_comes_before_its_neighbours() -> None:
    """Pins 1-4 are the left side."""
    away = distances(quad(), "left")
    assert max(away[i] for i in range(4)) < min(away[i] for i in range(4, 16))


def test_spread_goes_round_the_corner() -> None:
    """Pins 15, 16 and 1 are neighbours."""
    assert spread(quad(), [14, 15, 0]) == 2
    assert spread(quad(), [0, 8]) == 8
