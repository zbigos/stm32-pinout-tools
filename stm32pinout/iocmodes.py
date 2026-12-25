"""Read ST's IP modes files: which named modes of a peripheral use a given set of signals."""
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .db import PartError, find_docs, load_doc


@dataclass
class Mode:
    """One mode CubeMX offers, the signals it puts on pins and the parameters that choosing it fixes."""
    name: str
    signals: frozenset[str]               # without the instance: "TX", "JTMS-SWDIO"
    fixed: dict[str, str]


def _walk(node: list[Any], tag: str) -> Iterator[list[Any]]:
    """Every node of a kind below, and including, this one."""
    if node[0] == tag:
        yield node
    for child in node[3]:
        yield from _walk(child, tag)


def _children(node: list[Any], tag: str) -> list[list[Any]]:
    return [child for child in node[3] if child[0] == tag]


def _fixed(tree: list[Any]) -> dict[str, dict[str, str]]:
    """Mode name -> the parameters it gives only one value."""
    out: dict[str, dict[str, str]] = {}
    for ref in _children(tree, "RefMode"):
        for parameter in _children(ref, "Parameter"):
            values = [v[2] for v in _children(parameter, "PossibleValue")]
            if len(values) == 1:
                out.setdefault(ref[1]["Name"], {})[parameter[1]["Name"]] = values[0]
    return out


def groups(tree: list[Any]) -> list[list[Mode]]:
    """Modes by group. A peripheral takes at most one mode from each group, in ST's order of preference."""
    fixed = _fixed(tree)
    out = []
    for operator in _children(tree, "ModeLogicOperator"):
        for group in _children(operator, "Mode"):
            modes = []
            for node in _walk(group, "Mode"):
                signals = frozenset(s[1]["Name"] for op in _children(node, "SignalLogicalOp")
                                    for s in _walk(op, "Signal"))
                if signals:
                    name = node[1]["Name"]
                    modes.append(Mode(name, signals, fixed.get(name, {})))
            out.append(modes)
    return out


def cover(available: list[list[Mode]], wanted: frozenset[str]) -> list[Mode] | None:
    """Modes that together use exactly the wanted signals, or None."""
    left, chosen = set(wanted), []
    for modes in available:
        fitting = [m for m in modes if m.signals <= left]
        if fitting:
            # the first of the largest, but a crystal before a clock fed in on the same two pins
            best = max(fitting, key=lambda m: (len(m.signals), not m.name.endswith("External-Clock-Source")))
            chosen.append(best)
            left -= best.signals
    return None if left else chosen


def load_modes(data: Path, instance: str, version: str) -> list[list[Mode]]:
    """The groups of one peripheral instance."""
    paths = find_docs(data, f"mcu/IP/%-{version}_Modes.xml")
    if not paths:
        raise PartError(f"{instance}: the modes file of {version} is not in the database, "
                        "extract from a full STM32CubeMX install")
    own = [p for p in paths if p.split("/")[-1].startswith(instance.rstrip("0123456789"))]
    return groups(load_doc(data, (own or paths)[0]))
