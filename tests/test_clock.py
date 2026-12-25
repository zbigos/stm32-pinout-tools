"""The solver on a made-up tree: crystal -> divider -> multiplier, with limits on the wires between them."""
import pytest

from stm32pinout.clockroute import HEIGHT, WIDTH, Router, box, separate
from stm32pinout.clocktree import ClockTree, Node, Param
from stm32pinout.db import Part
from stm32pinout.solver import ClockError, Solver


def number(low: int, high: int) -> list[Param]:
    """A fake numeric parameter."""
    return [Param({"Min": str(low), "Max": str(high)}, [], [])]


def tree() -> ClockTree:
    """A miniature clock tree."""
    params = {"HSE": number(4, 16), "M": number(2, 8), "N": number(2, 216), "VCOIN": number(1, 2),
              "VCO": number(100, 432), "SYSCLKFreq_VALUE": number(0, 168)}
    mhz = {k: [Param({a: str(int(v) * 1_000_000) for a, v in p[0].attrs.items()}, [], [])]
           for k, p in params.items() if k not in ("M", "N")}
    nodes = [Node("HSEOSC", "variedSource", "HSE", [], []),
             Node("PLLM", "devisor", "M", [("HSEOSC", "")], ["VCOIN"]),
             Node("PLLN", "multiplicator", "N", [("PLLM", "")], ["VCO"]),
             Node("PLLP", "devisor", "P", [("PLLN", "")], []),
             Node("OUT", "output", "SYSCLKFreq_VALUE", [("PLLP", "")], [])]
    params["P"] = [Param({}, [("P2", "2"), ("P4", "4")], [])]
    part = Part("X", "", "", "", "", {}, [])
    return ClockTree(part, {n.name: n for n in nodes}, {**params, **mhz})


def test_limits_on_wires_are_kept() -> None:
    """PLL limits on signals are obeyed."""
    state = Solver(tree(), {"HSE": 8e6}, []).solve({})
    assert state.freq["OUT"] == 168e6
    assert 1e6 <= state.freq["PLLM"] <= 2e6 and 100e6 <= state.freq["PLLN"] <= 432e6


def test_unreachable_target() -> None:
    """An impossible target is reported."""
    with pytest.raises(ClockError):
        Solver(tree(), {"HSE": 8e6}, []).solve({"sysclk": 200e6})


def test_boxes_are_separated_and_wires_leave_and_arrive_on_the_right_side() -> None:
    """Geometry of the plot."""
    boxes = {"a": box((0, 0)), "between": box((150, 0)), "b": box((300, 0)), "on_top_of_b": box((306, 6))}
    separate(boxes)
    all_boxes = list(boxes.values())
    assert all(abs(p.x - q.x) >= WIDTH or abs(p.y - q.y) >= HEIGHT
               for i, p in enumerate(all_boxes) for q in all_boxes[i + 1:])
    for source, target in (("a", "b"), ("b", "a")):     # forwards, and back round a loop
        line = Router(boxes).route(source, target)
        assert line[0] == boxes[source].output() and line[-1] == boxes[target].input()
        assert line[1][0] > line[0][0] and line[-2][0] < line[-1][0]
        for (x0, y0), (x1, y1) in zip(line, line[1:]):
            assert x0 == x1 or y0 == y1
            for b in all_boxes:
                assert not (min(x0, x1) < b.x + b.w / 2 and max(x0, x1) > b.x - b.w / 2
                            and min(y0, y1) < b.y + b.h / 2 and max(y0, y1) > b.y - b.h / 2)
