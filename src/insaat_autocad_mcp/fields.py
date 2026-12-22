"""Refuse input we would otherwise ignore, so a request never half-succeeds in silence."""

from difflib import get_close_matches


def check_fields(data, where, required=(), optional=(), hint=""):
    if not isinstance(data, dict):
        raise TypeError(f"{where}: expected named fields, got {type(data).__name__}")
    allowed = [*required, *optional]
    for key in data:
        if key not in allowed:
            close = get_close_matches(str(key), allowed, 1)
            raise ValueError(
                f"{where}: unknown field {key!r}."
                + (f" Did you mean {close[0]!r}?" if close else "")
                + f" Use {', '.join(allowed)}.{' ' + hint if hint else ''}"
            )
    missing = [key for key in required if key not in data]
    if missing:
        raise ValueError(f"{where}: missing {', '.join(missing)}")
