"""T-IMG-17 without a model: the ImageScene grammar of each request limits `outfit` to the wardrobe and drops `scene`
when `clothing` is locked, aspect `auto` maps each framing to its size with Alta sizes in multiples of 8, and an
output still invalid after the repair gives the fallback scene. ADR 0070: the prompt carries the caption and the chat's
recent previous photo, and the fallback keeps that photo's place and clothes."""

import json
from collections.abc import Sequence
from dataclasses import replace
from typing import Any, get_args

import pytest

from lyrveil.domain.card import CharacterCard
from lyrveil.images.tags import load_vocabulary
from lyrveil.images.visual_consistency import Framing, ImageScene
from lyrveil.images.workflows import FIRST_PASS_SIZES, final_size, resolve_aspect
from lyrveil.ports.memory_retriever import RetrievalQuery, RetrievalResult
from lyrveil.prompts.image_scene import (
    EXAMPLE_OUTFITS,
    EXAMPLE_RESULT,
    PREVIOUS_PHOTO_MAX_MINUTES,
    PreviousPhoto,
    RecentMessage,
    fallback_scene,
    group_line,
    outfit_choices,
    render_prompt,
    request_tags,
    scene_grammar,
    unnamed,
)
from lyrveil.services.card_rules import validate_card
from lyrveil.services.image_prompt import ImagePromptRequest, ImagePromptStage
from unit.test_character_draft import matches
from unit.test_visual_profile_translation import ScriptedRuntime

VOCABULARY = load_vocabulary()


