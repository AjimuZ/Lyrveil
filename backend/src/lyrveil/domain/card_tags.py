"""Which English tags of a card still wait for a translation of its look, and the merges that keep the user's choices
(ADR 0110).

A look field is a lockable Italian field (`hair`, `clothing`) or a named outfit (`outfits.<key>`), and holds the tags
of ADR 0035: its identity slots, the usual outfit, or the outfit's own tags. `extra` holds the free tags of the whole
look and has no Italian field. The tag record maps a look field to the digest of the text its tags belong to, so a text
that changed since then waits for new tags. A character without a record keeps the tags it has, and its texts without a
tag wait. The functions are pure; lyrveil.services.visual_profile_translation runs the translation.
"""

import hashlib
import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from lyrveil.domain.card import VisualIdentityEn, VisualProfile
from lyrveil.domain.card_locks import PROTECTED_SLOTS

EXTRA = "extra"
_USUAL_OUTFIT_FIELD = "clothing"
_OUTFIT = "outfits."

TagRecord = Mapping[str, str]


@dataclass(frozen=True)
class DraftedLook:
    """The look that an assisted draft proposed, or that a portrait drew, with the record of its tags. A card that was
    edited from it, and is not stored yet, has no record of its own: record_of_edited_draft gives it one.

    `before`, which only a portrait has, is the look as the form held it when the portrait was asked for: the form does
    not see the tags that a portrait writes, and with_drafted_tags gives them to its card. A draft brings its tags to
    the form, so it has none."""

    visual: VisualProfile
    record: TagRecord
    before: VisualProfile | None = None


@dataclass(frozen=True)
class PastLook:
    """The look of one version of a character, and what made that version: a translation, the restore of an older one,
    or a save when it is neither."""

    visual: VisualProfile
    translated: bool = False
    restored: bool = False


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


def record_of_present_tags(visual: VisualProfile) -> TagRecord:
    """Returns the record of a look that has none: the tags `visual` holds belong to its texts, and only a text without
    tags waits."""
    tags, texts = _tags(visual), look_texts(visual)
    return {field: _digest(text) for field, text in texts.items() if any(tags[field])}


def _known(visual: VisualProfile, record: TagRecord | None) -> TagRecord:
    return record_of_present_tags(visual) if record is None else record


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


def record_of_edited_draft(drafted: DraftedLook, edited: VisualProfile) -> TagRecord:
    """Returns the record of `edited`, the look of a card that the user edited from `drafted` and has not stored: a text
    that the user rewrote after the draft waits, unless the user chose its tags too."""
    return record_after_save(drafted.record, drafted.visual, edited)


def with_drafted_tags(drafted: DraftedLook, edited: VisualProfile) -> VisualProfile:
    """Returns `edited`, a look that the user edited from `drafted`, with the tags that a portrait wrote for it
    meanwhile (keep_newer_tags). record_of_edited_draft judges the look this returns, not the one in the form."""
    return edited if drafted.before is None else keep_newer_tags(drafted.before, drafted.visual, edited)


def record_after_translation(
    record: TagRecord | None, before: VisualProfile, after: VisualProfile, fields: Collection[str]
) -> TagRecord:
    """Returns the record of `after`, which holds the tags a translation wrote for `fields` over `before`, whose record
    is `record`. A field that got no tag is recorded too, so the same text is not translated again."""
    written = {field: _digest(text) for field, text in look_texts(after).items() if field in fields}
    if EXTRA in fields:
        written[EXTRA] = _digest(after.identity_en.extra)
    return {**_known(before, record), **written}


def record_after_replacement(
    record: TagRecord | None, before: VisualProfile, after: VisualProfile, own: TagRecord
) -> TagRecord:
    """Returns the record of `after`, a look with a record of its own, `own`, that takes the place of `before`, whose
    record is `record`: the look of an older version that is restored, or one that record_of_edited_draft judged.

    Unlike the tags of any other save, those it changes are no new choice: they belong to the text they were made for,
    which may not be the one beside them."""
    tags, replaced = _tags(after), _tags(before)
    kept = {field for field in tags if tags[field] == replaced.get(field)}
    current = record_after_save(record, before, after)
    return {field: digest for field, digest in current.items() if field in kept} | {
        field: digest for field, digest in own.items() if field not in kept
    }


def _with_later_signs(record: TagRecord, history: Sequence[PastLook], position: int) -> TagRecord:
    """Returns `record`, what a save alone tells of the look at `position`, with what the later versions tell of it. A
    draft is in no version, but its tags show: when a translation of the same text was the first to replace them, the
    user had rewritten that text of the draft before the save, so it waited. When a translation was the first to replace
    `extra`, the draft had written it."""
    look = history[position].visual
    tags, texts = _tags(look), look_texts(look)

    def translated_over(field: str) -> bool:
        later = next((past for past in history[position:] if _tags(past.visual).get(field) != tags.get(field)), None)
        return later is not None and later.translated and look_texts(later.visual).get(field) == texts.get(field)

    # An empty string is the digest of no text, so the field waits.
    seen = {
        field: "" if digest == _digest(texts.get(field)) and translated_over(field) else digest
        for field, digest in record.items()
    }
    return {**seen, EXTRA: _digest(look.identity_en.extra)} if translated_over(EXTRA) else seen


def record_of_version(history: Sequence[PastLook], position: int) -> TagRecord:
    """Returns the record that the look at `position` had as the current one. `history` holds the look of every version
    of the character from the first: no version stores its record, so this follows it through them.

    A translation that changed no tag left no version, so its text waits once more.
    """
    records = [_with_later_signs(record_of_present_tags(history[0].visual), history, 0)]
    for before, after in pairwise(history[: position + 1]):
        record = records[-1]
        same = [known for past, known in zip(history, records, strict=False) if past.visual == after.visual]
        if after.translated:
            fields = fields_to_translate(before.visual, record)
            records.append(record_after_translation(record, before.visual, after.visual, fields))
        elif after.restored and same:
            records.append(record_after_replacement(record, before.visual, after.visual, same[-1]))
        else:
            saved = record_after_save(record, before.visual, after.visual)
            records.append(_with_later_signs(saved, history, len(records)))
    return records[position]


def keep_newer_tags(base: VisualProfile, current: VisualProfile, saved: VisualProfile) -> VisualProfile:
    """Returns `saved` with the tags of `current` wherever it still holds those of `base`, the version the user was
    editing: tags written meanwhile are kept, and tags the user changed stay as the user left them."""
    started, now, sent = _tags(base), _tags(current), _tags(saved)
    return copy_tags(current, saved, [field for field in sent if field in now and sent[field] == started.get(field)])
