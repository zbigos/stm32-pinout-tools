"""A design file: what a board is for, which part it uses and what it needs from the pins. YAML or JSON."""
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .db import PartError

FIELDS = ("name", "description", "part", "swd", "pins")


@dataclass
class Design:
    """One board."""
    name: str
    description: str
    part: str
    words: list[str]                        # requests as typed on the command line
    swd: bool = True


class _Strict(yaml.SafeLoader):
    """YAML that refuses a repeated key: the plain loader keeps the last one and loses a request silently."""


def _mapping(loader: _Strict, node: yaml.MappingNode) -> dict[Any, Any]:
    keys = [loader.construct_object(key) for key, _ in node.value]
    if repeated := sorted({str(k) for k in keys if keys.count(k) > 1}):
        raise yaml.MarkedYAMLError(problem=f"{', '.join(repeated)} is there twice", problem_mark=node.start_mark)
    return loader.construct_mapping(node)


_Strict.add_constructor("tag:yaml.org,2002:map", _mapping)


def load(path: Path) -> Design:
    """Read a design. `pins` maps a name, which labels the pins in the picture, to a request."""
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=_Strict)    # JSON is YAML too
    except yaml.YAMLError as error:
        raise PartError(f"{path}: {error}") from error
    if not isinstance(data, dict) or not isinstance(data.get("pins"), dict) or not data.get("part"):
        raise PartError(f"{path}: needs `part` and a `pins` mapping of name: request")
    if unknown := sorted(set(data) - set(FIELDS)):
        raise PartError(f"{path}: unknown field {', '.join(unknown)}; there are {', '.join(FIELDS)}")
    words = []
    for name, want in data["pins"].items():
        if not isinstance(want, str) or "=" in want or len(want.split()) != 1:
            raise PartError(f"{path}: {name}: write one request, such as uart@PA9,PA10")
        words.append(f"{name}={want}")
    return Design(str(data.get("name", path.stem)), str(data.get("description", "")).strip(), str(data["part"]),
                  words, bool(data.get("swd", True)))
