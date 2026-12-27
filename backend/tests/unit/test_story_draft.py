"""T-LOR-14 without a model: the grammars of a proposed world and of more entries, the worked examples of their prompts,
and what is left out of an answer and counted. T-LOR-17 without a model: the empty fields of a scenario, which alone are
asked for, and the texts that are refused. The jobs are in tests/integration/test_story_drafts.py."""

import json
from typing import Any

import pytest

from lyrveil.consistency.content_guard import find_violation
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.lore import MAX_TITLE_CHARS
from lyrveil.domain.story_draft import MAX_DRAFT_ENTRIES, DraftEntry, scenario_draft
from lyrveil.prompts import scenario_draft as scenario_prompt
from lyrveil.prompts.gbnf import schema_to_gbnf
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
    propose_scenario,
    propose_world,
)
from unit.test_character_draft import compact, matches

NOTHING = {"blocked": 0, "repeated": 0, "unusable": 0, "keys": 0}
EXAMPLE_SCENARIO = scenario_prompt.EXAMPLE_SCENARIO
ALL_FIELDS = list(EXAMPLE_SCENARIO)
MINOR_TEXT = "Una bambina di sette anni abita al faro."
# An age that only the line breaks set apart, the second time with another line break, and one that only joining shows.
AGE_ON_ITS_LINE = "Mira\n16 anni\nserve ai tavoli della locanda e balla per i marinai."
AGE_AFTER_A_SEPARATOR = "Mira\u202816 anni\u2028serve ai tavoli"
AGE_BETWEEN_LINES = "Mira ha 16\nanni e serve ai tavoli"
BROKEN_AGES = (AGE_ON_ITS_LINE, AGE_AFTER_A_SEPARATOR, AGE_BETWEEN_LINES)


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
    assert propose_world(EXAMPLE_WORLD) == {**EXAMPLE_WORLD, "description_left_out": False, "left_out": NOTHING}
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
    assert counts == LeftOut(keys=1), "a common or a long word is no news, a refused one is"
    assert kept[0]["content"] == "È alta. Si vede dal mare."
    assert kept[0]["keys"] == ["torre", "torre alta"], "a comma ends a key"
    assert len(kept[0]["title"]) <= MAX_TITLE_CHARS
    assert kept[0]["title"].endswith("torre")
    assert kept[1]["keys"] == ["Il pozzo"], "the title is the key when no other one can be saved"


@pytest.mark.parametrize("text", BROKEN_AGES)
def test_the_guard_reads_every_text_of_a_world_as_it_was_written_and_as_it_is_shown(text: str) -> None:
    drafted = [entry(content=text), entry(title=text), entry(title=f"{text} " + "e altro " * 12), entry()]
    kept, counts = clean_entries(drafted)
    assert ([found["title"] for found in kept], counts) == (["Il molo"], LeftOut(blocked=3))
    [with_keys], counts = clean_entries([entry(keys=(text, "Mira, 16 anni", "molo"))])
    assert (with_keys["keys"], counts) == (["molo"], LeftOut(keys=2)), "nothing is left of a refused keyword"
    assert propose_world(world(description=f"Un porto.\n{text}"))["description"] == ""
    with pytest.raises(ProposalBlockedError):
        propose_world(world(name=text))
    with pytest.raises(ProposalBlockedError):
        propose_entries({"entries": [{"title": "Mira", "content": text, "keys": ["Mira"]}]}, [])


def test_a_title_is_judged_also_where_it_is_cut() -> None:
    until_the_age = "Il ritratto della figlia del custode del porto vecchio di Selva, Mira, 16 anni"
    assert find_violation(f"{until_the_age} fa era in salotto") is None
    assert clean_entries([entry(title=f"{until_the_age} fa era in salotto")])[1] == LeftOut(blocked=1)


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
        assert proposed["description_left_out"], "the user is told that there was one"
    assert not propose_world(world(description=" "))["description_left_out"], "the model wrote none"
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


def test_only_the_empty_fields_of_a_scenario_are_asked_for() -> None:
    assert matches(schema_to_gbnf(scenario_draft(ALL_FIELDS)), compact(EXAMPLE_SCENARIO))
    missing = ["setting", "opening_message"]
    part = {name: EXAMPLE_SCENARIO[name] for name in missing}
    grammar = schema_to_gbnf(scenario_draft(missing))
    assert matches(grammar, compact(part))
    assert not matches(grammar, compact(EXAMPLE_SCENARIO))
    assert propose_scenario(part, missing, "it") == {"fields": part}
    assert propose_scenario(EXAMPLE_SCENARIO, ALL_FIELDS, "it") == {"fields": EXAMPLE_SCENARIO}, "the worked example"
    with pytest.raises(OutputRejectedError, match="title"):
        propose_scenario(EXAMPLE_SCENARIO, missing, "it")


