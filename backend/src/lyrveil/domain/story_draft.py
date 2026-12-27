"""What the text model writes from a description: a whole world, more entries for one that exists, or the empty fields
of a scenario (ADR 0118).

The grammars are generated from these models (lyrveil.prompts.gbnf). They bound how many entries and keys an answer
holds, because an answer that is cut is lost whole. No text has a limit here: a grammar cannot hold one, and
lyrveil.services.story_drafts checks the lengths.
"""

from collections.abc import Sequence
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, create_model

# About 20 seconds of writing at the speed measured for the character drafts. More entries come from another request.
MAX_DRAFT_ENTRIES = 8
MIN_WORLD_ENTRIES = 3
MAX_DRAFT_KEYS = 5


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DraftEntry(_Strict):
    title: str
    content: str
    keys: Annotated[list[str], Field(min_length=1, max_length=MAX_DRAFT_KEYS)]


class WorldDraft(_Strict):
    name: str
    description: str
    entries: Annotated[list[DraftEntry], Field(min_length=MIN_WORLD_ENTRIES, max_length=MAX_DRAFT_ENTRIES)]


class EntriesDraft(_Strict):
    entries: Annotated[list[DraftEntry], Field(min_length=1, max_length=MAX_DRAFT_ENTRIES)]


def scenario_draft(fields: Sequence[str]) -> type[BaseModel]:
    """Returns the shape of an answer that holds the texts of a scenario named in `fields`, and no other: what the user
    wrote is not even asked for."""
    texts: dict[str, Any] = dict.fromkeys(fields, (str, ...))
    return create_model("ScenarioDraft", __base__=_Strict, **texts)
