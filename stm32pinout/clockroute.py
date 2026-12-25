"""Geometry of the clock plot: blocks sized and placed as CubeMX has them, wires routed between their ports.

CubeMX gives the top left corner of each block but no size; these sizes are what its spacing leaves room for.
A block takes its inputs on one side and drives from the other. It faces right, except in chains like MCO.
"""
import heapq
from dataclasses import dataclass

GAP, STEP = 12.0, 6.0
WIDTH, HEIGHT, MUX_WIDTH = 48.0, 24.0, 24.0
Point = tuple[float, float]
Cell = tuple[int, int]
MOVES = ((1, 0), (-1, 0), (0, 1), (0, -1))


@dataclass
class Box:
    """A block on the plot."""
    x: float                # centre
    y: float
    w: float = WIDTH
    h: float = HEIGHT
    face: int = 1           # 1 drives to the right, -1 to the left

    def output(self) -> Point:
        """Where the block drives from."""
        return self.x + self.face * self.w / 2, self.y

    def input(self, index: int = 0, count: int = 1) -> Point:
        """Where input number index of count enters."""
        y = self.y - self.h / 2 + self.h * (2 * index + 1) / (2 * count)
        return self.x - self.face * self.w / 2, round(y / STEP) * STEP


def box(corner: Point, mux_inputs: int = 0, face: int = 1) -> Box:
    """The block with this top left corner, centred on the routing grid. A mux grows with its inputs."""
    w, h = WIDTH, HEIGHT
    if mux_inputs:
        w, h = MUX_WIDTH, {1: 36.0, 2: 60.0, 3: 84.0}.get(mux_inputs, 96.0)
    x, y = corner[0] + w / 2, corner[1] + h / 2
    return Box(round(x / STEP) * STEP, round(y / STEP) * STEP, w, h, face)


def separate(boxes: dict[str, Box]) -> None:
    """Move boxes that touch apart, each as little as possible, so CubeMX's arrangement survives."""
    names = sorted(boxes, key=lambda n: (boxes[n].x, boxes[n].y, n))
    for _ in range(500):
        moved = False
        for i, first in enumerate(names):
            for second in names[i + 1:]:
                a, b = boxes[first], boxes[second]
                over_x = (a.w + b.w) / 2 + GAP - abs(a.x - b.x)
                over_y = (a.h + b.h) / 2 + GAP - abs(a.y - b.y)
                if over_x <= 1e-6 or over_y <= 1e-6:
                    continue
                moved = True
                if over_y <= over_x:
                    push = -(-over_y // (2 * STEP)) * STEP * (1 if b.y >= a.y else -1)
                    a.y, b.y = a.y - push, b.y + push
                else:
                    push = -(-over_x // (2 * STEP)) * STEP * (1 if b.x >= a.x else -1)
                    a.x, b.x = a.x - push, b.x + push
        if not moved:
            return


def _cell(x: float, y: float) -> Cell:
    """The grid cell a point is in."""
    return round(x / STEP), round(y / STEP)


class Router:
    """Shortest path with few bends on a grid. Wires of one source share track; others keep off it."""

    def __init__(self, boxes: dict[str, Box]):
        """Mark the cells the blocks cover as closed to wires."""
        self.boxes = boxes
        self.blocked: set[Cell] = set()
        for b in boxes.values():
            left, top = _cell(b.x - b.w / 2, b.y - b.h / 2)
            right, bottom = _cell(b.x + b.w / 2, b.y + b.h / 2)
            self.blocked |= {(i, j) for i in range(left, right + 1) for j in range(top, bottom + 1)}
        xs, ys = [b.x for b in boxes.values()], [b.y for b in boxes.values()]
        self.low = _cell(min(xs) - 3 * WIDTH, min(ys) - 5 * HEIGHT)
        self.high = _cell(max(xs) + 3 * WIDTH, max(ys) + 5 * HEIGHT)
        self.used: dict[Cell, set[str]] = {}

    def route(self, source: str, target: str, index: int = 0, count: int = 1) -> list[Point]:
        """From the output of source to input number index of target."""
        a, b = self.boxes[source], self.boxes[target]
        begin, end = a.output(), b.input(index, count)
        start = _cell(begin[0] + a.face * STEP, begin[1])
        goal = _cell(end[0] - b.face * STEP, end[1])
        out_heading, in_heading = MOVES.index((a.face, 0)), MOVES.index((b.face, 0))
        queue: list[tuple[float, int, Cell, int]] = [(0.0, 0, start, out_heading)]
        best = {(start, out_heading): 0.0}
        back: dict[tuple[Cell, int], tuple[Cell, int]] = {}
        count_in, done, total = 1, None, float("inf")
        while queue and queue[0][0] < total:
            cost, _, cell, heading = heapq.heappop(queue)
            if cost > best[cell, heading]:
                continue
            if cell == goal and heading != in_heading ^ 1:
                finish = cost + (8.0 if heading != in_heading else 0.0)
                if finish < total:
                    total, done = finish, (cell, heading)
            for turn, (dx, dy) in enumerate(MOVES):
                step = (cell[0] + dx, cell[1] + dy)
                if (turn == heading ^ 1 or step in self.blocked
                        or not self.low[0] <= step[0] <= self.high[0]
                        or not self.low[1] <= step[1] <= self.high[1]):
                    continue
                others = self.used.get(step, set()) - {source}
                beside = (self.used.get((step[0] + dy, step[1] + dx), set())
                          | self.used.get((step[0] - dy, step[1] - dx), set())) - {source}
                price = 0.3 if source in self.used.get(step, set()) else 1.0
                new = cost + price + 6.0 * bool(others) + 2.0 * bool(beside) + (8.0 if turn != heading else 0.0)
                if new < best.get((step, turn), float("inf")):
                    best[step, turn], back[step, turn] = new, (cell, heading)
                    count_in += 1
                    heapq.heappush(queue, (new, count_in, step, turn))
        if done is None:
            return [begin, end]
        states = [done]
        while states[-1] in back:
            states.append(back[states[-1]])
        cells = [cell for cell, _ in reversed(states)]
        for cell in cells:
            self.used.setdefault(cell, set()).add(source)
        return _corners([begin, *((i * STEP, j * STEP) for i, j in cells), end])


def _corners(points: list[Point]) -> list[Point]:
    """Only the points where the line turns."""
    out = points[:2]
    for x, y in points[2:]:
        (ax, ay), (bx, by) = out[-2], out[-1]
        if (ax == bx == x) or (ay == by == y):
            out[-1] = (x, y)
        else:
            out.append((x, y))
    return out