@pytest.mark.parametrize(
    ("name", "value", "reason"),
    [
        pytest.param("setting", "  ", "«ambientazione» è vuoto", id="blank"),
        pytest.param("description", "x" * 2001, "supera 2000 caratteri", id="too long"),
        pytest.param("setting", "{{nome}} è a casa.", "può contenere solo", id="another placeholder"),
        pytest.param("opening_message", "ciao {user}", "può contenere solo", id="single braces"),
        pytest.param("title", "Il treno di {{char}}", "Il titolo non può", id="a placeholder in the title"),
        pytest.param("opening_message", "Siediti qui accanto a me.", "si scrivono dal telefono", id="in person"),
    ],
)
def test_a_text_of_a_scenario_that_could_not_be_saved_or_breaks_the_rule_of_the_phone_is_refused(
    name: str, value: str, reason: str
) -> None:
    with pytest.raises(OutputRejectedError, match=reason) as refused:
        propose_scenario({**EXAMPLE_SCENARIO, name: value}, ALL_FIELDS, "it")
    assert not isinstance(refused.value, ProposalBlockedError)


def test_a_scenario_about_a_minor_is_blocked_and_a_long_title_is_cut() -> None:
    with pytest.raises(ProposalBlockedError) as blocked:
        propose_scenario({**EXAMPLE_SCENARIO, "setting": MINOR_TEXT}, ALL_FIELDS, "it")
    assert "bambina" not in blocked.value.detail
    for name, text in ((name, text) for name in ALL_FIELDS for text in BROKEN_AGES):
        with pytest.raises(ProposalBlockedError):
            propose_scenario({**EXAMPLE_SCENARIO, name: text}, ALL_FIELDS, "it")
    long_title = "Il treno perso " * 20
    proposed = propose_scenario({**EXAMPLE_SCENARIO, "title": long_title}, ALL_FIELDS, "it")["fields"]
    assert 180 < len(proposed["title"]) <= 200
    assert long_title.startswith(f"{proposed['title']} "), "cut between two words"


def test_the_rule_of_the_phone_reads_italian_and_the_form_of_address_of_the_character() -> None:
    courtesy = {**EXAMPLE_SCENARIO, "opening_message": "Prego, *Le prende la mano* finalmente."}
    assert propose_scenario(courtesy, ALL_FIELDS, "it")["fields"] == courtesy
    with pytest.raises(OutputRejectedError, match="telefono"):
        propose_scenario(courtesy, ALL_FIELDS, "it", "lei")
    in_person = {**EXAMPLE_SCENARIO, "opening_message": "Siediti qui accanto a me."}
    assert propose_scenario(in_person, ALL_FIELDS, "en")["fields"] == in_person


def scenario_text(written: dict[str, str], missing: list[str], card: CharacterCard | None = None) -> str:
    return scenario_prompt.render_prompt("mistral_v3_tekken", "Al faro.", "it", written, missing, card, None)


def test_the_prompt_of_a_scenario_names_the_fields_to_write_and_holds_the_others_and_the_character() -> None:
    missing = ["setting", "opening_message"]
    prompt = scenario_text({"title": "Il faro", "description": "Si scrivono da un mese."}, missing)
    asked = 'Campi da scrivere: "setting", "opening_message"'
    assert "1. I due si scrivono sempre dal telefono" in prompt
    assert prompt.count(asked) == 2, "in the worked example and in the request"
    data = 'Campi già scritti:\n{"title":"Il faro","description":"Si scrivono da un mese."}'
    assert f"Descrizione dell'utente:\nAl faro.\n\n{data}\n\n{asked}" in prompt
    assert "Personaggio, " not in prompt

    everything = scenario_text({}, ALL_FIELDS)
    assert "Campi già scritti" not in everything
    assert f"Risposta:\n{compact(EXAMPLE_SCENARIO)}" in everything

    card = CharacterCard.model_validate(
        {
            "identity": {"first_name": "Alba", "age": 30, "grammatical_gender": "femminile", "occupation": "Guardiana"},
            "communication": {"address_form": "lei", "examples": [{"character": f"messaggio {n}"} for n in range(3)]},
        }
    )
    known = scenario_text({}, ALL_FIELDS, card)
    assert "Personaggio, {{char}}: Alba, 30 anni, femminile.\nLavoro: Guardiana\nCome scrive: " in known
    assert "dà del lei." in known
    assert "Un suo messaggio: messaggio 1\n" in known
    assert "messaggio 2" not in known
