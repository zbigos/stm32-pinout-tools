"""CubeMX condition expressions: names and name=value joined by & | ! and parentheses."""
import re
from collections.abc import Callable

Truth = Callable[[str], bool]


def holds(expression: str, truth: Truth) -> bool:
    """Whether one of CubeMX's boolean expressions is true."""
    tokens = re.findall(r"[&|!()]|[^&|!()]+", expression)
    tokens = [t.replace(" ", "") for t in tokens if t.strip()]

    def either() -> bool:
        """Parse terms joined by |."""
        value = both()
        while tokens and tokens[0] == "|":
            tokens.pop(0)
            value = both() or value
        return value

    def both() -> bool:
        """Parse terms joined by &."""
        value = one()
        while tokens and tokens[0] == "&":
            tokens.pop(0)
            value = one() and value
        return value

    def one() -> bool:
        """Parse a negation, a group or a single name."""
        token = tokens.pop(0)
        if token == "!":
            return not one()
        if token == "(":
            value = either()
            tokens.pop(0)
            return value
        return truth(token)

    return either()
