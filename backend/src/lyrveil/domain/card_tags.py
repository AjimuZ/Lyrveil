"""Which English tags of a card still wait for a translation of its look, and the merges that keep the user's choices
(ADR 0110).

A look field is a lockable Italian field (`hair`, `clothing`) or a named outfit (`outfits.<key>`), and holds the tags
of ADR 0035: its identity slots, the usual outfit, or the outfit's own tags. `extra` holds the free tags of the whole
look and has no Italian field. The tag record maps a look field to the digest of the text its tags belong to, so a text
that changed since then waits for new tags. A character without a record keeps the tags it has, or waits for all of them
when it has none. The functions are pure; lyrveil.services.visual_profile_translation runs the translation.
"""

import hashlib
import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any

from lyrveil.domain.card import VisualIdentityEn, VisualProfile
from lyrveil.domain.card_locks import PROTECTED_SLOTS

EXTRA = "extra"
_USUAL_OUTFIT_FIELD = "clothing"
_OUTFIT = "outfits."

TagRecord = Mapping[str, str]


@dataclass(frozen=True)
class DraftedLook:
    """The look that an assisted draft proposed, with the record of its tags. A card that was edited from it, and is not
    stored yet, has no record of its own: record_after_save(record, visual, the edited look) gives it one."""

    visual: VisualProfile
    record: TagRecord


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()[:16]


_NO_TEXT = _digest("")


def look_texts(visual: VisualProfile) -> dict[str, str]:
    """Returns the Italian text of each look field, in card order. An outfit's text is its description, or its label
    when it has none, so renaming a described outfit asks for no new tags."""
    texts: dict[str, str] = {field: getattr(visual, field) for field in PROTECTED_SLOTS}
    return texts | {f"{_OUTFIT}{outfit.key}": outfit.description or outfit.label for outfit in visual.outfits}


def _tags(visual: VisualProfile) -> dict[str, list[Any]]:
    """The tags of each look field and of `extra`: comparable, and with no true item when the field has no tag."""
    slots = visual.identity_en
    tags: dict[str, list[Any]] = {
        field: [getattr(slots, slot) for slot in protected] for field, protected in PROTECTED_SLOTS.items()
    }
    tags[_USUAL_OUTFIT_FIELD] = visual.usual_outfit_en
    tags |= {f"{_OUTFIT}{outfit.key}": outfit.tags_en for outfit in visual.outfits}
    tags[EXTRA] = slots.extra
    return tags


def has_tags(visual: VisualProfile) -> bool:
    """Whether `visual` holds any English tag of the look, `extra` included."""
    return any(any(tags) for tags in _tags(visual).values())


def copy_tags(source: VisualProfile, target: VisualProfile, fields: Collection[str]) -> VisualProfile:
    """Returns `target` with the tags of `fields` as `source` holds them. An outfit that either lacks is left out."""
    slots = {slot: getattr(source.identity_en, slot) for field in fields for slot in PROTECTED_SLOTS.get(field, ())}
    if EXTRA in fields:
        slots[EXTRA] = source.identity_en.extra
    outfit_tags = {outfit.key: outfit.tags_en for outfit in source.outfits if f"{_OUTFIT}{outfit.key}" in fields}
    changes: dict[str, Any] = {
        "identity_en": target.identity_en.model_copy(update=slots),
        "outfits": [
            outfit.model_copy(update={"tags_en": outfit_tags[outfit.key]}) if outfit.key in outfit_tags else outfit
            for outfit in target.outfits
        ],
    }
    if _USUAL_OUTFIT_FIELD in fields:
        changes["usual_outfit_en"] = source.usual_outfit_en
    return target.model_copy(update=changes)


def without_tags(visual: VisualProfile) -> VisualProfile:
    """Returns `visual` with no English tag of the look."""
    outfits = [outfit.model_copy(update={"tags_en": []}) for outfit in visual.outfits]
    return visual.model_copy(update={"identity_en": VisualIdentityEn(), "usual_outfit_en": [], "outfits": outfits})


def _known(visual: VisualProfile, record: TagRecord | None) -> TagRecord:
    if record is not None:
        return record
    return {field: _digest(text) for field, text in look_texts(visual).items()} if has_tags(visual) else {}


def fields_to_translate(visual: VisualProfile, record: TagRecord | None) -> list[str]:
    """Returns the look fields whose tags a translation of `visual` must write, `extra` last; empty when none waits.

    A field waits when its text is not the one of `record`; a text the user emptied waits too, to lose its tags. A
    locked field never waits. When a field waits and the card has no tag at all, every unlocked field is returned,
    since a text may name what another field is for. `extra` comes with them while it is empty or still what the last
    translation wrote, and never for emptied texts alone.
    """
    known, texts = _known(visual, record), look_texts(visual)
    unlocked = [field for field in texts if field not in visual.locked_fields]
    waiting = [field for field in unlocked if known.get(field, _NO_TEXT) != _digest(texts[field])]
    if not any(texts[field] for field in waiting):
        return waiting
    if not has_tags(visual):
        waiting = unlocked
    extra, written = visual.identity_en.extra, known.get(EXTRA)
    free = not extra if written is None else written == _digest(extra)
    return [*waiting, EXTRA] if free else waiting


def record_of_present_tags(visual: VisualProfile) -> TagRecord:
    """Returns the record under which the tags `visual` holds belong to its texts, and only a text without tags
    waits."""
    tags, texts = _tags(visual), look_texts(visual)
    return {field: _digest(text) for field, text in texts.items() if any(tags[field])}


def record_after_save(record: TagRecord | None, before: VisualProfile, after: VisualProfile) -> TagRecord:
    """Returns the record of `after`, which a save put in place of `before`, whose record is `record`.

    Tags that the save changed are the user's choice for the text beside them, also when it emptied them and left the
    text alone. Tags it did not change still belong to the text they were made for. A look saved with no tag at all
    waits for all of them.
    """
    if not has_tags(after):
        return {}
    known, old_texts, old_tags, tags = _known(before, record), look_texts(before), _tags(before), _tags(after)
    saved = {EXTRA: known[EXTRA]} if EXTRA in known else {}
    for field, text in look_texts(after).items():
        if tags[field] != old_tags.get(field) and (any(tags[field]) or text == old_texts.get(field)):
            saved[field] = _digest(text)
        elif field in known:
            saved[field] = known[field]
    return saved


def record_after_translation(
    record: TagRecord | None, before: VisualProfile, after: VisualProfile, fields: Collection[str]
) -> TagRecord:
    """Returns the record of `after`, which holds the tags a translation wrote for `fields` over `before`, whose record
    is `record`. A field that got no tag is recorded too, so the same text is not translated again."""
    written = {field: _digest(text) for field, text in look_texts(after).items() if field in fields}
    if EXTRA in fields:
        written[EXTRA] = _digest(after.identity_en.extra)
    return {**_known(before, record), **written}


def keep_newer_tags(base: VisualProfile, current: VisualProfile, saved: VisualProfile) -> VisualProfile:
    """Returns `saved` with the tags of `current` wherever it still holds those of `base`, the version the user was
    editing: tags written meanwhile are kept, and tags the user changed stay as the user left them."""
    started, now, sent = _tags(base), _tags(current), _tags(saved)
    return copy_tags(current, saved, [field for field in sent if field in now and sent[field] == started.get(field)])
