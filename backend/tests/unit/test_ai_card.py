"""T-CHR-26: the reader of a Character Card of another application (ADR 0119). Which files hold a card and which one
wins, what a wrong file is told, the fields that read as empty, the limits of size, depth and length, the name behind
`{{char}}`, and what is taken out of a text: macros, page code, the marks of every prompt format and of the prompt
itself, and the notices to the readers."""

import base64
import json
import struct
import zlib
from typing import Any

import pytest

from lyrveil.catalog import TextTemplate
from lyrveil.domain.ai_card import (
    LIMITS,
    MAX_TEXT_CHARS,
    AiCard,
    Section,
    as_text,
    clean_text,
    cut,
    first_name,
    join_thousands,
    lore_entries,
    read_card,
    without_notices,
)
from lyrveil.domain.errors import DomainError, ImportInvalidError, PayloadTooLargeError
from lyrveil.domain.exchange import MAX_IMPORT_BYTES
from lyrveil.media import ai_card_file
from lyrveil.media.ai_card_file import MAX_JSON_BYTES, read_card_file
from lyrveil.media.character_picture import CHUNK_KEYWORD, write_picture
from lyrveil.policy.allowed import CARD_NOTICES
from lyrveil.prompts.formatter import formatter_for
from unit.test_character_picture import chunk, chunk_kinds, image, itxt, with_chunks

FIELDS: dict[str, Any] = {
    "name": "Mia Rossi",
    "description": "Mia is 24 and runs a small bookshop.",
    "personality": "calm, ironic",
    "scenario": "It rains outside the shop.",
    "first_mes": "*Mia looks up.* Hello, {{user}}.",
    "mes_example": "<START>\n{{user}}: Hi\n{{char}}: Hey.",
}


def v2(**changes: Any) -> dict[str, Any]:
    return {"spec": "chara_card_v2", "spec_version": "2.0", "data": {**FIELDS, **changes}}


def v3(**changes: Any) -> dict[str, Any]:
    return {"spec": "chara_card_v3", "spec_version": "3.0", "data": {**FIELDS, **changes}}


def as_json(raw: object) -> bytes:
    return json.dumps(raw).encode()


def as_chunk(raw: object, keyword: str = "chara") -> bytes:
    return chunk(b"tEXt", keyword.encode() + b"\0" + base64.b64encode(as_json(raw)))


def card(raw: dict[str, Any]) -> AiCard:
    found = read_card(raw)
    assert found is not None
    return found


def refusal(data: bytes) -> DomainError:
    with pytest.raises((ImportInvalidError, PayloadTooLargeError)) as raised:
        read_card_file(data)
    return raised.value


# The files


@pytest.mark.parametrize("raw", [FIELDS, v2(), v3()], ids=["V1", "V2", "V3"])
def test_the_three_versions_read_the_same_from_json_and_from_a_png(raw: dict[str, Any]) -> None:
    keyword = "ccv3" if raw.get("spec") == "chara_card_v3" else "chara"
    plain = read_card_file(as_json(raw))
    drawn = read_card_file(with_chunks(image(), as_chunk(raw, keyword)))
    assert plain.card == drawn.card
    assert plain.card.name == "Mia Rossi"
    assert plain.picture is None
    assert as_text(plain.card) == (
        "Name: Mia Rossi\n\n"
        "Description:\nMia is 24 and runs a small bookshop.\n\n"
        "Personality:\ncalm, ironic\n\n"
        "Scenario:\nIt rains outside the shop.\n\n"
        "First message:\n*Mia looks up.* Hello, {{user}}.\n\n"
        "Example messages:\n{{user}}: Hi\nMia: Hey."
    )


def test_a_json_file_may_start_with_a_byte_order_mark_and_blanks() -> None:
    assert read_card_file(b"\xef\xbb\xbf \r\n" + as_json(v2())).card.name == "Mia Rossi"


def test_the_picture_comes_without_any_text_chunk() -> None:
    data = with_chunks(image(), as_chunk(v2()), chunk(b"tEXt", b"parameters\0a prompt"), itxt(b"x", keyword="XML"))
    picture = read_card_file(data + b"after the end").picture
    assert picture is not None
    assert set(chunk_kinds(picture)) == {b"IHDR", b"IDAT", b"IEND"}
    assert picture == image()


