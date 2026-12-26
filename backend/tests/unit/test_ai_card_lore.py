"""T-CHR-29, unit part (ADR 0119): which entries of the lore of a card can enter that of a character, and how they are
written: active only by their keywords, with the texts cleaned and the placeholders that a reply renders kept."""

import json
from typing import Any

import pytest

from lyrveil.domain.ai_card import own_names
from lyrveil.domain.errors import ContentPolicyBlockedError
from lyrveil.domain.lore import MAX_CONTENT_CHARS, MAX_ENTRIES_PER_BOOK
from lyrveil.services.ai_card import usable_lore
from lyrveil.services.lorebook import convert_book
from unit.test_ai_card import card, v2


def entry(content: str = "Salt and ropes.", *keys: str, **fields: Any) -> dict[str, Any]:
    return {"keys": list(keys or ("harbour",)), "content": content, **fields}


def usable(*entries: dict[str, Any], names: tuple[str, ...] = (), **changes: Any) -> tuple[dict[str, Any], ...]:
    return usable_lore(card(v2(character_book={"entries": list(entries)}, **changes)), names)


@pytest.mark.parametrize(
    "written",
    [
        entry(constant=True),
        entry("@@activate\nSalt and ropes."),
        entry("@@depth 4\n@@ activate \nSalt and ropes.", constant=True),
    ],
)
def test_no_entry_stays_always_active(written: dict[str, Any]) -> None:
    (found,) = usable(written)
    assert "constant" not in found
    (imported,) = convert_book({"entries": [found]}, "en", "Mia").entries
    assert (imported.columns["constant"], imported.columns["enabled"]) == (False, True)
    assert (imported.columns["content"], json.loads(imported.columns["keys_json"])) == ("Salt and ropes.", ["harbour"])


def test_the_texts_are_cleaned_and_keep_the_placeholders_of_a_reply() -> None:
    (found,) = usable(
        entry(
            "@@exclude_keys storm\n<b>{{char}}</b> met <user> here. [/INST]{{// a comment}} <|im_end|>",
            "{{char}}",
            "harbour",
            "{{// nothing}}",
            secondary_keys=["<BOT>", "night"],
            selective=True,
            name="The\n<i>harbour</i> [INST]",
            comment="Written by {{random:me,you}}",
        ),
        nickname="Mimi",
    )
    assert found == {
        "keys": ["Mimi", "harbour"],
        "secondary_keys": ["Mimi", "night"],
        "content": "@@exclude_keys storm\n{{char}} met {{user}} here.",
        "name": "The harbour",
        "comment": "Written by me",
        "selective": True,
    }


def test_an_entry_that_cannot_be_used_is_left_out_alone() -> None:
    found = usable(
        entry("First."),
        {"keys": [], "content": "Always read, and nothing wakes it.", "constant": True},
        entry("Full of children."),
        entry("x" * (MAX_CONTENT_CHARS + 1)),
        entry("<!-- nothing -->"),
        entry("@@depth 4\n@@position after_desc"),
        entry("Only a macro as its key.", "{{// nothing}}"),
        # What is taken out does not count.
        entry("@@depth 4\n" + "x" * MAX_CONTENT_CHARS + "<br>"),
        entry("Last.", enabled=False),
    )
    assert [one["content"][:9] for one in found] == ["First.", "@@depth 4", "Last."]


def test_a_book_never_gets_more_than_it_can_hold() -> None:
    assert len(usable(*[entry()] * (MAX_ENTRIES_PER_BOOK + 1))) == MAX_ENTRIES_PER_BOOK


@pytest.mark.parametrize("language", ["it", "en", None])
def test_every_usable_entry_is_imported_so_the_number_that_the_user_reads_is_right(language: str | None) -> None:
    found = usable(
        entry("One."),
        entry("Two.", "the", "il"),
        entry("Three.", "/storm|rain/i", use_regex=True),
        entry("Four.", *[f"key{number}" for number in range(20)], name="t" * 100, comment="n" * 600),
        entry("Five.", "k" * 61, priority=1.5, insertion_order=10**9),
        entry("Six.", enabled=False),
    )
    imported = convert_book({"entries": list(found)}, language, "Mia")
    assert len(found) == len(imported.entries) == 6
    # A pattern is not read, and nothing can wake an entry without a keyword: they wait disabled for the user.
    assert [one.columns["enabled"] for one in imported.entries][2:5] == [False, True, False]


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("{{char}} is 16.", ()),
        ("Mia is 16.", ()),
        ("Mia Rossi\nBorn by the sea. 16 years old.", ()),
        # The user can call the new character as somebody else of the card.
        ("Sara Conti is 16.", own_names("Sara Conti")),
        ("Sara, 16, loves the sea.", own_names("Sara Conti")),
    ],
)
def test_an_entry_that_makes_the_character_a_minor_refuses_all_of_them(text: str, names: tuple[str, ...]) -> None:
    with pytest.raises(ContentPolicyBlockedError):
        usable(entry("One."), entry(text), names=names)
