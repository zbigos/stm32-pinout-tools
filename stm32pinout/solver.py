"""Find mux positions, dividers and multipliers that meet the targets and break no limit."""
from collections.abc import Iterator
from dataclasses import dataclass

from .clocktree import PASSES, SCALERS, SOURCES, ClockTree, Node, Param

# short names for targets -> RCC parameter names (they differ between families)
ALIASES = {
    "sysclk": ("SYSCLKFreq_VALUE",), "hclk": ("HCLKFreq_Value",), "pclk1": ("APB1Freq_Value",),
    "pclk2": ("APB2Freq_Value",), "timclk1": ("APB1TimFreq_Value",), "timclk2": ("APB2TimFreq_Value",),
    "adc": ("ADCFreqValue",), "usb": ("USBFreq_Value", "48MHZClocksFreq_Value"),
    "sdio": ("SDIOFreq_Value", "48MHZClocksFreq_Value"), "rtc": ("RTCFreq_Value",), "mco": ("MCOFreq_Value",),
}
ALWAYS = ("sysclk", "hclk", "pclk1", "pclk2", "timclk1", "timclk2")
SEMAPHORES = {"usb": ("USBUsed_ForRCC", "USB_OTG_FSUsed_ForRCC"), "sdio": ("SDIOUsed_ForRCC",),
              "rtc": ("RTCUsed_ForRCC",), "adc": ("USE_ADC1",)}
BUDGET = 3_000_000


class ClockError(Exception):
    """No legal setting, or a request the tree cannot express."""


@dataclass
class State:
    """Chosen settings and the frequencies they give."""
    freq: dict[str, float]                # node -> Hz, for every clock in use
    choice: dict[str, str]                # parameter -> setting
    source: dict[str, str]                # node -> the input it takes


def _number(text: str) -> float | None:
    """A limit attribute as a number."""
    try:
        return float(text)
    except ValueError:
        return None