def compact(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def result(**fields: Any) -> dict[str, Any]:
    return {**EXAMPLE_RESULT, **fields}


def card(**visual: Any) -> CharacterCard:
    raw: dict[str, Any] = {
        "subject_tag": "1girl",
        "clothing": "Giacca di tela con molte tasche.",
        "usual_outfit_en": ["canvas jacket"],
        "outfits": [{"key": "festa", "label": "Festa", "tags_en": ["green dress"]}],
        **visual,
    }
    return validate_card({"identity": {"first_name": "Nerea", "age": 27}, "visual": raw})


class NoMemories:
    """A MemoryRetriever for tests that never build a reply prompt."""

    def retrieve_relevant_memories(self, query: RetrievalQuery) -> RetrievalResult:
        return RetrievalResult(items=(), token_cost=0, candidate_count=0)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def test_outfit_choices_follow_the_wardrobe_the_lock_and_the_form() -> None:
    assert outfit_choices(card().visual) == ("usual", "festa", "scene")
    assert outfit_choices(card(locked_fields=["clothing"]).visual) == ("usual", "festa")
    assert outfit_choices(card().visual, "festa") == ("festa",)
    with pytest.raises(ValueError, match="not one the card offers"):
        outfit_choices(card(locked_fields=["clothing"]).visual, "scene")
    with pytest.raises(ValueError, match="not one the card offers"):
        outfit_choices(card().visual, "gala")


def test_the_grammar_limits_outfit_to_the_wardrobe_and_accepts_the_worked_example() -> None:
    grammar = scene_grammar(VOCABULARY, outfit_choices(card().visual))
    assert outfit_choices(card().visual) == EXAMPLE_OUTFITS
    assert matches(grammar, compact(EXAMPLE_RESULT))
    assert matches(grammar, compact(result(outfit="festa")))
    assert matches(grammar, compact(result(outfit="scene", scene_clothing=["raincoat"])))
    assert not matches(grammar, compact(result(outfit="gala")))
    assert not matches(grammar, compact(result(expression=["red hair"])))  # Not an expression tag.
    assert not matches(grammar, compact(result(lighting=["warm lighting"] * 4)))  # Over the bound of 3.
    assert scene_grammar(VOCABULARY, EXAMPLE_OUTFITS) == grammar


def test_a_locked_clothing_drops_scene_and_its_clothing() -> None:
    grammar = scene_grammar(VOCABULARY, outfit_choices(card(locked_fields=["clothing"]).visual))
    assert matches(grammar, compact(result(outfit="festa")))
    assert not matches(grammar, compact(result(outfit="scene")))
    assert not matches(grammar, compact(result(scene_clothing=["raincoat"])))
    chosen = scene_grammar(VOCABULARY, ("festa",))
    assert matches(chosen, compact(result(outfit="festa")))
    assert not matches(chosen, compact(EXAMPLE_RESULT))


@pytest.mark.parametrize(
    ("framing", "aspect", "rapida", "alta"),
    [
        ("close-up", "portrait", (832, 1216), (1248, 1824)),
        ("portrait", "portrait", (832, 1216), (1248, 1824)),
        ("upper body", "portrait", (832, 1216), (1248, 1824)),
        ("cowboy shot", "portrait", (832, 1216), (1248, 1824)),
        ("full body", "tall", (768, 1344), (1152, 2016)),
        ("wide shot", "wide", (1344, 768), (2016, 1152)),
    ],
)
def test_auto_maps_each_framing_to_its_size(
    framing: Framing, aspect: str, rapida: tuple[int, int], alta: tuple[int, int]
) -> None:
    resolved = resolve_aspect("auto", framing)
    assert resolved == aspect
    assert final_size("rapida", resolved) == rapida
    assert final_size("alta", resolved) == alta


def test_every_framing_is_mapped_a_fixed_aspect_wins_and_alta_sizes_are_multiples_of_8() -> None:
    for framing in get_args(Framing):
        assert resolve_aspect("auto", framing) in FIRST_PASS_SIZES
        assert resolve_aspect("square", framing) == "square"
    for aspect in FIRST_PASS_SIZES:
        width, height = final_size("alta", aspect)
        assert (width % 8, height % 8) == (0, 0)


def test_request_tags_take_vocabulary_words_and_prefer_the_longer_phrase() -> None:
    found = request_tags("Mandami una foto con un sorriso leggero, seduta, in controluce", VOCABULARY)
    assert found["expression"] == ("light smile",)
    assert found["pose"] == ("sitting",)
    assert found["lighting"] == ("backlighting",)
    assert request_tags("una foto qualsiasi", VOCABULARY) == {"expression": (), "pose": (), "lighting": ()}


def test_the_fallback_scene_is_upper_body_in_the_usual_outfit_with_the_request_words() -> None:
    scene = fallback_scene("fammi vedere come sorridi, seduta al tavolo", VOCABULARY)
    assert isinstance(scene, ImageScene)
    assert (scene.framing, scene.angle, scene.outfit) == ("upper body", None, "usual")
    assert scene.pose == ["sitting"]
    assert scene.location == scene.objects == scene.scene_clothing == scene.extra_negative == []


@pytest.mark.anyio
async def test_invalid_output_after_the_repair_leads_to_the_fallback_scene() -> None:
    runtime = ScriptedRuntime(compact(result(outfit="gala")), "not json")
    stage = ImagePromptStage(runtime, NoMemories())
    image = ImagePromptRequest(card=card(), request="mandami una foto seduta", preset="illustrious", quality="alta")
    generated = await stage.generate_scene(image, [], "it", outfit_choices(image.card.visual), "job-1")
    assert (generated.fallback, generated.attempts) == (True, 2)
    scene = generated.scene
    assert (scene.framing, scene.outfit, scene.pose) == ("upper body", "usual", ["sitting"])
    assert all(request.grammar == scene_grammar(VOCABULARY, EXAMPLE_OUTFITS) for request in runtime.requests)
    assert "gala" in runtime.requests[1].prompt  # The repair carries the refused output.


@pytest.mark.anyio
async def test_a_valid_scene_is_kept_and_the_fallback_keeps_the_outfit_the_form_picked() -> None:
    image = ImagePromptRequest(card=card(), request="foto", preset="noobai", quality="rapida", outfit="festa")
    stage = ImagePromptStage(ScriptedRuntime(compact(result(outfit="festa"))), NoMemories())
    kept = await stage.generate_scene(image, [], "it", ("festa",), "job-2")
    assert (kept.fallback, kept.attempts, kept.scene.outfit) == (False, 1, "festa")
    failing = ImagePromptStage(ScriptedRuntime("{}", "{}"), NoMemories())
    fallback = await failing.generate_scene(image, [], "it", ("festa",), "job-3")
    assert (fallback.fallback, fallback.scene.outfit) == (True, "festa")


def test_the_prompt_lists_vocabulary_wardrobe_and_closed_values_before_the_data() -> None:
    prompt = render_prompt(
        "gemma4",
        visual=card().visual,
        setting="Genova, oggi",
        recent=[],
        request="mandami una foto al porto",
        language="it",
        outfits=EXAMPLE_OUTFITS,
        vocabulary=VOCABULARY,
        repair=None,
    )
    assert "smile (sorriso, sorridente, sorride)" in prompt
    assert "framing: close-up, portrait, upper body, cowboy shot, full body, wide shot" in prompt
    assert '"key":"festa","descrizione":"Festa"' in prompt
    assert prompt.index("Esempio.") < prompt.index("Richiesta: mandami una foto al porto")
    assert "Messaggi recenti:\nnessuno" in prompt


def test_the_prompt_carries_the_current_moment_only_while_real_time_gives_one() -> None:
    """ADR 0061: the scene reads the chat's `Adesso è …` line and rule 7 asks for its time of day."""

    def prompt(moment: str) -> str:
        return render_prompt(
            "gemma4",
            visual=card().visual,
            setting="Genova",
            recent=[],
            request="mandami un selfie",
            language="it",
            outfits=EXAMPLE_OUTFITS,
            vocabulary=VOCABULARY,
            repair=None,
            moment=moment,
        )

    late = prompt("Adesso è lunedì di notte, 2 novembre.")
    assert "Momento attuale: Adesso è lunedì di notte, 2 novembre." in late
    assert late.index("Ambientazione:") < late.index("Momento attuale:") < late.index("Richiesta: mandami un selfie")
    assert 'di notte e in tarda serata è "night"' in late
    assert "Momento attuale:" not in prompt("")


def previous_photo(minutes_ago: int = 20, outfit: str = "scene") -> PreviousPhoto:
    return PreviousPhoto(
        outfit=outfit,
        scene_clothing=("oversized sweater", "shorts"),
        location=("bedroom", "indoors"),
        time_of_day="sunset",
        minutes_ago=minutes_ago,
    )


def scene_prompt(
    caption: str = "",
    previous: PreviousPhoto | None = None,
    recent: Sequence[RecentMessage] = (RecentMessage("user", "Dove sei?"),),
    group: str = "",
) -> str:
    return render_prompt(
        "gemma4",
        visual=card().visual,
        setting="Genova",
        recent=recent,
        request="mandami una foto",
        language="it",
        outfits=EXAMPLE_OUTFITS,
        vocabulary=VOCABULARY,
        repair=None,
        caption=caption,
        previous=previous,
        group=group,
    )


def test_the_prompt_carries_the_caption_and_a_recent_previous_photo_before_the_request() -> None:
    """ADR 0070: the photo shows what its caption says and starts from the chat's previous photo."""
    prompt = scene_prompt("Sono in camera con il maglione largo!", previous_photo(minutes_ago=20))
    caption = "Messaggio che accompagna l'immagine: Sono in camera con il maglione largo!"
    previous = (
        "Ultima foto di questa chat, mandata 20 minuti fa:\n"
        '{"outfit":"scene","scene_clothing":["oversized sweater","shorts"],"location":["bedroom","indoors"],'
        '"time_of_day":"sunset"}'
    )
    assert caption in prompt
    assert previous in prompt
    assert prompt.index("Messaggi recenti:") < prompt.index(caption) < prompt.index(previous)
    assert prompt.index(previous) < prompt.index("Richiesta: mandami una foto\n")
    assert (
        '11. Se c\'è "Ultima foto", la nuova foto è scattata dopo quella: copia "outfit" e "scene_clothing"' in prompt
    )
    assert "rifiuta o smentisce la richiesta (un altro luogo, altri vestiti), vale il messaggio." in prompt
    assert 'I vestiti non vanno mai in "objects".' in prompt


def test_the_prompt_leaves_out_an_empty_caption_and_an_old_or_missing_previous_photo() -> None:
    assert PREVIOUS_PHOTO_MAX_MINUTES == 360
    for prompt in (
        scene_prompt(),
        scene_prompt("  ", previous_photo(minutes_ago=PREVIOUS_PHOTO_MAX_MINUTES + 1)),
        scene_prompt(previous=previous_photo(minutes_ago=-5)),
    ):
        assert "Messaggio che accompagna l'immagine" not in prompt
        assert "Ultima foto di questa chat" not in prompt
    assert "mandata 6 ore fa" in scene_prompt(previous=previous_photo(minutes_ago=PREVIOUS_PHOTO_MAX_MINUTES))
    assert "mandata adesso" in scene_prompt(previous=previous_photo(minutes_ago=1))
    assert "mandata un'ora fa" in scene_prompt(previous=previous_photo(minutes_ago=75))


def test_only_the_scene_prompt_of_a_group_tells_who_is_in_the_image() -> None:
    """ADR 0090: the messages of the other members carry their names, and what those say of themselves is not of the
    character of the image. The rest of the prompt is that of any other chat."""
    told = [RecentMessage("character", "Sono al lavoro."), RecentMessage("user", "Dove sei?")]
    line = group_line("Nerea", ["Ilario", "Tessa"])
    assert line == (
        "Questa è una chat di gruppo. Il personaggio dell'immagine è Nerea. Chiunque altro scriva (Ilario e Tessa) è "
        "in un altro posto e non è nell'immagine: i luoghi, i vestiti e le azioni di cui parla sono i suoi."
    )
    recent = [RecentMessage("character", "Io al mare.", "Ilario"), *told]
    prompt = scene_prompt(recent=recent, group=line)
    lines = "Messaggi recenti:\nIlario: Io al mare.\nPersonaggio: Sono al lavoro.\nUtente: Dove sei?\n"
    assert f"{line}\n\n{lines}" in prompt
    assert prompt.replace(f"{line}\n\n", "").replace("Ilario: Io al mare.\n", "") == scene_prompt(recent=told)


@pytest.mark.parametrize(
    ("scene", "name", "language", "read"),
    [
        ("un selfie di Luna sul divano", "Luna", "it", "un selfie del personaggio sul divano"),
        ("Luna che impasta la pizza", "Luna", "it", "il personaggio che impasta la pizza"),
        ("la luna sopra le mani di Luna", "Luna", "it", "la luna sopra le mani del personaggio"),
        ("la Luna piena sul mare", "Luna", "it", "la Luna piena sul mare"),
        ("il riflesso della Luna sull'acqua", "Luna", "it", "il riflesso della Luna sull'acqua"),
        ("il Sole che cala dietro le barche", "Sole", "it", "il Sole che cala dietro le barche"),
        ("lo zaino rosso di Stella", "Stella", "it", "lo zaino rosso del personaggio"),
        ("il cane accanto a Luna", "Luna", "it", "il cane accanto al personaggio"),
        ("il cane con Luna", "Luna", "it", "il cane con il personaggio"),
        ("un selfie di Anna Maria", "Anna Maria", "it", "un selfie del personaggio"),
        ("un selfie di Anna", "Anna Maria", "it", "un selfie del personaggio"),
        ("il cappotto di Jean-Luc", "Jean-Luc", "it", "il cappotto del personaggio"),
        ("il lago di Lunaria", "Luna", "it", "il lago di Lunaria"),
        ("Luna's hands on the piano", "Luna", "en", "the character's hands on the piano"),
        ("a selfie of Luna on the sofa", "Luna", "en", "a selfie of the character on the sofa"),
        ("un selfie de Luna", "Luna", "fr", "un selfie de il personaggio"),
        ("Lunas Hände auf dem Klavier", "Luna", "de", "il personaggio Hände auf dem Klavier"),
        ("un selfie di D'Angelo", "D\u2019Angelo", "it", "un selfie del personaggio"),
        ("un selfie di Luna", "", "it", "un selfie di Luna"),
        ("la mappa aperta sul tavolo", "Luna", "it", "la mappa aperta sul tavolo"),
    ],
)
def test_the_scene_of_an_offer_calls_the_character_as_the_rules_do(
    scene: str, name: str, language: str, read: str
) -> None:
    """T-IMG-29: by name it would be somebody else, or, for a Luna, the moon."""
    assert unnamed(scene, name, language) == read


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("offered", "read"), [(True, "un selfie del personaggio, seduto"), (False, "un selfie di Nerea, seduto")]
)
async def test_the_name_in_the_scene_of_an_offer_stays_out_of_the_scene_prompt(offered: bool, read: str) -> None:
    """T-IMG-29: a name that the user wrote stays, because it may be anybody's."""
    runtime = ScriptedRuntime(compact(result()))
    image = ImagePromptRequest(
        card=card(), request="un selfie di Nerea, seduto", preset="noobai", quality="alta", offered=offered
    )
    prepared = await ImagePromptStage(runtime, NoMemories()).run(image, None, "job-7")
    assert not prepared.scene.fallback
    [asked] = runtime.requests
    assert f"Richiesta: {read}" in asked.prompt
    assert ("Nerea" in asked.prompt) is not offered