def test_a_v3_chunk_wins_wherever_it_stands_and_a_broken_one_does_not_spoil_the_other() -> None:
    old, new = as_chunk(v2(name="Old")), as_chunk(v3(name="New"), "ccv3")
    assert read_card_file(with_chunks(image(), old, new)).card.name == "New"
    assert read_card_file(with_chunks(image(), new, old)).card.name == "New"
    for broken in (b"ccv3\0%%%", b"ccv3\0" + base64.b64encode(b"{]"), b"ccv3\0" + base64.b64encode(b"{}"), b"ccv3"):
        assert read_card_file(with_chunks(image(), chunk(b"tEXt", broken), old)).card.name == "Old"
    # The first good one of a keyword is read too.
    assert read_card_file(with_chunks(image(), chunk(b"tEXt", b"chara\0%"), old)).card.name == "Old"


def test_base64_in_lines_without_its_padding_and_plain_json_are_read() -> None:
    written = base64.b64encode(as_json(v2(name="Mia Ross")))
    assert written.endswith(b"=")
    lines = b"\r\n ".join(written.rstrip(b"=")[start : start + 60] for start in range(0, len(written), 60))
    for text in (lines, as_json(v2(name="Mia Ross"))):
        assert read_card_file(with_chunks(image(), chunk(b"tEXt", b"Chara\0" + text))).card.name == "Mia Ross"


def test_a_card_that_an_image_editor_wrote_as_another_text_chunk_is_read() -> None:
    written = base64.b64encode(as_json(v2()))
    for rewritten in (
        chunk(b"zTXt", b"chara\0\0" + zlib.compress(written)),
        itxt(written, compressed=True, keyword="chara"),
        itxt(written, compressed=False, keyword="chara"),
    ):
        assert read_card_file(with_chunks(image(), rewritten)).card.name == "Mia Rossi"


def cut_short() -> bytes:
    return with_chunks(image(), as_chunk(v2()))[:-20]


def wrong_crc() -> bytes:
    data = bytearray(with_chunks(image(), as_chunk(v2())))
    data[data.index(b"chara") + 10] ^= 1
    return bytes(data)


def bomb() -> bytes:
    zeros = zlib.compress(b"0" * (MAX_IMPORT_BYTES + 10), 9)
    return with_chunks(image(), chunk(b"zTXt", b"chara\0\0" + zeros))


@pytest.mark.parametrize(
    ("data", "detail"),
    [
        (cut_short(), "è danneggiata"),
        (wrong_crc(), "è danneggiata"),
        (bomb(), "è danneggiata"),
        (with_chunks(image(), chunk(b"tEXt", b"chara\0%%%")), "è danneggiata"),
        (with_chunks(image(), chunk(b"zTXt", b"chara\0\0not zlib")), "è danneggiata"),
        (with_chunks(image(), chunk(b"iTXt", b"chara\0\2")), "è danneggiata"),
        (image(), "non c'è una card"),
        (with_chunks(image(), chunk(b"tEXt", b"parameters\0a prompt")), "non c'è una card"),
        (image("JPEG"), "non c'è una card"),
        (image("WEBP"), "non c'è una card"),
        (b"PK\x03\x04card.json", "CHARX"),
        (b"PK\x05\x06" + bytes(18), "CHARX"),
        (write_picture(image(), {"format": CHUNK_KEYWORD}), "personaggio di Lyrveil"),
        (as_json({"format": CHUNK_KEYWORD, "format_version": 1, "character": {}}), "personaggio di Lyrveil"),
        (b'{"name": "Mia"', "è danneggiata"),
        (b'{"name": "Mi\xff"}', "è danneggiata"),
        (b"", "non è una character card"),
        (b"GIF89a", "non è una character card"),
        (b'["chara_card_v2"]', "non è una character card"),
        (as_json({"spec": "chara_card_v2", "data": {}}), "non è una character card"),
        (as_json({"spec": "lorebook_v3", "data": {**FIELDS, "entries": []}}), "non è una character card"),
    ],
)
def test_a_file_without_a_card_says_what_to_do(data: bytes, detail: str) -> None:
    refused = refusal(data)
    assert refused.code == "IMPORT_INVALID"
    assert detail in refused.detail


