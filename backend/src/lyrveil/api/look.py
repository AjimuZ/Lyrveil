"""Routes of the look from a picture (docs/api.md, The look from a picture): whether a picture can be read now, and the
words that one proposes for the card of a character. Nothing is stored and nothing is logged (ADR 0116).

Not in the committed OpenAPI document yet, for the reason given in lyrveil.api.conversations.
"""

from typing import get_args

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from starlette.datastructures import UploadFile

from lyrveil.api.voice import upload_form
from lyrveil.domain.errors import ValidationFailedError
from lyrveil.images.look import OUTFIT_SLOT, Look, LookField, LookLanguage, People
from lyrveil.media.images import MAX_UPLOAD_BYTES, TOO_LARGE_BYTES
from lyrveil.services.look_reading import ReadingState, look_of_picture, reading_state

router = APIRouter(tags=["characters"], include_in_schema=False)

# The largest body of an upload: the picture, and room for the other field and the lines between the parts.
MAX_LOOK_BODY_BYTES = MAX_UPLOAD_BYTES + 64 * 1024
_BAD_FORM = "L'immagine non è arrivata completa. Inviala di nuovo."
_NO_STORE = {"Cache-Control": "no-store"}


class LookStateOut(BaseModel):
    """`state` tells whether a picture can be read now: `ready`, `missing` when the model was not downloaded, or
    `unavailable` when its service is off, fails or does not answer in time."""

    state: ReadingState


class LookIdentityOut(BaseModel):
    """The slots of the card that a picture can fill, with tags of the vocabulary. A slot that was not read is null or
    empty."""

    hair_color: str | None
    hair_length: str | None
    hairstyle: list[str]
    eye_color: str | None
    skin: str | None
    face: list[str]
    marks: list[str]
    accessories: list[str]


class LookVisualOut(BaseModel):
    """The part of a card's `visual` that a picture can fill. The text of a field that was not read is empty."""

    hair: str
    eyes: str
    face: str
    distinctive_marks: str
    accessories: str
    clothing: str
    identity_en: LookIdentityOut
    usual_outfit_en: list[str]


class LookOut(BaseModel):
    """`people` is how many people the picture shows; only a picture of one proposes anything. `fields` names the fields
    of `visual` that were read, in the order of the card."""

    people: People
    fields: list[LookField]
    visual: LookVisualOut


def _look(look: Look) -> LookOut:
    def one(slot: str) -> str | None:
        return next(iter(look.tags.get(slot, ())), None)

    def several(slot: str) -> list[str]:
        return list(look.tags.get(slot, ()))

    return LookOut(
        people=look.people,
        fields=list(look.texts),
        visual=LookVisualOut(
            hair=look.texts.get("hair", ""),
            eyes=look.texts.get("eyes", ""),
            face=look.texts.get("face", ""),
            distinctive_marks=look.texts.get("distinctive_marks", ""),
            accessories=look.texts.get("accessories", ""),
            clothing=look.texts.get("clothing", ""),
            identity_en=LookIdentityOut(
                hair_color=one("hair_color"),
                hair_length=one("hair_length"),
                hairstyle=several("hairstyle"),
                eye_color=one("eye_color"),
                skin=one("skin"),
                face=several("face"),
                marks=several("marks"),
                accessories=several("accessories"),
            ),
            usual_outfit_en=several(OUTFIT_SLOT),
        ),
    )


@router.get("/look", response_model=LookStateOut)
async def read_look_state(request: Request, response: Response) -> LookStateOut:
    """Returns whether a picture can be read now. Always answers 200, within a few seconds: a model that was never
    downloaded and a service that is off are normal states."""
    response.headers.update(_NO_STORE)
    return LookStateOut(state=await reading_state(request.app.state.picture_reader))


@router.post("/look", response_model=LookOut)
async def read_look_of_picture(request: Request, response: Response) -> LookOut:
    """Returns what the picture of a multipart body (`picture`, a PNG, JPEG or WebP file, and `language`, `it` or `en`)
    proposes for the look of a character, as texts in that language and English tags. Saves nothing. 413 over 15 MB or
    8192 x 8192 pixels, 415 for any other file, 422 for an incomplete form, 422 `LOOK_PICTURE_REFUSED` for a picture
    that cannot be used for a character, and 503 `LOOK_MODEL_MISSING` or `LOOK_UNAVAILABLE` when nothing read it."""
    data, declared_type, language = await _upload(request)
    look = await look_of_picture(request.app.state.picture_reader, data, declared_type, language)
    response.headers.update(_NO_STORE)
    return _look(look)


async def _upload(request: Request) -> tuple[bytes, str | None, LookLanguage]:
    """Returns the bytes of the picture, the media type it came with and the language of the form."""
    async with upload_form(request, MAX_LOOK_BODY_BYTES, too_large=TOO_LARGE_BYTES, incomplete=_BAD_FORM) as form:
        picture = form.get("picture")
        language = next((known for known in get_args(LookLanguage) if known == form.get("language")), None)
        if not isinstance(picture, UploadFile) or language is None:
            raise ValidationFailedError(_BAD_FORM)
        return await picture.read(), picture.content_type, language