def test_the_fallback_scene_keeps_a_recent_previous_photo_place_time_and_its_own_clothes() -> None:
    kept = fallback_scene("mandami una foto", VOCABULARY, "scene", previous_photo())
    assert (kept.outfit, kept.scene_clothing) == ("scene", ["oversized sweater", "shorts"])
    assert (kept.location, kept.time_of_day) == (["bedroom", "indoors"], "sunset")
    other_outfit = fallback_scene("mandami una foto", VOCABULARY, "festa", previous_photo())
    assert (other_outfit.scene_clothing, other_outfit.location) == ([], ["bedroom", "indoors"])
    old = fallback_scene("mandami una foto", VOCABULARY, "scene", previous_photo(minutes_ago=400))
    assert (old.scene_clothing, old.location, old.time_of_day) == ([], [], None)


@pytest.mark.anyio
async def test_the_stage_shows_the_caption_and_the_fallback_follows_the_previous_photo() -> None:
    image = ImagePromptRequest(
        card=card(), request="un'altra foto", preset="noobai", quality="rapida", previous=previous_photo()
    )
    runtime = ScriptedRuntime("{}", "{}")
    stage = ImagePromptStage(runtime, NoMemories())
    generated = await stage.generate_scene(image, [], "it", EXAMPLE_OUTFITS, "job-4", caption="Sempre qui in camera")
    assert "Messaggio che accompagna l'immagine: Sempre qui in camera" in runtime.requests[0].prompt
    assert "Ultima foto di questa chat, mandata 20 minuti fa" in runtime.requests[0].prompt
    assert (generated.fallback, generated.scene.outfit) == (True, "scene")
    assert generated.scene.location == ["bedroom", "indoors"]
    picked = replace(image, outfit="festa")
    form = await ImagePromptStage(ScriptedRuntime("{}", "{}"), NoMemories()).generate_scene(
        picked, [], "it", ("festa",), "job-5"
    )
    assert form.scene.outfit == "festa"  # The form's outfit wins over the previous photo's.
    locked = await ImagePromptStage(ScriptedRuntime("{}", "{}"), NoMemories()).generate_scene(
        image, [], "it", ("usual", "festa"), "job-6"
    )
    assert (locked.scene.outfit, locked.scene.scene_clothing) == ("usual", [])
