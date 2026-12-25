"""Which DMA channels can serve a request. Only the fixed mapping of STM32F1 is understood."""
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .db import Part, load_doc


def _modes(node: list[Any]) -> Iterator[tuple[str, list[Any]]]:
    """(name, node) of every Mode below a document node."""
    tag, attrs, _, children = node
    if tag == "Mode":
        yield attrs.get("Name", ""), node
    for child in children:
        yield from _modes(child)


def channel_map(tree: list[Any]) -> dict[str, list[str]]:
    """DMA request -> the channels that can serve it, from a DMA modes file."""
    out: dict[str, set[str]] = {}
    for name, node in _modes(tree):
        if re.fullmatch(r"DMA\d_Channel\d", name):
            for request, _ in _modes(node):
                if request not in (name, "MEMTOMEM"):
                    out.setdefault(request, set()).add(name)
    return {request: sorted(channels) for request, channels in out.items()}


def load_channels(data: Path, part: Part) -> dict[str, list[str]] | None:
    """The part's map, or None if its family's DMA is not understood."""
    if part.family != "STM32F1" or "DMA" not in part.ips:
        return None
    return channel_map(load_doc(data, f"mcu/IP/DMA-{part.ips['DMA']}_Modes.xml"))
