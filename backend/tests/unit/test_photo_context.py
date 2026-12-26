"""T-CON-14 without a database: the photo lines of block 4 (lyrveil/context/photo_context.py, ADR 0083). The place and
the clothes the last photo of the character shows, only what was drawn, how long each is told, and the words that
follow real time. With T-IMG-29, the line about a photo that waits for an answer (ADR 0117)."""

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from lyrveil.context.photo_context import (
    MAX_CLOTHES_CHARS,
    PHOTO_PLACE_MINUTES,
    SentPhoto,
    photo_lines,
    proposal_line,
)
from lyrveil.domain.card import CharacterCard
from lyrveil.prompts.image_scene import PREVIOUS_PHOTO_MAX_MINUTES

ROME = ZoneInfo("Europe/Rome")
NOW = datetime(2026, 11, 7, 17, 0, tzinfo=UTC)
UNTIL = (
    "Vale finché i messaggi o l'ora non dicono che sei altrove o che hai cambiato abiti. Se ne parli, usa parole tue."
)


def card(**visual: Any) -> CharacterCard:
    return CharacterCard.model_validate(
        {
            "identity": {"first_name": "Nerea", "age": 27},
            "visual": {
                "clothing": "Giacca di tela con molte tasche.",
                "usual_outfit_en": ["canvas jacket", "many pockets"],
                "outfits": [
                    {
                        "key": "festa",
                        "label": "Festa del porto",
                        "description": "Abito blu scuro, dono di {{user}}",
                        "tags_en": ["dark blue dress"],
                    }
                ],
                **visual,
            },
        }
    )


def photo(
    outfit: str = "usual",
    positive: str = "1girl, solo, canvas jacket, harbor, pier, sunset",
    minutes: float = 5,
    **scene: Any,
) -> SentPhoto:
    stored = {"location": ["Harbor", "pier"], "scene_clothing": [], **scene}
    return SentPhoto(stored, outfit, positive, NOW - timedelta(minutes=minutes))


def lines(sent: SentPhoto, character: CharacterCard | None = None, zone: ZoneInfo | None = ROME) -> tuple[str, ...]:
    return photo_lines(sent, character or card(), "Marta", NOW, zone)


def test_a_recent_photo_tells_its_place_and_the_usual_clothes_in_italian() -> None:
    assert lines(photo()) == (
        "Nella foto che hai mandato a Marta poco fa ti si vede così. "
        "Luogo: harbor, pier. Abiti: Giacca di tela con molte tasche.",
        UNTIL,
    )
    # A card without the Italian text tells the tags that were drawn, not the one a cap kept out.
    (first, _) = lines(photo(), card(clothing=""))
    assert first.endswith("Abiti: canvas jacket.")


def test_only_what_was_drawn_is_told() -> None:
    """A tag the scene filter removed is not in the positive prompt, so the user does not see it in the photo."""
    scene = photo(
        "scene", "1girl, solo, grey hoodie, bar", location=["bar", "neon city"], scene_clothing=["grey hoodie"]
    )
    assert "Luogo: bar. Abiti: grey hoodie." in lines(scene)[0]
    dressed = photo("scene", "1girl, solo, bar", location=["bar"], scene_clothing=["school uniform"])
    assert "Abiti:" not in lines(dressed)[0]
    # The usual outfit has no tag in this photo: the card says its clothes, the picture does not show them.
    undressed = photo(positive="1girl, solo, harbor")
    assert lines(undressed)[0].endswith("Luogo: harbor.")
    assert "Abiti" not in lines(undressed)[0]


def test_a_named_outfit_is_told_with_its_description_while_the_card_has_it() -> None:
    party = photo("festa", "1girl, solo, dark blue dress, harbor")
    assert "Abiti: Abito blu scuro, dono di Marta." in lines(party)[0]
    assert "Abiti" not in lines(party, card(outfits=[]))[0]


@pytest.mark.parametrize(
    ("minutes", "place", "clothes"),
    [
        (0, True, True),
        (PHOTO_PLACE_MINUTES - 1, True, True),
        (PHOTO_PLACE_MINUTES, False, True),
        (PREVIOUS_PHOTO_MAX_MINUTES, False, True),
        (PREVIOUS_PHOTO_MAX_MINUTES + 1, False, False),
        (-5, False, False),
    ],
)
@pytest.mark.parametrize("zone", [ROME, None])
def test_the_place_is_told_for_an_hour_and_the_clothes_for_six(
    minutes: int, place: bool, clothes: bool, zone: ZoneInfo | None
) -> None:
    text = "\n".join(lines(photo(minutes=minutes), zone=zone))
    assert ("Luogo:" in text, "sei altrove" in text) == (place, place)
    assert ("Abiti:" in text, "hai cambiato abiti" in text) == (clothes, clothes)


def test_the_words_follow_real_time() -> None:
    assert "Marta poco fa ti si vede così" in lines(photo(minutes=59))[0]
    assert "Marta qualche ora fa ti si vede così" in lines(photo(minutes=61))[0]
    assert lines(photo(), zone=None) == (
        "Nella foto che hai mandato a Marta ti si vede così. "
        "Luogo: harbor, pier. Abiti: Giacca di tela con molte tasche.",
        "Vale finché i messaggi non dicono che sei altrove o che hai cambiato abiti. Se ne parli, usa parole tue.",
    )


def test_a_photo_with_nothing_to_tell_adds_no_line() -> None:
    assert lines(photo("scene", "1girl, solo", location=[], scene_clothing=[])) == ()
    # An hour later the place alone is gone too.
    assert lines(photo("scene", "1girl, solo, harbor", minutes=70)) == ()


def test_a_long_description_is_one_line_cut_on_a_word() -> None:
    (first, _) = lines(photo(), card(clothing="Giacca di tela\ncon " + "molte tasche, " * 40))
    told = first.split("Abiti: ")[1]
    assert told.startswith("Giacca di tela con molte tasche, molte")
    assert len(told) <= MAX_CLOTHES_CHARS + 1
    assert told.endswith(("tasche.", "molte."))


def test_a_photo_that_waits_for_an_answer_is_told_as_not_sent() -> None:
    """T-IMG-29: the scene and the name are data, so braces in them change nothing."""
    assert proposal_line("il {molo} al tramonto", "Marta") == (
        "Hai proposto a Marta una foto: il {molo} al tramonto. Non l'hai ancora mandata: parte solo quando Marta la "
        "accetta sotto la chat. Non dire che l'hai mandata o che la stai mandando."
    )
