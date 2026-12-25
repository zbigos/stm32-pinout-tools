"""Ball size of each BGA package, taken from the mechanical data in ST's datasheets."""
from dataclasses import dataclass

# Ball diameter over pitch, for a package whose datasheet figures are not in SIZES yet.
TYPICAL = 0.5


@dataclass(frozen=True)
class Balls:
    """Nominal ball diameter and pitch in mm: `b` and `e` in the datasheet's package table."""

    diameter: float
    pitch: float


SIZES: dict[str, Balls] = {}              # keyed by CubeMX package name, e.g. "TFBGA216"


def ball_ratio(package: str) -> tuple[float, bool]:
    """Ball diameter as a fraction of the pitch, and whether that comes from a datasheet."""
    balls = SIZES.get(package)
    return (balls.diameter / balls.pitch, True) if balls else (TYPICAL, False)
