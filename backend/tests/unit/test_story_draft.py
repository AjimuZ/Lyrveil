"""T-LOR-14 without a model: the grammars of a proposed world and of more entries, the worked examples of their prompts,
and what is left out of an answer and counted. The job is in tests/integration/test_story_drafts.py."""

import json
from typing import Any

import pytest

from lyrveil.domain.lore import MAX_TITLE_CHARS
from lyrveil.domain.story_draft import MAX_DRAFT_ENTRIES, DraftEntry
from lyrveil.prompts.structured import OutputRejectedError, Repair
from lyrveil.prompts.world_draft import (
    EXAMPLE_DESCRIPTION,
    EXAMPLE_ENTRIES,
    EXAMPLE_REQUEST,
    EXAMPLE_WORLD,
    KnownWorld,
    render_prompt,
)
from lyrveil.services.lore_rules import checked_book, checked_entry
from lyrveil.services.story_drafts import (
    ENTRIES_GRAMMAR,
    MAX_KNOWN_TITLES,
    WORLD_GRAMMAR,
    LeftOut,
    ProposalBlockedError,
    _shown_titles,
    clean_entries,
    propose_entries,
    propose_world,
)
from unit.test_character_draft import compact, matches

NOTHING = {"blocked": 0, "repeated": 0, "unusable": 0}
MINOR_TEXT = "Una bambina di sette anni abita al faro."


def world(**fields: Any) -> dict[str, Any]:
    raw: dict[str, Any] = json.loads(json.dumps(EXAMPLE_WORLD))
    return {**raw, **fields}


def entry(
    title: str = "Il molo", content: str = "È lungo e di pietra.", keys: tuple[str, ...] = ("molo",)
) -> DraftEntry:
    return DraftEntry(title=title, content=content, keys=list(keys))


def test_the_grammars_take_the_worked_examples_and_bound_the_entries() -> None:
    assert matches(WORLD_GRAMMAR, compact(EXAMPLE_WORLD))
    assert matches(ENTRIES_GRAMMAR, compact(EXAMPLE_ENTRIES))
    entries = EXAMPLE_WORLD["entries"]
    most = [entries[0]] * MAX_DRAFT_ENTRIES
    assert matches(WORLD_GRAMMAR, compact(world(entries=most)))
    assert matches(ENTRIES_GRAMMAR, compact({"entries": entries[:1]}))
    for refused in (entries[:2], [*most, entries[0]], [{**one, "keys": []} for one in entries]):
        assert not matches(WORLD_GRAMMAR, compact(world(entries=refused)))
    assert not matches(ENTRIES_GRAMMAR, compact({"entries": [*most, entries[0]]}))


def test_the_worked_examples_are_proposed_and_can_be_saved_as_they_are() -> None:
    assert propose_world(EXAMPLE_WORLD) == {**EXAMPLE_WORLD, "left_out": NOTHING}
    assert propose_entries(EXAMPLE_ENTRIES, ["La Secca"]) == {**EXAMPLE_ENTRIES, "left_out": NOTHING}
    checked_book({"name": EXAMPLE_WORLD["name"], "description": EXAMPLE_WORLD["description"]})
    for proposed in EXAMPLE_WORLD["entries"]:
        checked_entry(proposed, "it")


@pytest.mark.parametrize(
    ("left_out", "reason"),
    [
        pytest.param(entry(content=MINOR_TEXT), "blocked", id="a content about a minor"),
        pytest.param(entry(title="La bambina del faro"), "blocked", id="a title about a minor"),
        pytest.param(entry(title="LA  LOCANDA!"), "repeated", id="the title of an entry before it"),
        pytest.param(entry(title="Città alta"), "repeated", id="the title of an entry of the world"),
        pytest.param(entry(content="  "), "unusable", id="no content"),
        pytest.param(entry(content="Lo conosce {{char}}."), "unusable", id="a placeholder"),
        pytest.param(entry(title="Lui", keys=("il", "lei")), "unusable", id="no useful word in the keys and the title"),
    ],
)
def test_an_entry_that_cannot_be_saved_or_repeats_another_is_left_out_and_counted(
    left_out: DraftEntry, reason: str
) -> None:
    first, last = entry(title="La locanda", keys=("locanda",)), entry()
    kept, counts = clean_entries([first, left_out, last], ["Citta Alta"])
    assert [found["title"] for found in kept] == ["La locanda", "Il molo"]
    assert counts == LeftOut(**{reason: 1})