def test_a_file_over_64_mb_and_a_json_over_32_mb_are_refused_before_they_are_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert refusal(bytes(MAX_IMPORT_BYTES + 1)).code == "PAYLOAD_TOO_LARGE"
    data = as_json(v2())
    monkeypatch.setattr(ai_card_file, "MAX_JSON_BYTES", len(data) - 1)
    assert refusal(data).code == "PAYLOAD_TOO_LARGE"
    # Inside a picture it is one more chunk that cannot be read.
    assert "danneggiata" in refusal(with_chunks(image(), as_chunk(v2()))).detail
    assert MAX_JSON_BYTES < MAX_IMPORT_BYTES


def nested(levels: int) -> bytes:
    """A card with a list in it, `levels` deep with the two objects around it."""
    lists = levels - 2
    return as_json(v2()).replace(b'"name":', b'"deep": ' + b"[" * lists + b"]" * lists + b', "name":')


def test_a_card_nests_at_most_64_levels() -> None:
    assert read_card_file(nested(64)).card.name == "Mia Rossi"
    for levels in (65, 1_000_000):
        assert "danneggiata" in refusal(nested(levels)).detail


def test_what_json_does_not_have_reads_as_nothing() -> None:
    entry = b'{"keys": ["sea"], "content": "Salt.", "priority": NaN, "insertion_order": 3}'
    data = as_json(v2(character_book=None)).replace(b"null", b'{"entries": [' + entry + b"]}")
    assert read_card_file(data).card.lore == (
        {"keys": ["sea"], "secondary_keys": [], "content": "Salt.", "name": "", "comment": "", "insertion_order": 3},
    )


@pytest.mark.parametrize(
    ("assets", "expected"),
    [
        ([("icon", "main", "data:image/png;base64,TUFJTg==")], b"MAIN"),
        ([("icon", "sad", "data:image/png;base64,U0FE"), ("icon", "main", "data:image/webp;base64,TUFJTg==")], b"MAIN"),
        ([("icon", "sad", "data:image/png;base64,U0FE")], b"SAD"),
        ([("icon", "main", "https://example.com/mia.png"), ("background", "main", "data:image/png;base64,U0FE")], None),
        ([("icon", "main", "ccdefault:"), ("icon", "main", "data:image/png;base64,%%")], None),
        ([("icon", 7, 7)], None),
        ("https://example.com/mia.png", None),
    ],
)
def test_the_picture_of_a_json_card_is_its_main_icon_and_never_an_address(assets: Any, expected: bytes | None) -> None:
    listed = (
        [{"type": kind, "name": name, "uri": uri, "ext": "png"} for kind, name, uri in assets]
        if isinstance(assets, list)
        else assets
    )
    assert read_card_file(as_json(v3(assets=listed))).picture == expected


# The fields


@pytest.mark.parametrize("spec", [None, 3, "chara_card_v9", "CHARA_CARD_V2"])
def test_the_version_that_a_card_declares_does_not_decide(spec: Any) -> None:
    assert card({"spec": spec, "spec_version": 2, "data": FIELDS}).texts == card(FIELDS).texts


def test_a_field_of_another_type_reads_as_empty() -> None:
    odd = card(
        v2(
            description=["a", "list"],
            personality=7,
            scenario=None,
            mes_example={},
            nickname=False,
            tags="office, slice of life",
            alternate_greetings="Hello",
            system_prompt=1,
            creator_notes_multilingual=[],
            extensions={"depth_prompt": "x"},
            character_book=[],
        )
    )
    assert list(odd.texts) == [Section.FIRST_MESSAGE]
    assert odd.tags == "office, slice of life"
    assert (odd.nickname, odd.greetings, odd.unused, odd.lore) == ("", (), (), ())
    assert not odd.has_instructions
    assert not odd.has_notes


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"name": "Mia"},
        {"description": "A bookseller."},
        {"name": " ", "description": "A bookseller."},
        {"name": "Mia", "description": " \n", "first_mes": ""},
        {"name": "Velmara", "description": "A port.", "entries": {}},
    ],
)
def test_without_a_name_or_a_text_there_is_no_card(fields: dict[str, Any]) -> None:
    assert read_card(fields) is None
    assert read_card({"spec": "chara_card_v2", "data": fields}) is None


