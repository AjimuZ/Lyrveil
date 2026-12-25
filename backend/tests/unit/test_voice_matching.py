"""T-VOC-08: which voice the rules propose for a character. Gender first, then the voices that nobody speaks with, then
what suits the card, and the same answer every time (ADR 0095)."""

from collections import Counter
from typing import Any, get_args

import pytest

from lyrveil.catalog import load_catalog
from lyrveil.domain.card import CharacterCard
from lyrveil.ports.speech_runtime import SpeechVoice
from lyrveil.voice.catalog import RULES_SPEED, USER_SPEED, VOICES, voice_model
from lyrveil.voice.matching import rank_voices, seed_for, speed_for
from unit.test_launch_levels import find_catalog

WOMEN = {"F1", "F2", "F3", "F4", "F5"}
MEN = {"M1", "M2", "M3", "M4", "M5"}


def card(
    *traits: str,
    age: int = 30,
    gender: str = "femminile",
    category: str = "main_trait",
    visual: dict[str, Any] | None = None,
    **communication: Any,
) -> CharacterCard:
    return CharacterCard.model_validate(
        {
            "identity": {"first_name": "Nerea", "age": age, "grammatical_gender": gender},
            "traits": [{"category": category, "description": text} for text in traits],
            "communication": communication,
            "visual": visual or {},
        }
    )


def order(of: CharacterCard, taken: dict[SpeechVoice, int] | None = None, character_id: str = "one") -> list[str]:
    return [ranked.voice.id for ranked in rank_voices(of, taken or {}, character_id)]


def test_the_catalog_has_the_ten_voices_of_the_speech_service() -> None:
    assert set(VOICES) == set(get_args(SpeechVoice)) == WOMEN | MEN
    assert {voice.id for voice in VOICES.values() if voice.gender == "female"} == WOMEN


@pytest.mark.parametrize(("gender", "own"), [("femminile", WOMEN), ("maschile", MEN)])
def test_the_gender_of_the_card_comes_before_everything_else(gender: str, own: set[str]) -> None:
    # Every voice of that gender has another character, and the five others are free.
    taken: dict[SpeechVoice, int] = {voice: 3 for voice in VOICES if voice in own}
    ranked = rank_voices(card("Dolce", gender=gender), taken, "one")
    assert {one.voice.id for one in ranked[:5]} == own
    assert [one.fits for one in ranked] == [True] * 5 + [False] * 5


def test_a_card_that_does_not_say_its_gender_accepts_every_voice_and_starts_from_the_pictures() -> None:
    unsaid = rank_voices(card(gender="non_indicato"), {}, "one")
    assert len(unsaid) == 10
    assert all(one.fits for one in unsaid)
    drawn = rank_voices(card(gender="non_indicato", visual={"subject_tag": "1girl"}), {}, "one")
    assert {one.voice.id for one in drawn[:5]} == WOMEN
    assert all(one.fits for one in drawn)
    # What the card says wins over what the pictures show.
    assert set(order(card(gender="maschile", visual={"subject_tag": "1girl"}))[:5]) == MEN


@pytest.mark.parametrize(
    ("wanted", "voice", "reasons"),
    [
        (card("Solare e chiacchierona", age=24, expressiveness="vivace"), "F2", ("energy_lively", "tone_bright")),
        (card("Dolce e timida", age=28, expressiveness="contenuta"), "F5", ("energy_calm", "warmth_warm")),
        (card("Fredda e professionale", age=38, formality="formale"), "F3", ("warmth_cool", "age_adult")),
        (card("Burbero e silenzioso", age=55, gender="maschile"), "M2", ("energy_calm", "warmth_cool", "tone_low")),
        (card("Calmo e gentile", age=45, gender="maschile"), "M5", ("energy_calm", "warmth_warm")),
        (card("Cheerful and playful", age=22, gender="maschile", expressiveness="vivace"), "M1", ("energy_lively",)),
    ],
)
def test_the_best_voice_suits_the_card_and_says_why(
    wanted: CharacterCard, voice: str, reasons: tuple[str, ...]
) -> None:
    best = rank_voices(wanted, {}, "one")[0]
    assert best.voice.id == voice
    assert best.reasons[: len(reasons)] == reasons


def test_only_the_words_about_a_manner_count_and_a_denied_one_does_not() -> None:
    plain = order(card())
    assert order(card("Dolce", category="fear")) == plain
    assert order(card("Non è per niente dolce")) == plain
    assert order(card("Non è timida ma dolce")) == order(card("Dolce"))


def test_a_free_voice_comes_before_a_taken_one_and_then_the_least_used() -> None:
    wanted = card("Dolce e timida")
    best = order(wanted)[0]
    assert best == "F5"
    assert order(wanted, {"F5": 1})[4] == "F5"
    assert order(wanted, {"F1": 1, "F2": 1, "F3": 1, "F4": 1, "F5": 1})[0] == "F5"
    assert order(wanted, {"F1": 1, "F2": 1, "F3": 1, "F4": 1, "F5": 2})[4] == "F5"


def test_twelve_similar_characters_share_the_voices_as_little_as_they_can() -> None:
    taken: Counter[SpeechVoice] = Counter()
    for number in range(12):
        taken[rank_voices(card("Dolce"), taken, f"character-{number}")[0].voice.id] += 1
        assert max(taken.values()) - min(taken[voice] for voice in VOICES if voice in WOMEN) <= 1
    assert set(taken) == WOMEN


def test_the_same_card_always_gets_the_same_order_and_a_photographic_one_too() -> None:
    first = order(card("Ironica"))
    assert order(card("Ironica")) == first
    assert order(card("Ironica", visual={"render_style": "realistic"})) == first
    # Two voices that suit a card equally well are told apart by the character.
    assert len({tuple(order(card(age=30), character_id=f"character-{number}")) for number in range(20)}) > 1


def test_the_pace_stays_near_the_one_of_the_model_and_the_seed_belongs_to_the_character() -> None:
    quickest = card("Vivace", age=20, expressiveness="vivace", message_length="brevissimi")
    slowest = card("Calma", age=80, expressiveness="contenuta", message_length="lunghi")
    assert (speed_for(slowest), speed_for(quickest)) == RULES_SPEED
    assert USER_SPEED[0] < RULES_SPEED[0] < speed_for(card()) < RULES_SPEED[1] < USER_SPEED[1]
    assert seed_for("one") == seed_for("one") != seed_for("two")
    assert all(0 <= seed_for(f"character-{number}") <= 2**31 - 1 for number in range(50))


def test_the_model_of_the_voices_is_the_one_of_the_catalog_with_all_its_files() -> None:
    catalog = load_catalog(find_catalog())
    model = voice_model(catalog)
    assert (model.id, len(model.sha256)) == ("supertonic-3", 64)
    assert voice_model(catalog) == model
    [profile] = [profile for profile in catalog.speech if profile.task == "speech"]
    other = profile.files[0].model_copy(update={"sha256": "0" * 64})
    changed = profile.model_copy(update={"files": [other, *profile.files[1:]]})
    listening = [profile for profile in catalog.speech if profile.task != "speech"]
    assert voice_model(catalog.model_copy(update={"speech": [*listening, changed]})).sha256 != model.sha256