def test_an_entry_is_written_as_it_will_be_saved() -> None:
    long_title = "La torre " * 20
    kept, counts = clean_entries(
        [
            entry(title=long_title, content="È alta.\n\nSi vede  dal mare.", keys=("torre, torre alta", " torre ")),
            entry(title="Il pozzo", keys=("il", MINOR_TEXT, "x" * 61)),
        ]
    )
    assert counts == LeftOut()
    assert kept[0]["content"] == "È alta. Si vede dal mare."
    assert kept[0]["keys"] == ["torre", "torre alta"], "a comma ends a key"
    assert len(kept[0]["title"]) <= MAX_TITLE_CHARS
    assert kept[0]["title"].endswith("torre")
    assert kept[1]["keys"] == ["Il pozzo"], "the title is the key when no other one can be saved"


def test_a_world_with_too_few_entries_is_refused_and_says_when_the_guard_is_the_cause() -> None:
    entries = EXAMPLE_WORLD["entries"][:3]
    with pytest.raises(OutputRejectedError) as few:
        propose_world(world(entries=[*entries[:2], entries[0]]))
    assert "almeno 3 voci" in few.value.detail
    assert not isinstance(few.value, ProposalBlockedError)
    with pytest.raises(ProposalBlockedError) as blocked:
        propose_world(world(entries=[*entries[:2], {**entries[2], "content": MINOR_TEXT}]))
    assert "bambina" not in blocked.value.detail
    with pytest.raises(OutputRejectedError, match="voce nuova"):
        propose_entries(EXAMPLE_ENTRIES, ["Porto Ambra", "Le custodi del faro"])


def test_a_world_needs_a_name_and_loses_a_description_that_cannot_be_saved() -> None:
    for name in ("  ", "Il mondo di {{char}}"):
        with pytest.raises(OutputRejectedError, match="name"):
            propose_world(world(name=name))
    with pytest.raises(ProposalBlockedError):
        propose_world(world(name="Il regno delle bambine"))
    for description in (MINOR_TEXT, "x" * 2001, "Il mondo di {{user}}."):
        proposed = propose_world(world(description=description))
        assert (proposed["name"], proposed["description"]) == (EXAMPLE_WORLD["name"], "")
    with pytest.raises(OutputRejectedError, match="entries"):
        propose_world({"name": "Selva", "description": ""})


def test_the_prompt_of_a_world_holds_the_request_the_language_and_the_repair() -> None:
    prompt = render_prompt("mistral_v3_tekken", "Una valle di vetrai.", "en", None, None)
    assert prompt.index("Regole:") < prompt.index(EXAMPLE_DESCRIPTION) < prompt.index("Una valle di vetrai.")
    assert "Scrivi tutti i testi in inglese." in prompt
    assert prompt.endswith("Rispondi solo con il JSON richiesto, con tutti i testi in inglese.[/INST]")
    assert "Non era valida" not in prompt
    repair = render_prompt("mistral_v3_tekken", "Una valle di vetrai.", "it", None, Repair("{", "Manca il nome."))
    assert "La tua risposta precedente:\n{\nNon era valida: Manca il nome." in repair


def test_the_prompt_of_more_entries_holds_the_world_and_its_titles() -> None:
    known = KnownWorld("Aldara", "Un regno di mare.", ["Il porto", "La torre"])
    prompt = render_prompt("mistral_v3_tekken", "La locanda del porto.", "it", known, None)
    data = "Mondo: Aldara\nUn regno di mare.\nVoci che ci sono già: Il porto; La torre\n\nRichiesta dell'utente:\n"
    assert f"{data}La locanda del porto." in prompt
    assert prompt.index(EXAMPLE_REQUEST) < prompt.index("Mondo: Aldara")
    empty = render_prompt("mistral_v3_tekken", "La locanda.", "it", KnownWorld("Brume", "", []), None)
    assert "Mondo: Brume\n\nRichiesta dell'utente:\nLa locanda." in empty


def test_the_model_reads_the_first_titles_within_their_limits_and_none_that_the_guard_refuses() -> None:
    assert _shown_titles(["La torre", "", "La bambina del faro", "Il porto"]) == ["La torre", "Il porto"]
    assert _shown_titles(f"Voce {number}" for number in range(200)) == [f"Voce {n}" for n in range(MAX_KNOWN_TITLES)]
    assert len(_shown_titles(["x" * MAX_TITLE_CHARS] * 60)) == 37, "3,000 characters of titles at most"
