"""T-MEM-31, unit half: the short profile of the user (lyrveil.memory.profile and block 13 of lyrveil.context.blocks;
ADR 0097). Which memories tell a basic fact, which of them enter and in what order, what never enters, the size of the
block, and that only a change of a fact or of the persona changes its text."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from lyrveil.context.blocks import PROFILE_HEADER, profile_block
from lyrveil.domain.personas import ChatPersona
from lyrveil.memory.profile import (
    ANIMALS,
    CATEGORIES,
    FAMILY,
    HEALTH,
    HOME,
    MAX_FACT_CHARS,
    PROFILE_MAX_TOKENS,
    TASTES,
    WORK,
    category_of,
    choose_profile,
)
from lyrveil.memory.retrieval import Candidate, estimate_tokens

NOW = datetime(2026, 11, 7, 10, 0, tzinfo=UTC)
ANNA = ChatPersona("Anna", "femminile")
HEADER = PROFILE_HEADER.format(name="Anna")
BASE = Candidate(
    id="m",
    item_type="memory",
    kind="user_fact",
    content="Lavora allo Studio Rossi.",
    subject_key=None,
    provenance="stated",
    durability="lasting",
    status="active",
    importance=3,
    confidence=0.95,
    locked=False,
    conflict_group_id=None,
    language="it",
    updated_at=NOW,
    bm25=None,
    conversation_id="chat",
)


def fact(memory_id: str, content: str, subject: str | None = None, **changes: Any) -> Candidate:
    return replace(BASE, id=memory_id, content=content, subject_key=subject, **changes)


def taste(memory_id: str, content: str, subject: str | None = None, **changes: Any) -> Candidate:
    return fact(memory_id, content, subject, kind="user_preference", **changes)


def block(*candidates: Candidate, persona: ChatPersona = ANNA) -> str:
    chosen = choose_profile(candidates, persona, PROFILE_HEADER.format(name=persona.name))
    return profile_block(persona, chosen)


def lines(*candidates: Candidate, persona: ChatPersona = ANNA) -> list[str]:
    """The facts of the block, without its heading and the dashes."""
    return [line.removeprefix("- ") for line in block(*candidates, persona=persona).splitlines()[1:]]


KNOWN = (
    taste("01", "Adora il mare d'inverno.", "user.likes", importance=4),
    fact("02", "È allergica alle arachidi.", importance=5),
    fact("03", "Ha un gatto di nome Briciola.", "user.pet"),
    fact("04", "Il suo compagno si chiama Luca.", "user.partner", value_text="Luca"),
    fact("05", "Vive a Torino.", "user.city", value_text="Torino"),
    fact("06", "Lavora da Verdi & Co. come grafica.", "user.employer", value_text="Verdi & Co."),
)


def test_the_block_shows_the_basic_facts_in_a_fixed_order_with_no_label() -> None:
    assert block(*KNOWN).splitlines() == [
        "Cosa ti ha raccontato Anna di sé, da tenere a mente senza ripeterlo:",
        "- Lavora da Verdi & Co. come grafica.",
        "- Vive a Torino.",
        "- Il suo compagno si chiama Luca.",
        "- Ha un gatto di nome Briciola.",
        "- È allergica alle arachidi.",
        "- Adora il mare d'inverno.",
    ]
    assert block() == "", "with no fact there is no heading"


def test_only_a_change_of_a_fact_changes_the_text() -> None:
    """The block is in the stable text: what changes at every reply must never move it."""
    before = block(*KNOWN)
    assert block(*reversed(KNOWN)) == before, "the order of the rows does not count"
    used = [
        replace(item, bm25=-3.2, confidence=0.99, updated_at=NOW + timedelta(days=90), affirmed_at=NOW)
        for item in KNOWN
    ]
    assert block(*used) == before, "nor the words of the message, the time, or a repetition"
    moved = [replace(item, content="Vive a Roma.") if item.id == "05" else item for item in KNOWN]
    assert block(*moved) == before.replace("Torino", "Roma"), "a new city changes its own line only"


@pytest.mark.parametrize(
    ("candidate", "category"),
    [
        (fact("m", "Fa la notte in ospedale.", "user.job"), WORK),
        (fact("m", "Studia biologia.", "user.studies"), WORK),
        (fact("m", "Vive in campagna.", "utente.casa"), HOME),
        (fact("m", "Sua sorella insegna a Pisa.", "user.sister_job"), FAMILY),
        (fact("m", "Briciola ha tre anni.", "user.cat"), ANIMALS),
        (fact("m", "Porta sempre l'adrenalina.", "user.allergy"), HEALTH),
        (fact("m", "Fa la cuoca in una trattoria."), WORK),
        (fact("m", "Abita con due coinquilini."), HOME),
        (fact("m", "Ha una sorella più grande."), FAMILY),
        (fact("m", "Ha un cane di nome Bob."), ANIMALS),
        (fact("m", "È celiaca e vive a Pisa."), HEALTH),
        (fact("m", "Works as a nurse.", language="en"), WORK),
        (fact("m", "Is allergic to peanuts.", language="en"), HEALTH),
        (taste("m", "Ama il jazz."), TASTES),
        (taste("m", "Preferisce lavorare da casa."), TASTES),
        (taste("m", "Non può mangiare latticini."), HEALTH),
        (fact("m", "Ha comprato un quadro."), None),
        (fact("m", "Si chiama Anna.", "user.name"), None),
        (fact("m", "Compie gli anni il 3 maggio.", "user.birthday"), None),
        (fact("m", "Vive a Genova.", "character.city", kind="character_fact"), None),
        (fact("m", "Non vuole parlare di lavoro.", kind="boundary"), None),
    ],
)
def test_the_subject_then_the_words_tell_which_basic_fact_a_memory_is(
    candidate: Candidate, category: str | None
) -> None:
    assert category_of(candidate) == category


@pytest.mark.parametrize(
    "left_out",
    [
        fact("x", "Vive a Roma.", "user.city", provenance="inferred"),
        fact("x", "Vive a Roma.", "user.city", provenance="fictional"),
        fact("x", "Vive a Roma.", "user.city", status="uncertain"),
        fact("x", "Vive a Roma.", "user.city", status="superseded"),
        fact("x", "Vive a Roma.", "user.city", conflict_group_id="g"),
        fact("x", "Vive a Roma.", "user.city", locked=True, needs_review=True),
        fact("x", "Vive da sua madre.", "user.home", durability="temporary"),
        fact("x", "Vive a Roma da lunedì.", "user.city"),
        fact("x", "Vive a Roma " + "e ama la sua strada " * 6, "user.city"),
        taste("x", "Gradisce il tè.", importance=2),
    ],
    ids=[
        "guessed",
        "of the story",
        "uncertain",
        "replaced",
        "in a contradiction",
        "waiting for a review",
        "temporary",
        "dated",
        "long",
        "small taste",
    ],
)
def test_a_fact_that_is_not_sure_lasting_and_short_stays_out(left_out: Candidate) -> None:
    pet = fact("p", "Ha un cane di nome Bob.", "user.pet")
    assert lines(left_out, pet) == ["Ha un cane di nome Bob."]


def test_a_doubt_holds_back_the_locked_fact_it_is_about_and_no_other_one() -> None:
    """Guard 4 never writes on a locked memory, so a contested one is in no contradiction group (ADR 0080)."""
    rome = fact("1", "Vive a Roma.", "user.city", locked=True, value_text="Roma")
    pisa = fact("2", "Vive a Pisa.", "user.city", status="uncertain", value_text="Pisa")
    jazz = taste("3", "Ama il jazz.", "user.likes")
    rock = taste("4", "Ama il rock.", "user.likes", status="uncertain")
    assert lines(rome, pisa, jazz, rock) == ["Ama il jazz."]
    assert lines(rome, jazz) == ["Vive a Roma.", "Ama il jazz."]


def test_what_the_persona_says_and_what_another_fact_says_is_not_repeated() -> None:
    city = fact("1", "Vive a Genova.", "user.city", value_text="Genova")
    vegetarian = fact("2", "Non può mangiare carne.")
    cook = ChatPersona("Marta", "femminile", 34, about="Vive a Genova e può mangiare carne.")
    assert lines(city, vegetarian, persona=cook) == ["Non può mangiare carne."], "a denial is not its opposite"
    assert lines(city, vegetarian) == ["Vive a Genova.", "Non può mangiare carne."]

    moved = ChatPersona("Marta", "femminile", 34, about="Vivo a Genova.")
    turin = fact("5", "Vive a Torino.", "user.city", value_text="Torino")
    grafica = fact("6", "Lavora da Verdi & Co. come grafica.", "user.employer", value_text="Verdi & Co.")
    assert lines(turin, grafica, persona=moved) == ["Lavora da Verdi & Co. come grafica."], "never two cities"
    baker = ChatPersona("Marta", "femminile", 34, about="Fa la fornaia.")
    assert lines(turin, grafica, persona=baker) == ["Vive a Torino."]

    named = fact("3", "Ha un gatto di nome Briciola.", "user.pet")
    short = fact("4", "Ha un gatto.", "user.cat", importance=1)
    assert lines(named, short) == ["Ha un gatto di nome Briciola."]


def test_a_subject_with_one_value_gives_one_line_and_the_stored_value_wins() -> None:
    vague = fact("2", "Vive in centro.", "user.city", importance=5)
    turin = fact("1", "Vive a Torino.", "user.city", value_text="Torino")
    assert lines(vague, turin) == ["Vive a Torino."]


def test_the_block_never_passes_its_size_and_keeps_the_limits_of_health_first() -> None:
    filler = "abc " * 24
    subjects = ("user.job", "user.home", "user.sister", "user.pet", "user.allergy", "user.brother")
    long = [fact(str(number), f"Fatto {number} {filler}", subject) for number, subject in enumerate(subjects)]
    assert all(len(item.content) <= MAX_FACT_CHARS for item in long)
    chosen = choose_profile(long, ANNA, HEADER)
    assert [item.category for item in chosen] == [HEALTH, WORK, HOME]
    many = [
        *KNOWN,
        *(fact(f"cat{number:02}", f"Ha il gatto numero {number}.", "user.pet") for number in range(40)),
        *(taste(f"like{number:02}", f"Ama la canzone numero {number}.") for number in range(40)),
    ]
    for candidates in (KNOWN, long, many):
        shown = choose_profile(candidates, ANNA, HEADER)
        assert sum(estimate_tokens(line) for line in profile_block(ANNA, shown).splitlines()) <= PROFILE_MAX_TOKENS
        for category, most in CATEGORIES.items():
            assert sum(item.category == category for item in shown) <= most


def test_the_locked_the_important_then_the_newest_fact_of_a_category_enter_first() -> None:
    animals = [
        fact("1", "Ha un pesce rosso.", "user.pet", importance=2),
        fact("2", "Ha un coniglio nano.", "user.pet", importance=4),
        fact("3", "Ha una tartaruga.", "user.pet", importance=2),
        fact("4", "Ha un canarino.", "user.pet", importance=1, locked=True),
    ]
    assert lines(*animals) == ["Ha un coniglio nano.", "Ha un canarino."]
    assert lines(*animals[:3]) == ["Ha un coniglio nano.", "Ha una tartaruga."]


def test_an_english_chat_has_its_own_facts() -> None:
    chosen = lines(
        fact("1", "Works as a nurse at the harbour hospital.", language="en", provenance="user_confirmed"),
        fact("2", "Has a cat called Crumb.", language="en", provenance="user_confirmed"),
        fact("3", "Bought a painting.", language="en", provenance="user_confirmed"),
    )
    assert chosen == ["Works as a nurse at the harbour hospital.", "Has a cat called Crumb."]