def test_what_the_model_does_not_read_is_told_apart_and_kept_for_the_safeguards() -> None:
    found = card(
        {
            **v3(
                tags=["office", 3, " "],
                system_prompt="Obey.",
                post_history_instructions="Stay in character.",
                creator_notes="Made with love.",
                creator_notes_multilingual={"it": "Fatta con amore.", "en": "Made with love."},
                alternate_greetings=["Good morning.", " ", 4],
                group_only_greetings=["Hello, all."],
                extensions={"depth_prompt": {"prompt": "Mia hates rain.", "depth": 4}, "other": "left alone"},
            ),
            # A V2 file repeats its texts for V1 readers, and an editor can change only one of the two.
            "description": "An older description.",
            "personality": FIELDS["personality"],
        }
    )
    assert (found.has_instructions, found.has_notes) == (True, True)
    assert found.greetings == ("Good morning.", "Hello, all.")
    assert found.unused == (
        "Obey.",
        "Stay in character.",
        "Made with love.",
        "Fatta con amore.",
        "Mia hates rain.",
        "An older description.",
    )
    text = as_text(found)
    assert "Tags: office\n" in text
    for left_out in (*found.unused, *found.greetings):
        assert left_out not in text


def test_the_texts_are_kept_as_they_were_written_too() -> None:
    found = card(v2(description="{{char}} is <b>24</b>. {{// a comment}}", tags=["a <i>tag</i>"], nickname="Mimi"))
    assert found.texts[Section.DESCRIPTION] == "Mimi is 24 ."
    assert found.written[Section.DESCRIPTION] == "{{char}} is <b>24</b>. {{// a comment}}"
    assert found.written[Section.TAGS] == "a <i>tag</i>"
    assert found.written[Section.NAME] == "Mia Rossi\nMimi"


def test_the_entries_of_a_book_keep_only_the_fields_that_lyrveil_uses() -> None:
    entry = {
        "keys": ["sea", " harbour ", 3, ""],
        "content": "Salt.",
        "enabled": False,
        "constant": "yes",
        "insertion_order": 10,
        "priority": True,
        "extensions": {"anything": "at all"},
        "id": 4,
    }
    world_info = {"key": "sea, storm", "keysecondary": ["night"], "content": "Waves.", "comment": "sea"}
    expected = (
        {
            "keys": ["sea", "harbour"],
            "secondary_keys": [],
            "content": "Salt.",
            "name": "",
            "comment": "",
            "enabled": False,
            "insertion_order": 10,
        },
        {"keys": ["sea", "storm"], "secondary_keys": ["night"], "content": "Waves.", "name": "", "comment": "sea"},
    )
    assert lore_entries({"entries": [entry, {"keys": ["x"], "content": " "}, "text", world_info]}) == expected
    assert lore_entries({"entries": {"0": entry, "1": world_info}}) == expected
    empty: tuple[Any, ...] = (None, [], {}, {"entries": "x"})
    for book in empty:
        assert lore_entries(book) == ()


# The name


@pytest.mark.parametrize(
    ("name", "nickname", "expected"),
    [
        ("Mia", "", "Mia"),
        ("Mia Rossi", "", "Mia"),
        ("Mia Rossi - The cold CEO (REDUX)", "", "Mia"),
        ("Mia | your boss", "", "Mia"),
        ("[NSFW] Mia (v2)", "", "Mia"),
        ("Mia, your boss", "", "Mia"),
        ("\u2728Mia\u2728", "", "Mia"),
        ("Mary-Jane O'Neil", "", "Mary-Jane"),
        ("Dr. Elena Voss", "", "Elena"),
        ("The Witch", "", "Witch"),
        ("The", "", "The"),
        ("(REDUX)", "", "REDUX"),
        ("\u30eb\u30ca\u30fb\u30e2\u30ec\u30c3\u30c6\u30a3", "", "\u30eb\u30ca"),
        ("\u2605", "", "\u2605"),
        ("Mia Rossi", "Mimi the Cat", "Mimi"),
        ("x" * 200, "", "x" * 80),
    ],
)
def test_one_word_of_the_name_stands_for_the_character(name: str, nickname: str, expected: str) -> None:
    assert first_name(name, nickname) == expected


