"""The route that reads a Character Card of another application (docs/api.md, A card of another application): the text
that a new character can be written from, and what comes with it. Nothing is stored and nothing is logged (ADR 0119).

Not in the committed OpenAPI document yet, for the reason given in lyrveil.api.conversations.
"""

import base64

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from lyrveil.api.voice import upload_form
from lyrveil.domain.ai_card import Section
from lyrveil.domain.errors import ValidationFailedError
from lyrveil.domain.exchange import MAX_IMPORT_BYTES
from lyrveil.media.ai_card_file import TOO_LARGE
from lyrveil.services.ai_card import AiCardReading, PictureState, WarningReason, read_ai_card

router = APIRouter(tags=["characters"], include_in_schema=False)

# The largest body of an upload: the file, and room for the lines around it.
MAX_CARD_BODY_BYTES = MAX_IMPORT_BYTES + 64 * 1024
_BAD_FORM = "Il file non è arrivato completo. Invialo di nuovo."


class CardWarningOut(BaseModel):
    """A part of the text to change before a character can be written from it: `minor` for children it speaks of,
    `likeness` for the likeness of a real person."""

    section: Section
    reason: WarningReason


class LeftOutOut(BaseModel):
    """What the card has and neither the text nor the model gets: instructions for the model, notes of its author, and
    how many other greetings."""

    instructions: bool
    notes: bool
    greetings: int


class CardPictureOut(BaseModel):
    """The picture of the card as the file of an avatar, without metadata."""

    media_type: str
    data_base64: str


class AiCardOut(BaseModel):
    """`text` is what the model will read, for the user to correct. `first_name` is the name that it uses for the
    character. `shortened` names the parts that were cut, `lore_entries` counts the entries that can enter the
    character's own book, and `picture` is null unless `picture_state` is `ready`."""

    name: str
    first_name: str
    text: str
    shortened: list[Section]
    warnings: list[CardWarningOut]
    left_out: LeftOutOut
    lore_entries: int
    picture_state: PictureState
    picture: CardPictureOut | None


async def card_file(request: Request) -> bytes:
    """Returns the bytes of `file` in the multipart body of `request`. Raises PayloadTooLargeError for a body past the
    limit of a card and ValidationFailedError for an incomplete form."""
    async with upload_form(request, MAX_CARD_BODY_BYTES, too_large=TOO_LARGE, incomplete=_BAD_FORM) as form:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise ValidationFailedError(_BAD_FORM)
        return await file.read()


@router.post("/characters/ai-card", response_model=AiCardOut)
async def read_character_card(request: Request, response: Response) -> AiCardOut:
    """Returns what the Character Card of a multipart body (`file`, a PNG or JSON file) gives. Saves nothing. 413 over
    64 MB, 422 `VALIDATION_ERROR` for an incomplete form, 422 `IMPORT_INVALID`, with an Italian detail that says what to
    do, for a file without a card that can be read, 422 `CONTENT_POLICY_BLOCKED` for a card whose character is a minor,
    and 422 `REAL_PERSON_REFUSED` for one with the name of somebody famous."""
    data = await card_file(request)
    answer = await run_in_threadpool(lambda: _out(read_ai_card(data)))
    response.headers["Cache-Control"] = "no-store"
    return answer


def _out(reading: AiCardReading) -> AiCardOut:
    card, picture = reading.card, reading.picture
    return AiCardOut(
        name=card.name,
        first_name=card.first_name,
        text=reading.text,
        shortened=list(card.shortened),
        warnings=[CardWarningOut(section=found.section, reason=found.reason) for found in reading.warnings],
        left_out=LeftOutOut(instructions=card.has_instructions, notes=card.has_notes, greetings=reading.greetings),
        lore_entries=reading.lore_entries,
        picture_state=reading.picture_state,
        picture=None
        if picture is None
        else CardPictureOut(
            media_type=picture.format.media_type, data_base64=base64.b64encode(picture.data).decode("ascii")
        ),
    )
