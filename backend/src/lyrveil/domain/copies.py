"""The name of a copy of something that the user made: a character, a scenario or a world."""

_SUFFIX = " (copia)"


def copy_name(name: str, limit: int) -> str:
    """Returns `name` followed by " (copia)", so that the two are told apart in every list. The name is cut when the
    whole would be over `limit` characters."""
    return name[: limit - len(_SUFFIX)].rstrip() + _SUFFIX