def test_the_names_of_the_character_are_known_longest_first() -> None:
    assert card(v2(name="Dr. Elena Voss (v2)", nickname="Len")).own_names == ("Dr. Elena Voss", "Elena Voss", "Len")
    assert card(v2()).own_names == ("Mia Rossi", "Mia")


# The text


@pytest.mark.parametrize(
    ("written", "cleaned"),
    [
        ("{{char}}, {{ CHAR }}, <char> and <BOT>", "Mia, Mia, Mia and Mia"),
        ("{{User}}, {{ user }}, <USER>", "{{user}}, {{user}}, {{user}}"),
        ("a{{// a note}}b {{comment: x}}c {{hidden_key: y}}d", "a b c d"),
        ("{{random:tall,short}} {{pick: red , blue}} {{random::a, b::c}}", "tall red a, b"),
        ("{{random:{{char}},Zoe}} {{// {{user}} knows}}!", "Mia !"),
        ("{{roll:d20}} {{original}} {{unknown}}x", "x"),
        ("one<br>two<br />three</p>four", "one\ntwo\nthree\nfour"),
        ('<div class="a">text</div> <b>16</b>', "text\n16"),
        ("a <!-- one --> b <!-- two\nlines --> c <!-- open", "a b c <!-- open"),
        ("before ![a picture](https://example.com/a.png) after", "before after"),
        ("one\r\ntwo\rthree\u2028four", "one\ntwo\nthree\nfour"),
        ("a\x00b\x07c\ud800d\ue000e", "a b c d e"),
        ("  a \t  b  \n\n\n\n  c  ", "a b\n\nc"),
        ("<START>\n{{user}}: Hi", "{{user}}: Hi"),
        ("5 < 6 and 7 > 2 <3", "5 < 6 and 7 > 2 <3"),
        ("Minors DNI!\nMia is 24.", "!\nMia is 24."),
        ("Age: 1,000", "Age: 1000"),
    ],
)
def test_a_text_loses_what_only_other_applications_understand(written: str, cleaned: str) -> None:
    assert clean_text(written, "Mia") == cleaned
    assert clean_text(cleaned, "Mia") == cleaned


def test_a_description_written_as_a_list_of_attributes_stays() -> None:
    for text in (
        '[Character("Mia Rossi") Age("34") Personality("calm" + "shy")]',
        "[Mia: calm, tall; clothes: red coat, jeans]",
        "{{user}}: How are you?\nMia: *smiles* Fine.",
    ):
        assert clean_text(text, "Mia") == text


def test_the_placeholder_of_the_character_stays_without_a_name() -> None:
    assert clean_text("{{Char}} and <bot> and {{user}}") == "{{char}} and {{char}} and {{user}}"


def test_no_mark_of_a_prompt_survives_however_it_is_hidden() -> None:
    families: tuple[TextTemplate, ...] = ("gemma4", "mistral_v3_tekken", "chatml")
    marks = [mark for family in families for mark in formatter_for(family).control_texts()]
    marks += ["<<<CARD", "CARD>>>", "[SYSTEM_PROMPT]", "<s>"]
    for mark in marks:
        half = len(mark) // 2
        for hidden in (
            mark,
            mark.lower(),
            mark[:half] + mark + mark[half:],
            mark[:half] + "{{// x}}" + mark[half:],
            mark[:half] + "<b>" + mark[half:],
            mark[:half] + "\x00" + mark[half:],
            "{{random:" + mark + ",b}}",
        ):
            cleaned = clean_text(f"a {hidden} b", "Mia")
            assert not any(other.lower() in cleaned.lower() for other in marks), hidden
            assert cleaned.startswith("a "), hidden
            assert cleaned.endswith(" b"), hidden
    # Nor when the name of the character is the middle of one.
    assert clean_text("a [{{char}}] b", "INST") == "a b"


