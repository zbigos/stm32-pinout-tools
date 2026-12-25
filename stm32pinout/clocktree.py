"""A part's clock tree and the limits on it, from the CubeMX clock file and RCC description."""
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .conditions import holds
from .db import Part, PartError, load_doc

SOURCES = ("fixedSource", "variedSource")
SCALERS = ("devisor", "multiplicator")
PASSES = ("output", "activeOutput")


@dataclass
class Param:
    """One definition of an RCC parameter. The first whose conditions hold applies."""
    attrs: dict[str, str]
    values: list[tuple[str, str]]         # (value, comment); the comment of a divider is its factor
    conditions: list[str]


@dataclass
class Node:
    """One block of the tree."""
    name: str
    kind: str
    param: str
    inputs: list[tuple[str, str]]         # (node it comes from, value that selects it)
    wires: list[str]                      # parameters limiting the signals it drives
    at: tuple[float, float] = (0, 0)      # where CubeMX puts it, y downwards


@dataclass
class ClockTree:
    """A part's clock tree with its parameter limits."""
    part: Part
    nodes: dict[str, Node]
    params: dict[str, list[Param]]

    def truth(self, atom: str, choices: dict[str, str], used: frozenset[str]) -> bool:
        """Is one name of a condition true for this part, these uses and the settings chosen so far?"""
        key, equals, value = atom.partition("=")
        if equals:
            if key in choices:
                return choices[key] == value
            return key.endswith("Used") and value == "1"    # limits are only checked on clocks in use
        if atom.endswith("_Exist"):
            return any(ip.startswith(atom[:-6]) for ip in self.part.ips)
        if atom.startswith("STM32"):
            return self.part.name.startswith(atom)
        return atom in (self.part.die, self.part.package) or atom in used or atom in self.part.ips

    def param(self, name: str, choices: dict[str, str], used: frozenset[str]) -> Param:
        """The first definition of a parameter whose condition holds."""
        for candidate in self.params.get(name, []):
            if all(holds(c, lambda a: self.truth(a, choices, used)) for c in candidate.conditions):
                return candidate
        return Param({}, [], [])


def _walk(tree: list[Any], tag: str) -> list[list[Any]]:
    """Every RefParameter below a document node."""
    found = [tree] if tree[0] == tag else []
    for child in tree[3]:
        found += _walk(child, tag)
    return found


def _children(tree: list[Any], tag: str) -> list[dict[str, str]]:
    """Child nodes of a document node with this tag."""
    return [child[1] for child in tree[3] if child[0] == tag]


def load_clock_tree(data: Path, part: Part) -> ClockTree:
    """Build the tree of a part from the database, dropping what does not apply to it."""
    clock = load_doc(data, f"plugins/clock/{part.clock_tree}.xml")
    rcc = load_doc(data, f"mcu/IP/RCC-{part.ips.get('RCC', '')}_Modes.xml")
    params: dict[str, list[Param]] = {}
    for p in _walk(rcc, "RefParameter"):
        values = [(v["Value"], v.get("Comment", "")) for v in _children(p, "PossibleValue")]
        conditions = [c["Expression"] for c in _children(p, "Condition")]
        params.setdefault(p[1]["Name"], []).append(Param(p[1], values, conditions))
    tree = ClockTree(part, {}, params)
    signals = {a["id"]: a.get("refParameter", "").split(",")[0]
               for a in (s[1] for s in _walk(clock, "Signal"))}
    for element in _walk(clock, "Element"):
        attrs = element[1]
        conditions = [c["Expression"] for c in _children(element, "Condition")]
        if attrs["id"] in tree.nodes or not all(
                holds(c, lambda a: tree.truth(a, {}, frozenset())) for c in conditions):
            continue
        if attrs["type"] not in SOURCES + SCALERS + PASSES + ("multiplexor",):
            raise PartError(f"clock element type {attrs['type']!r} is not supported yet")
        names = attrs.get("refParameter", "").split(",")
        param = next((n for n in names if n in params), names[0])
        inputs = [(i["from"], i.get("refValue", "")) for i in _children(element, "Input")]
        driven = dict.fromkeys(signals.get(o["signalId"], "") for o in _children(element, "Output"))
        wires = [w for w in driven if w in params and w != param]
        tree.nodes[attrs["id"]] = Node(attrs["id"], attrs["type"], param, inputs, wires,
                                        (float(attrs.get("x", 0)), float(attrs.get("y", 0))))
    for node in tree.nodes.values():
        node.inputs = [(source, value) for source, value in node.inputs if source in tree.nodes]
    return tree