class Solver:
    """Backtracking search for dividers, multipliers and sources."""
    def __init__(self, tree: ClockTree, crystals: dict[str, float], used: list[str]):
        """crystals: {'HSE': hz, 'LSE': hz} for those fitted. used: peripherals whose clock must be legal."""
        unknown = [u for u in used if u not in SEMAPHORES]
        if unknown:
            raise ClockError(f"unknown use {unknown[0]!r}; choose from {', '.join(SEMAPHORES)}")
        self.tree, self.crystals, self.uses = tree, crystals, used
        self.used = frozenset(s for u in used for s in SEMAPHORES[u])
        self.targets: dict[str, float] = {}
        self.steps = 0

    def find(self, alias: str) -> list[str]:
        """Nodes meant by a short name, a parameter name or a node name."""
        if alias in self.tree.nodes:
            return [alias]
        for param in ALIASES.get(alias.lower(), (alias,)):
            found = [n.name for n in self.tree.nodes.values() if n.param == param]
            if found:
                return found[:1]
        return []

    def solve(self, targets: dict[str, float]) -> State:
        """The first legal state that meets the targets."""
        self.targets = {}
        for alias, hz in targets.items():
            nodes = self.find(alias)
            if not nodes:
                raise ClockError(f"this clock tree has no {alias!r}")
            self.targets[nodes[0]] = hz
        wanted = [n for alias in (*ALWAYS, *self.uses) for n in self.find(alias)]
        goals = list(dict.fromkeys([*self.targets, *wanted]))
        top = self.find("sysclk")
        if top and top[0] not in self.targets:            # ask for the maximum first, then settle for less
            maximum = _number(self.tree.param(self.tree.nodes[top[0]].param, {}, self.used).attrs.get("Max", ""))
            if maximum:
                self.targets[top[0]] = maximum
                found = self._try([top[0], *goals])
                if found:
                    return found
                del self.targets[top[0]]
        found = self._try(goals)
        if found:
            return found
        if self.steps > BUDGET:
            raise ClockError("gave up searching; loosen a target")
        raise ClockError("no setting meets these targets within the part's limits")

    def _try(self, goals: list[str]) -> State | None:
        """Extend a state by choosing for one node."""
        self.steps = 0
        return next(self._all(goals, State({}, {}, {})), None)

    def _all(self, goals: list[str], state: State) -> Iterator[State]:
        """Extend a state over a list of nodes."""
        if not goals:
            yield state
            return
        for reached in self._node(goals[0], state):
            yield from self._all(goals[1:], reached)

    def _node(self, name: str, state: State) -> Iterator[State]:
        """Every legal way of clocking this node, fastest tried first."""
        if name in state.freq:
            yield state
            return
        self.steps += 1
        if self.steps > BUDGET:
            return
        node = self.tree.nodes[name]
        if node.kind in SOURCES:
            yield from self._source(node, state)
        elif node.kind == "multiplexor":
            yield from self._mux(node, state)
        elif node.inputs:
            for before in self._node(node.inputs[0][0], state):
                hz = before.freq[node.inputs[0][0]]
                if node.kind in PASSES:
                    yield from self._accept(node, hz, before, node.inputs[0][0], None)
                elif node.kind in SCALERS:
                    for factor, setting in self._factors(node, before):
                        out = hz / factor if node.kind == "devisor" else hz * factor
                        yield from self._accept(node, out, before, node.inputs[0][0], setting)

    def _source(self, node: Node, state: State) -> Iterator[State]:
        """States in which an oscillator runs."""
        param = self.tree.param(node.param, state.choice, self.used)
        if node.kind == "fixedSource":
            hz = _number(param.attrs.get("DefaultValue", ""))
        else:
            hz = next((f for key, f in self.crystals.items() if node.param.startswith(key)), None)
        wires = [self.tree.param(w, state.choice, self.used) for w in node.wires]
        if hz is not None and all(self._legal(node.name, hz, p) for p in (param, *wires)):
            yield State({**state.freq, node.name: hz}, state.choice, state.source)

    def _mux(self, node: Node, state: State) -> Iterator[State]:
        """States for each input a multiplexer can take."""
        param = self.tree.param(node.param, state.choice, self.used)
        allowed = [value for value, _ in param.values]
        ranked = sorted(node.inputs, key=lambda i: (self.tree.nodes[i[0]].kind in SOURCES,
                                                    "HSI" in i[1] or "LSI" in i[1]))
        for source, value in ranked:
            if (allowed and value not in allowed) or state.choice.get(node.param, value) != value:
                continue
            for before in self._node(source, state):
                setting = value or None
                yield from self._accept(node, before.freq[source], before, source, setting)

    def _factors(self, node: Node, state: State) -> list[tuple[float, str]]:
        """States for each value of a divider or multiplier."""
        param = self.tree.param(node.param, state.choice, self.used)
        options = [(f, value) for value, comment in param.values if (f := _number(comment))]
        if not options:
            low, high = param.attrs.get("Min"), param.attrs.get("Max")
            fixed = param.attrs.get("DefaultValue", "")
            numbers = range(int(low), int(high) + 1) if low and high else [int(fixed)] if fixed.isdigit() else []
            options = [(float(n), str(n)) for n in numbers if n]
        chosen = state.choice.get(node.param)
        options = [o for o in options if chosen in (None, o[1])]
        return sorted(options, reverse=node.kind == "multiplicator")

    def _legal(self, name: str, hz: float, param: Param) -> bool:
        """Whether a frequency is inside a parameter's limits."""
        low, high = _number(param.attrs.get("Min", "")), _number(param.attrs.get("Max", ""))
        if (low is not None and hz < low - 0.5) or (high is not None and hz > high + 0.5):
            return False
        return name not in self.targets or abs(hz - self.targets[name]) <= 0.5

    def _accept(self, node: Node, hz: float, before: State, source: str, setting: str | None) -> Iterator[State]:
        """Record a frequency if every limit on it holds."""
        choice = before.choice if setting is None else {**before.choice, node.param: setting}
        # a divider's parameter holds its factor, not a frequency limit
        limits = Param({}, [], []) if node.kind in SCALERS else self.tree.param(node.param, choice, self.used)
        if node.kind == "multiplexor":
            limits = Param({}, [], [])
        wires = [self.tree.param(w, choice, self.used) for w in node.wires]
        if all(self._legal(node.name, hz, p) for p in (limits, *wires)):
            yield State({**before.freq, node.name: hz}, choice, {**before.source, node.name: source})
