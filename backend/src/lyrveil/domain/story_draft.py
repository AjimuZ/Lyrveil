"""What the text model writes for a world from a description: a whole world, or more entries for one that exists (ADR
0118).

The grammars are generated from these models (lyrveil.prompts.gbnf). They bound how many entries and keys an answer
holds, because an answer that is cut is lost whole. No text has a limit here: a grammar cannot hold one, and
lyrveil.services.story_drafts cuts or leaves out what is too long instead of asking for everything again.
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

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
