"""The shape of a `lorebook_v3` file's `data` and the JSON checks its reader needs (ADR 0049, Import and export).

Pure: no database, no setting, no other layer. lyrveil.services.lorebook validates a file against LorebookData, bounds
its nesting with depth_over, names a refused field with join_path and passes every string from texts_of to the content
guard. The model is also the shape of the `character_book` that migration 0023 converted.
"""

import re
from collections.abc import Iterator
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict

MAX_JSON_DEPTH = 64

# A base64 data URI and nothing else; such a string is an embedded file, not text, so texts_of skips it. A string that
# merely starts with "data:" is still yielded.
_DATA_URI = re.compile(r"data:[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+(?:;[A-Za-z0-9.+=-]+)*;base64,[A-Za-z0-9+/]*={0,2}")


def _empty_text(value: object) -> object:
    return "" if value is None else value


def _empty_list(value: object) -> object:
    return [] if value is None else value


def _empty_object(value: object) -> object:
    return {} if value is None else value


# Writers often leave a field null; it reads as empty. Any other wrong type is refused.
Text = Annotated[str, BeforeValidator(_empty_text)]
TextList = Annotated[list[str], BeforeValidator(_empty_list)]
Extensions = Annotated[dict[str, Any], BeforeValidator(_empty_object)]


class _Open(BaseModel):
    """Unknown fields are kept: the format forbids destroying them, and an export writes them back."""

    model_config = ConfigDict(extra="allow", frozen=True)


class LorebookEntry(_Open):
    """An entry of a lorebook, with the fields whose type the import relies on; the rest stays in `model_extra`."""

    keys: TextList = []
    secondary_keys: TextList = []
    content: Text = ""
    name: Text = ""
    comment: Text = ""
    enabled: bool = True
    extensions: Extensions = {}


class LorebookData(_Open):
    """The `data` of a `lorebook_v3` file. Validating against it only checks the types of the known fields;
    lyrveil.services.lorebook converts the raw object."""

    name: Text = ""
    description: Text = ""
    entries: Annotated[list[LorebookEntry], BeforeValidator(_empty_list)] = []
    extensions: Extensions = {}


def depth_over(value: object, limit: int) -> bool:
    """True when `value` nests objects and arrays more than `limit` levels deep; the top-level container is level 1.
    Iterative, so a deep value cannot exhaust the stack."""
    stack: list[tuple[object, int]] = [(value, 1)]
    while stack:
        item, level = stack.pop()
        if isinstance(item, dict):
            children: list[Any] = list(item.values())
        elif isinstance(item, list):
            children = item
        else:
            continue
        if level > limit:
            return True
        stack.extend((child, level + 1) for child in children)
    return False


def join_path(prefix: str, location: tuple[int | str, ...]) -> str:
    """Returns the source path of a validation error's `location` below `prefix`: members read `a.b`, items `a[3]`."""
    path = prefix
    for part in location:
        if isinstance(part, int):
            path += f"[{part}]"
        else:
            path = f"{path}.{part}" if path else part
    return path


def texts_of(value: object, path: str) -> Iterator[tuple[str, str]]:
    """Yields the source path and the value of every string below `value`, in file order, except base64 data URIs.
    Object members read `a.b`, array items `a[3]`. Keys are not yielded: no key reaches a prompt."""
    if isinstance(value, str):
        if not _DATA_URI.fullmatch(value):
            yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from texts_of(item, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from texts_of(item, f"{path}[{index}]")