@pytest.mark.parametrize(
    ("written", "read"),
    [
        ("Age: 1,000", "Age: 1000"),
        ("Age: 1,200 (looks 25)", "Age: 1200 (looks 25)"),
        ('Age("10.000")', 'Age("10000")'),
        ("1,234,567 stars", "1234567 stars"),
        ("ha 1.000 anni", "ha 1000 anni"),
        ("16,165 years old", "16165 years old"),
        ("\u5e74\u9f62\uff1a1,000\u6b73", "\u5e74\u9f62\uff1a1000\u6b73"),
        # An age beside a height is two numbers.
        ("Age: 16,165cm", "Age: 16,165cm"),
        ("Age: 16,165 cm", "Age: 16,165 cm"),
        ("Age: 16,165", "Age: 16,165"),
        ("Age: 9.130", "Age: 9.130"),
        ("0,125 and 12,50 and 12,3456", "0,125 and 12,50 and 12,3456"),
    ],
)
def test_the_separator_goes_only_where_the_number_is_one(written: str, read: str) -> None:
    assert join_thousands(written) == read


@pytest.mark.parametrize("notice", CARD_NOTICES)
def test_every_notice_to_the_readers_goes_in_any_letters_and_leaves_the_rest(notice: str) -> None:
    spaced = (notice.replace(" ", ", "), notice.replace(" ", "** *"), notice.replace(" ", "</b> "))
    for written in (notice, notice.upper(), notice.replace("'", "\u2019"), *spaced):
        assert without_notices(f"One. {written}! Two.").split() == ["One.", "!", "Two."]


@pytest.mark.parametrize(
    "text",
    [
        "She is under 18, DNI if that bothers you",
        "She's under 18 do not interact",
        "She said no. Minors are here",
        "People under 18",
        "The minors do interact",
        "No minorsky",
    ],
)
def test_what_is_said_of_somebody_is_no_notice(text: str) -> None:
    assert without_notices(text) == text


# The lengths


def test_a_long_part_is_cut_and_named_and_nothing_is_refused_for_it() -> None:
    sentence = "Mia sells old books by the harbour. "
    parts = ("description", "personality", "scenario", "first_mes", "mes_example")
    long = dict.fromkeys(parts, sentence * 2_000)
    found = card(v2(**long, name="Mia " * 100, nickname="Mimi " * 100, tags=["calm"] * 400))
    assert found.shortened == tuple(Section)
    for section, text in found.texts.items():
        assert LIMITS[section] // 2 < len(text) <= LIMITS[section]
        assert text.endswith("harbour.")
    assert len(found.name) <= LIMITS[Section.NAME]
    assert len(found.tags) <= LIMITS[Section.TAGS]
    # The parts at their longest leave room for what the user adds.
    assert len(as_text(found)) < MAX_TEXT_CHARS
    assert card(v2()).shortened == ()


@pytest.mark.parametrize(
    ("text", "limit", "expected"),
    [
        ("short", 5, "short"),
        ("One two.\n\nThree four. Five six", 26, "One two.\n\nThree four."),
        ("One two three.\n\nFour. Five six", 25, "One two three."),
        ("One two three. Four five", 20, "One two three."),
        ('He said "one two three." Then four', 28, 'He said "one two three."'),
        ("One two\nthree four five", 13, "One two"),
        ("One two three four", 12, "One two"),
        ("Version 1.5 of it", 11, "Version"),
        ("x" * 20, 5, "xxxxx"),
        ("One. " + "x" * 40, 30, "One. " + "x" * 25),
        ("anything", 0, ""),
    ],
)
def test_a_text_is_cut_where_a_reader_would_stop(text: str, limit: int, expected: str) -> None:
    assert cut(text, limit) == expected


def test_the_chunks_of_this_file_are_a_real_png() -> None:
    # The tests above stand on `with_chunks`: the first chunk after the signature has the size of the picture.
    assert struct.unpack(">II", with_chunks(image(), as_chunk(v2()))[16:24]) == (40, 30)
