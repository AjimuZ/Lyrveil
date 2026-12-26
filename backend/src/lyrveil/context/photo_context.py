"""The photo lines of block 4 in Italian (ADR 0083; docs/prompting.md, Block 4): the place and the clothes of the last
photo that shows the character, from the row of the image, and the photo it has offered and not sent (ADR 0117), with no
database and no runtime.

They tell what the photo shows and leave the last word to the messages, since they stand nearer to the reply than the
message that may say "sono uscita". Only what was drawn is told: a tag that the scene filter or a cap kept out of the
prompt never appears. Pure: the same photo, card, names and instant give the same text.
"""

import textwrap
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Any

from lyrveil.context.chat_words import words_for
from lyrveil.context.time_context import elapsed_human
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.card_placeholders import render_text
from lyrveil.images.sanitizer import sanitize_tag
from lyrveil.prompts.image_scene import PREVIOUS_PHOTO_MAX_MINUTES, SCENE_OUTFIT, USUAL_OUTFIT

# The place is told for less than an hour, the clothes as long as the next photo starts from this one
# (PREVIOUS_PHOTO_MAX_MINUTES): people move sooner than they change, and an old place would call back a character that
# said it went out.
PHOTO_PLACE_MINUTES = 60
# The Italian description of an outfit has no maximum in the card, and these lines are never reduced.
MAX_CLOTHES_CHARS = 200

# It follows the words that say where the photo was sent (lyrveil.context.chat_words).
PHOTO_LINE = "{photo}{when} ti si vede così. {shown}"
# The place and the clothes the photo model drew are English tags, hence the last sentence.
UNTIL_LINE = "Vale finché {source} non dicono che {changes}. Se ne parli, usa parole tue."
# The card under the chat is no message, so without this line the character would not understand a written yes. It is
# read only where a text is written: a message that takes the offer (lyrveil.images.offer_answer) gets the photo and no
# text. So it says without a condition that nothing has been sent, also after the user has asked for it.
PROPOSAL_LINE = (
    "Hai proposto a {user} una foto: {scene}. Non l'hai ancora mandata: parte solo quando {user} la accetta sotto la "
    "chat. Non dire che l'hai mandata o che la stai mandando."
)


@dataclass(frozen=True)
class SentPhoto:
    """The last photo of the character as its image row holds it: the stored scene, the outfit that was drawn
    (`outfit_key`), the positive prompt and when its message was sent, an aware time."""

    scene: Mapping[str, Any]
    outfit_key: str
    positive: str
    sent_at: datetime


def _drawn(tags: Iterable[object], positive: str) -> list[str]:
    """Returns the tags that the positive prompt holds, as it writes them, in order and each once."""
    held = set(positive.split(", "))
    clean = dict.fromkeys(sanitize_tag(str(tag)) for tag in tags)
    return [tag for tag in clean if tag and tag in held]


def _clothes(photo: SentPhoto, card: CharacterCard, user_name: str) -> str:
    """Returns what the character wears in the photo, or "" when the photo was not drawn with clothes the card or the
    scene names: the scene's own tags for a "scene" outfit, else the card's Italian text of the outfit, or its tags
    when it has no text. An outfit no longer on the card, or whose tags changed since, gives ""."""
    if photo.outfit_key == SCENE_OUTFIT:
        return ", ".join(_drawn(photo.scene.get("scene_clothing") or (), photo.positive))
    described: str = ""
    tags: Sequence[str] = ()
    if photo.outfit_key == USUAL_OUTFIT:
        described, tags = card.visual.clothing, card.visual.usual_outfit_en
    for outfit in card.visual.outfits:
        if outfit.key == photo.outfit_key:
            described, tags = outfit.description, outfit.tags_en
    drawn = _drawn(tags, photo.positive)
    if not drawn:
        return ""
    text = render_text(described, card.identity.first_name, user_name) or ", ".join(drawn)
    return textwrap.shorten(text, MAX_CLOTHES_CHARS, placeholder="").rstrip(" .,;:")


def photo_lines(
    photo: SentPhoto,
    card: CharacterCard,
    user_name: str,
    now: datetime,
    zone: tzinfo | None,
    company: Sequence[CharacterCard] = (),
) -> tuple[str, ...]:
    """Returns the photo lines of block 4 for a reply written at `now`, or () when the photo has nothing to tell.

    The first line tells the place (its location tags) while the photo is less than PHOTO_PLACE_MINUTES old and the
    clothes up to PREVIOUS_PHOTO_MAX_MINUTES; the second says until when they hold. `card` is the stored card, whose
    placeholders are rendered here with `user_name`. `zone` is LYRVEIL_TZ while `chat.real_time` is on, and the lines
    then say how long ago the photo was sent and let the hour count as a change; with None they do neither. The age is
    the clock's in both cases. No word depends on the character's gender. With `company`, the cards of the other members
    of a group, the photo was sent to the group.
    """
    minutes = int((now - photo.sent_at).total_seconds() // 60)
    if not 0 <= minutes <= PREVIOUS_PHOTO_MAX_MINUTES:
        return ()
    place = ", ".join(_drawn(photo.scene.get("location") or (), photo.positive))
    if minutes >= PHOTO_PLACE_MINUTES:
        place = ""
    clothes = _clothes(photo, card, user_name)
    if not place and not clothes:
        return ()
    shown = [*([f"Luogo: {place}."] if place else []), *([f"Abiti: {clothes}."] if clothes else [])]
    changes = [*(["sei altrove"] if place else []), *(["hai cambiato abiti"] if clothes else [])]
    elapsed = "" if zone is None else elapsed_human(now, photo.sent_at, zone)
    return (
        PHOTO_LINE.format(
            photo=words_for(company).photo.format(user=user_name),
            when=f" {elapsed}" if elapsed else "",
            shown=" ".join(shown),
        ),
        UNTIL_LINE.format(
            source="i messaggi" if zone is None else "i messaggi o l'ora", changes=" o che ".join(changes)
        ),
    )


def proposal_line(scene: str, user_name: str) -> str:
    """Returns the line about a photo that waits for the user's answer. `scene` is what it would show, a noun phrase on
    one line without a final period (lyrveil.services.image_proposal_decision.clean_scene)."""
    return PROPOSAL_LINE.format(user=user_name, scene=scene)
