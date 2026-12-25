"""Write the problem as Prolog facts, run planner.pl on them and read the answer back."""
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .db import Part, PartError
from .planmodel import Alternative, Candidate, instance_of

PLANNER = Path(__file__).with_name("planner.pl")


@dataclass
class Solution:
    """What the solver chose."""
    places: list[tuple[int, Candidate]]         # (request index, what goes where)
    dma: dict[str, str]                         # DMA request -> channel
    failed: int | None = None                   # first request that did not fit; places covers those before


class Codes(dict[str, int]):
    """Numbers names from 1 in order of first use."""

    def __missing__(self, name: str) -> int:
        self[name] = len(self) + 1
        return self[name]


def facts(part: Part, musts: list[list[int]], requests: list[list[Alternative]],
          channels: dict[str, list[str]]) -> tuple[str, Codes, Codes]:
    """The problem as text, with the codes used for DMA requests and channels."""
    signals, peripherals, remaps, keys, streams = Codes(), Codes(), Codes(), Codes(), Codes()
    lines = []
    for i, (must, alternatives) in enumerate(zip(musts, requests), 1):
        alts = []
        for a in alternatives:
            slots = []
            for slot in a.slots:
                rows = []
                for c in slot:
                    repeatable = c.signal in ("GPIO", "EXTI")
                    signal = signals[f"{c.signal} {c.pin}" if repeatable else c.signal]
                    port = part.pins[c.pin].port
                    # an EXTI line is the port number; everything else gets a line of its own
                    line = int(port[2:]) if c.signal == "EXTI" and port else 100 + signal
                    rows.append(f"c({c.pin},{signal},{peripherals[instance_of(c.signal)]},"
                                f"{remaps[c.remap] if c.remap else 0},{line})")
                slots.append(f"[{','.join(rows)}]")
            dma = [f"dma({keys[k]},[{','.join(str(streams[s]) for s in channels[k])}])" for k in a.dma]
            alts.append(f"alt({peripherals[a.claim] if a.claim else 0},{int(a.ordered)},"
                        f"[{','.join(slots)}],[{','.join(dma)}])")
        if any(a.keen for a in alternatives):
            lines.append(f"priority({i}).")
        lines.append(f"request({i},[{','.join(map(str, must))}],[{','.join(alts)}]).")
    head = f"problem({len(requests)},{len(peripherals)})."
    return "\n".join([head, *lines]) + "\n", keys, streams


def solve(part: Part, musts: list[list[int]], requests: list[list[Alternative]],
          channels: dict[str, list[str]]) -> Solution:
    """Run SWI-Prolog on the problem."""
    swipl = shutil.which("swipl")
    if not swipl:
        raise PartError("the planner needs SWI-Prolog: sudo apt install swi-prolog")
    text, keys, streams = facts(part, musts, requests, channels)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "problem.facts"
        path.write_text(text, encoding="utf-8")
        done = subprocess.run([swipl, str(PLANNER), "--", str(path)], capture_output=True, text=True, timeout=90)
    if done.returncode:
        raise PartError(f"the planner gave up: {done.stderr.strip()[:300]}")
    out = Solution([], {})
    key_names, stream_names = {v: k for k, v in keys.items()}, {v: k for k, v in streams.items()}
    for line in done.stdout.splitlines():
        word, *numbers = line.split("\t")
        values = [int(n) for n in numbers]
        if word == "failed":
            out.failed = values[0] - 1
        elif word == "place":
            i, a, s, c = values
            out.places.append((i - 1, requests[i - 1][a - 1].slots[s - 1][c]))
        elif word == "dma":
            out.dma[key_names[values[0]]] = stream_names[values[1]]
    return out
