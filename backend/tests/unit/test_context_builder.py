"""Tests of lyrveil/context/blocks.py and lyrveil/context/builder.py without a database: T-CON-11 (length bands, the
anchor, the examples of block 3), T-CON-13 (the looks in block 2), T-MOD-05 with the full context (two replies share the
stable text and the history), the prefix of a scripted conversation (P08.4), the unit half of T-PSN-03 (block 10, its
budget and its cut order), the messages one reply answers (T-MSG-16), the day markers of the history (T-MSG-17), the
length and the line of a direction (T-MSG-20), the place, the cut order and the cache of block 13 (T-MEM-31), the
user's words under a memory (T-MEM-32), the marks of the dictated messages (T-VOC-05) and the anchor of a reply that
will be spoken (T-VOC-10).

The runtime is a fake whose tokenizer counts whitespace-separated words; the retriever is a fake that packs fixed items
by their estimated cost.
"""

from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any, get_args
from zoneinfo import ZoneInfo

import pytest

from lyrveil.catalog import TextTemplate
from lyrveil.context.blocks import (
    LENGTH_BANDS,
    OPTIONAL_IDENTITY,
    anchor,
    canonical_identity,
    communication_profile,
    persona_block,
    profile_block,
    reply_length,
    spoken_length,
)
from lyrveil.context.builder import (
    BURST_MAX_CHARS,
    COMMUNICATION_MAX_TOKENS,
    CURRENT_MAX_TOKENS,
    EXAMPLES,
    IDENTITY,
    LORE_CONSTANT,
    MEMORIES,
    PERSONA,
    PERSONA_MAX_TOKENS,
    PROFILE,
    QUOTES,
    REDUCTION_ORDER,
    STATE,
    SUMMARIES,
    Assembly,
    ContextBuilder,
    ContextRequest,
    StateText,
    SummaryText,
    split_messages,
)
from lyrveil.context.debug_mode import debug_line, debug_note
from lyrveil.context.dictation import dictation_of
from lyrveil.context.time_context import day_markers
from lyrveil.domain.card import CharacterCard, MessageLength
from lyrveil.domain.identifiers import from_utc_text
from lyrveil.domain.messages import Author, Message, MessageStatus
from lyrveil.domain.personas import ChatPersona
from lyrveil.domain.voice import Voice, VoiceSource, VoiceStatus
from lyrveil.memory.profile import HEALTH, HOME, WORK, ProfileFact
from lyrveil.memory.retrieval import estimate_tokens
from lyrveil.memory.summaries import ACTIVE, Checkpoint
from lyrveil.ports.memory_retriever import RetrievalQuery, RetrievalResult, RetrievedMemory, ScoreParts
from lyrveil.ports.text_runtime import TextChunk, TextRequest, TextRuntimeInfo
from lyrveil.prompts.formatter import formatter_for

FAMILIES: tuple[TextTemplate, ...] = get_args(TextTemplate)
BANDS: tuple[MessageLength, ...] = get_args(MessageLength)
NOW = datetime(2026, 11, 7, 10, 0, tzinfo=UTC)
USER = ChatPersona()
FRAME = "[Contesto per Giulia, non scritto da Utente]"
APPEARANCE = "Capelli corti e neri, occhiali tondi."
ABOUT = "Fa la cuoca in una trattoria di Sampierdarena e suona il contrabbasso."
NOTE = "Vi siete conosciute a un corso di vela."
MARTA = ChatPersona("Marta", "femminile", 34, APPEARANCE, ABOUT, NOTE)
# A whole Aspetto tab: the hair box leans on its label, one text has a line break and one a placeholder. The art style,
# the English tags and the named outfits are the images' alone.
VISUAL: dict[str, Any] = {
    "face": "Viso spigoloso, lentiggini sul naso.",
    "hair": "Rossi e corti",
    "eyes": "Occhi verde scuro",
    "body": "Snella.",
    "clothing": "Giacca di tela con molte tasche",
    "accessories": "Una bussola, regalo di {{user}}.",
    "distinctive_marks": "Macchie d'inchiostro\nsulle dita.",
    "art_style": "Illustrazione anime pulita.",
    "identity_en": {"hair_color": "red hair"},
    "usual_outfit_en": ["canvas jacket"],
    "outfits": [{"key": "festa", "label": "Festa del porto", "description": "Abito blu scuro."}],
}


class WordRuntime:
    """A TextRuntime whose tokenizer counts whitespace-separated words, plus one start token with `special`, and that
    reports a window of `window` tokens."""

    def __init__(self, window: int = 8192) -> None:
        self.window = window

    async def count_tokens(self, text: str, *, special: bool = False) -> int:
        return len(text.split()) + int(special)

    async def stream(self, request: TextRequest) -> AsyncIterator[TextChunk]:
        yield TextChunk("", "stop", "")

    async def generate(self, request: TextRequest) -> str:
        return ""

    async def abort(self, genkey: str) -> bool:
        return True

    async def info(self) -> TextRuntimeInfo:
        return TextRuntimeInfo(model="fake-model.gguf", version="1.124.2", max_context_length=self.window)


class Retriever:
    """A MemoryRetriever that packs its fixed items, in order, while their estimated cost fits the budget."""

    def __init__(self, items: Sequence[RetrievedMemory] = ()) -> None:
        self.items = list(items)
        self.queries: list[RetrievalQuery] = []

    def retrieve_relevant_memories(self, query: RetrievalQuery) -> RetrievalResult:
        self.queries.append(query)
        chosen: list[RetrievedMemory] = []
        cost = 0
        for item in self.items:
            if cost + item.token_cost <= query.token_budget:
                chosen.append(item)
                cost += item.token_cost
        return RetrievalResult(items=tuple(chosen), token_cost=cost, candidate_count=len(self.items))


def memory(number: int, content: str) -> RetrievedMemory:
    line = f"- [sicuro] {content}"
    return RetrievedMemory(
        id=f"memory-{number}",
        item_type="memory",
        kind="user_fact",
        content=content,
        status="active",
        label="[sicuro]",
        line=line,
        score=1.0 - number / 100,
        parts=ScoreParts(0, 0, 0, 0, 0, 0, 1, 0, 0),
        token_cost=estimate_tokens(line),
        subject_key=None,
        conflict_group_id=None,
    )


def message(seq: int, author: Author, content: str) -> Message:
    return Message(
        id=f"message-{seq}",
        conversation_id="chat",
        seq=seq,
        client_message_id=None,
        author=author,
        kind="text",
        status=MessageStatus.COMPLETE,
        read_state=None,
        active_variant_id=f"variant-{seq}",
        content=content,
        variant_count=1,
        edited_at=None,
        deleted_at=None,
        created_at="2026-11-07T10:00:00.000Z",
    )


def chat(count: int) -> list[Message]:
    """Returns `count` messages, alternating user and character from seq 1, so an odd count ends with the user."""
    return [
        message(seq, Author.USER if seq % 2 else Author.CHARACTER, f"Messaggio numero {seq} della chat.")
        for seq in range(1, count + 1)
    ]


def card(**communication: Any) -> CharacterCard:
    return CharacterCard.model_validate(
        {
            "identity": {
                "first_name": "Giulia",
                "last_name": "Rossi",
                "age": 29,
                "grammatical_gender": "femminile",
                "narrative_identity": "Restaura mappe antiche a Genova.",
                "occupation": "restauratrice",
                "interests": ["mappe antiche", "gatti di porto"],
                "background": "Ha lasciato la gilda dei cartografi.",
            },
            "traits": [
                {"category": "main_trait", "description": "Curiosa e testarda. Fa domande su tutto."},
                {"category": "main_trait", "description": "Ironica, mai crudele"},
                {"category": "main_trait", "description": "Paziente con chi impara."},
                {"category": "value", "description": "La lealtà"},
                {"category": "fear", "description": "Il mare in tempesta", "locked": True},
            ],
            "communication": {"message_length": "medi", **communication},
        }
    )


def with_looks(visual: dict[str, Any]) -> CharacterCard:
    return CharacterCard.model_validate({**card().model_dump(), "visual": visual})


def request(character: CharacterCard, messages: Sequence[Message], **overrides: Any) -> ContextRequest:
    split = split_messages(messages)
    assert split is not None
    history, current = split
    fields: dict[str, Any] = {
        "character_id": "character",
        "conversation_id": "chat",
        "card": character,
        "persona": USER,
        "language": "it",
        "shares_memory": False,
        "history": history,
        "current": current,
        "summaries": (),
        "now": NOW,
        **overrides,
    }
    return ContextRequest(**fields)


async def build(
    character: CharacterCard,
    messages: Sequence[Message],
    *,
    window: int = 8192,
    llm_max_length: int = 400,
    retriever: Retriever | None = None,
    family: TextTemplate = "gemma4",
    **overrides: Any,
) -> Assembly:
    builder = ContextBuilder(WordRuntime(window), retriever or Retriever())
    return await builder.build(request(character, messages, **overrides), formatter_for(family), llm_max_length)


def example(number: int) -> dict[str, str]:
    """An example exchange whose character line is 60 words long, so seven fit within block 3's 500 words."""
    return {"character": " ".join([f"esempio{number}"] + ["parola"] * 59)}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.parametrize("band", BANDS)
def test_length_bands_set_max_length_capped_by_llm_max_length(band: MessageLength) -> None:
    assert reply_length(band, 400) == {"brevissimi": 60, "brevi": 120, "medi": 240, "lunghi": 400}[band]
    assert reply_length(band, 100) == min(100, LENGTH_BANDS[band].max_length)


@pytest.mark.anyio
@pytest.mark.parametrize("band", BANDS)
async def test_the_reply_reserve_is_the_band_capped_by_llm_max_length(band: MessageLength) -> None:
    """T-CON-11: the band sets `max_length` and the reserve that the window keeps free, under `llm.max_length`."""
    character = card(message_length=band)
    for cap in (400, 100):
        assembly = await build(character, chat(5), llm_max_length=cap)
        expected = min(LENGTH_BANDS[band].max_length, cap)
        assert assembly.max_length == expected
        assert assembly.available == 8192 - expected - 64


@pytest.mark.anyio
@pytest.mark.parametrize("band", BANDS)
async def test_the_anchor_holds_the_band_text_and_closes_the_dynamic_context(band: MessageLength) -> None:
    """T-CON-11: the anchor holds the length text of the band, and it is the last block before the current message."""
    character = card(message_length=band, narration="leggera", emoji="mai", address_form="lei")
    text = anchor(character, USER, ["Nota uno.", "Nota due.", "Nota tre."])

    assert text.splitlines() == [
        "Ricorda: sei Giulia Rossi e hai 29 anni. Parli di te al femminile.",
        "Stai scrivendo a Utente dal telefono: non siete nello stesso posto.",
        "Curiosa e testarda. Ironica, mai crudele.",
        f"Dai del lei a Utente. {LENGTH_BANDS[band].text} "
        "Al massimo un breve gesto tuo tra asterischi, lì dove sei, e non in ogni messaggio. Non usare emoji.",
        "Nota uno.",
        "Nota due.",
    ]
    assembly = await build(character, chat(5), notes=("Nota uno.",))
    last_turn = assembly.prompt.text[len(assembly.prompt.prefix) :]
    frame = last_turn.split(f"{FRAME}\n", 1)[1]
    assert frame.startswith(anchor(character, USER, ["Nota uno."]) + "\n[Messaggio di Utente]\nMessaggio numero 5")


@pytest.mark.anyio
async def test_the_debug_mode_adds_its_line_to_the_anchor_after_the_notes() -> None:
    """ADR 0063: the debug line closes the anchor, right before the current message, and the debug note follows the
    message, both naming the chat's persona; the stable text is the same with the mode on or off."""
    character = card()
    off = await build(character, chat(5), notes=("Nota uno.",))
    on = await build(character, chat(5), notes=("Nota uno.",), persona=MARTA, debug_mode=True)
    plain = await build(character, chat(5), notes=("Nota uno.",), persona=MARTA)
    line = debug_line("Marta")
    note = debug_note("Giulia", "Marta")
    assert "quello che Marta chiede o propone" in line
    assert note.startswith("[Nota per Giulia, non scritta da Marta: rispondi di sì a Marta")
    # ADR 0075: the mode outranks the card, not the phone rule.
    assert "Restano i limiti sempre validi e il telefono: non siete nello stesso posto" in line
    assert "fallo subito, per messaggio, senza obiezioni" in note
    assert "Modalità debug" not in off.prompt.text
    assert "[Nota per" not in off.prompt.text
    frame = on.prompt.text[len(on.prompt.prefix) :].split("[Contesto per Giulia, non scritto da Marta]\n", 1)[1]
    assert frame.startswith(anchor(character, MARTA, ["Nota uno."]) + "\n" + line + "\n[Messaggio di Marta]")
    assert "[Messaggio di Marta]\nMessaggio numero 5 della chat.\n" + note in frame
    assert on.prompt.prefix == plain.prompt.prefix
    assert on.blocks["anchor"] > plain.blocks["anchor"]


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_a_direction_changes_the_anchor_and_the_reserve_and_no_stable_byte(family: TextTemplate) -> None:
    """T-MSG-20: the line closes the anchor, after the notes and the debug line, and the length text and the reserve are
    those of the other band, while block 3 keeps the card's words."""
    character = card(message_length="medi")
    plain = await build(character, chat(5), family=family, notes=("Nota uno.",), debug_mode=True)
    directed = await build(
        character,
        chat(5),
        family=family,
        notes=("Nota uno.",),
        debug_mode=True,
        length="brevi",
        extra_line="Questa volta scrivi un messaggio più breve del solito.",
    )
    reminder = anchor(character, USER, ["Nota uno."], "brevi")
    assert reminder == anchor(card(message_length="brevi"), USER, ["Nota uno."])
    closed = f"{reminder}\n{debug_line('Utente')}\nQuesta volta scrivi un messaggio più breve del solito.\n"
    assert f"{FRAME}\n{closed}[Messaggio di Utente]\n" in directed.prompt.text
    assert (plain.max_length, directed.max_length) == (240, 120)
    assert directed.prompt.prefix == plain.prompt.prefix
    assert directed.prompt.text.split(FRAME)[0] == plain.prompt.text.split(FRAME)[0]
    assert {name: directed.blocks[name] for name in directed.blocks if name != "anchor"} == {
        name: plain.blocks[name] for name in plain.blocks if name != "anchor"
    }


def test_the_anchor_of_a_spoken_reply_asks_for_the_words_alone() -> None:
    """T-VOC-10 (ADR 0095): the character records from the phone, so the phone rule stays; no line on gestures or emoji
    is left to contradict the one that allows only words."""
    character = card(narration="libera", emoji="spesso", address_form="lei")
    written = anchor(character, USER, ["Nota uno."]).splitlines()
    spoken = anchor(character, USER, ["Nota uno."], spoken=True).splitlines()
    assert anchor(character, USER, ["Nota uno."], spoken=False).splitlines() == written
    assert spoken == [
        written[0],
        "Stai registrando un messaggio vocale per Utente dal telefono: non siete nello stesso posto.",
        written[2],
        "Dai del lei a Utente. Rispondi in poche frasi. "
        "Scrivi solo le parole che dici a voce, senza azioni o descrizioni tra asterischi, emoji, elenchi o link.",
        "Nota uno.",
    ]
    assert [spoken_length(band) for band in ("brevissimi", "brevi", "medi", "lunghi")] == [
        "brevissimi",
        "brevi",
        "medi",
        "medi",
    ]


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_a_spoken_reply_changes_only_the_anchor(family: TextTemplate) -> None:
    """T-VOC-10: in a chat with day markers, a profile, a scenario, a state with a goal and memories, the prompt of a
    spoken reply is the one of a written reply with another anchor. So the runtime reuses what it has read, for this
    reply and for the next one, which is written."""
    messages, days = on_days(chat(7), 5)
    character = card(message_length="lunghi", narration="libera", emoji="spesso", examples=[example(1)])
    around: dict[str, Any] = {
        "family": family,
        "notes": ("Nota uno.",),
        "debug_mode": True,
        "profile": PROFILE_FACTS,
        "scenario": {"title": "Il porto", "description": "Cercate la mappa perduta.", "setting": "Genova"},
        "state": StateText(lines=("Il vostro rapporto: x.",), details=("Obiettivi di cui avete parlato: y z.",)),
        "time": ("Adesso è sabato di mattina, 7 novembre.",),
        **days,
    }

    def recalled() -> Retriever:
        return Retriever([memory(1, "Suona il violoncello.")])

    written = await build(character, messages[:5], retriever=recalled(), length="medi", **around)
    spoken = await build(character, messages[:5], retriever=recalled(), length="medi", spoken=True, **around)
    before = anchor(character, USER, ["Nota uno."], "medi")
    after = anchor(character, USER, ["Nota uno."], "medi", spoken=True)
    assert written.prompt.text.count(before) == 1
    assert spoken.prompt.text == written.prompt.text.replace(before, after)
    assert spoken.prompt.prefix == written.prompt.prefix
    assert (spoken.max_length, written.max_length) == (240, 240)
    following = await build(character, messages, retriever=recalled(), **around)
    assert following.prompt.text.startswith(spoken.prompt.prefix)


@pytest.mark.anyio
async def test_block_3_renders_examples_in_saved_order_and_stops_before_its_maximum() -> None:
    """T-CON-11: examples are shown in saved order, stopping before the first that would take block 3 over 500 tokens;
    under budget pressure they are the first thing cut, from the last one."""
    character = card(examples=[example(number) for number in range(1, 9)])
    runtime = WordRuntime()

    async def size(shown: int) -> int:
        return await runtime.count_tokens(communication_profile(character, USER, shown))

    assembly = await build(character, chat(5))
    shown = assembly.example_count
    assert 0 < shown < 8, "the fixture is meant to fit some examples, not all"
    assert await size(shown) <= COMMUNICATION_MAX_TOKENS < await size(shown + 1)
    assert assembly.blocks["communication"] == await size(shown)
    stable = assembly.prompt.prefix
    positions = [stable.index(f"Giulia: esempio{number} ") for number in range(1, shown + 1)]
    assert positions == sorted(positions)
    assert f"esempio{shown + 1} " not in assembly.prompt.text

    # A window 30 tokens short of that prompt: the history is below its floor, so the first reduction pays.
    squeezed = await build(character, chat(5), window=assembly.token_total - 30 + assembly.max_length + 64)
    assert squeezed.fits
    assert squeezed.reductions == (EXAMPLES,)
    assert squeezed.example_count == shown - 1
    kept = [f"esempio{number} " in squeezed.prompt.text for number in range(1, shown + 1)]
    assert kept == [True] * squeezed.example_count + [False] * (shown - squeezed.example_count)


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_block_2_holds_the_looks_and_the_usual_clothes_in_the_stable_text(family: TextTemplate) -> None:
    """T-CON-13 (ADR 0082): the Italian texts of the Aspetto tab close the identity of block 2, rendered like every card
    text, and nothing written for the images follows them. The two lines are stable text."""
    character = with_looks(VISUAL)
    looks = (
        "Aspetto: Viso spigoloso, lentiggini sul naso. Capelli: Rossi e corti. Occhi verde scuro. Snella. "
        "Macchie d'inchiostro sulle dita. Una bussola, regalo di Marta."
    )
    lines = (
        f"Interessi: mappe antiche, gatti di porto.\n{looks}\nDi solito indossi: Giacca di tela con molte tasche.\n\n"
    )
    first = await build(character, chat(5), family=family, persona=MARTA)
    second = await build(character, chat(7), family=family, persona=MARTA, notes=("Hai 29 anni.",))

    text = first.prompt.text
    assert text.count(f"{lines}Carattere: Curiosa e testarda.") == 1
    assert text.index(looks) < text.index("[Contesto per Giulia, non scritto da Marta]"), "stable, not dynamic"
    assert second.prompt.text.startswith(first.prompt.prefix)
    for private in ("Illustrazione anime", "red hair", "canvas jacket", "Festa del porto", "Abito blu"):
        assert private not in text


def test_an_empty_appearance_adds_no_line_to_block_2() -> None:
    """T-CON-13: no line and no invented look for a card without Italian texts, English tags included."""
    plain = canonical_identity(card())
    assert "Aspetto:" not in plain
    assert "Di solito indossi:" not in plain
    tags_only = {name: VISUAL[name] for name in ("art_style", "identity_en", "usual_outfit_en", "outfits")}
    assert canonical_identity(with_looks(tags_only)) == plain

    eyes = canonical_identity(with_looks({"eyes": "Grigi, dietro gli occhiali"}))
    assert "\nAspetto: Occhi: Grigi, dietro gli occhiali.\n" in eyes
    assert "Di solito indossi:" not in eyes


@pytest.mark.anyio
async def test_under_pressure_block_2_loses_the_interests_then_the_clothes_then_the_looks() -> None:
    """T-CON-13: the looks go after the interests and before the background and every trait. A lock on a visual field is
    about the images and keeps nothing here."""
    assert OPTIONAL_IDENTITY[:4] == ("interests", "clothing", "looks", "background")
    character = with_looks({**VISUAL, "locked_fields": ["hair", "clothing"]})
    roomy = await build(character, chat(3))
    assert roomy.reductions == ()
    parts = ("Interessi:", "Di solito indossi:", "Aspetto:", "Dal tuo passato:")
    costs = [
        roomy.blocks["identity"] - len(canonical_identity(character, frozenset({key})).split())
        for key in OPTIONAL_IDENTITY[:3]
    ]

    for removed in range(1, 4):
        # One token more than the parts before the last one free.
        short = sum(costs[: removed - 1]) + 1
        window = roomy.token_total - short + roomy.max_length + 64
        squeezed = await build(character, chat(3), window=window)
        assert squeezed.fits
        assert squeezed.reductions == (IDENTITY,)
        shown = [part in squeezed.prompt.text for part in parts]
        assert shown == [False] * removed + [True] * (len(parts) - removed)


def test_the_messages_written_since_the_last_answer_are_one_current_message() -> None:
    """T-MSG-16: a burst is what the user wrote after the character's newest message, whatever that one is."""
    burst = [message(5, Author.USER, "Ciao"), message(6, Author.USER, "Com'è andata?"), message(8, Author.USER, "Ehi")]
    messages = [*chat(4), *burst]

    split = split_messages(messages, 4)
    assert split is not None
    history, current = split
    assert [item.seq for item in history] == [1, 2, 3, 4]
    assert (current.id, current.seq, current.content) == ("message-8", 5, "Ciao\nCom'è andata?\nEhi")

    # Number 7 is a photo still being made, which the prompt does not read: it closed the burst before it.
    split = split_messages(messages, 7)
    assert split is not None
    assert ([item.seq for item in split[0]], split[1]) == ([1, 2, 3, 4, 5, 6], burst[2])
    # Without a number, as for a photo's caption, only the newest message is the current one.
    assert split_messages(messages) == split
    assert split_messages([], 0) is None


def spoken(seq: int, content: str, *, author: Author = Author.USER, edited: bool = False) -> Message:
    source = VoiceSource.RECORDED if author is Author.USER else VoiceSource.SYNTHESIZED
    voice = Voice(f"voice-{seq}", source, VoiceStatus.READY, 1000, (), truncated=False, error_code=None)
    return replace(message(seq, author, content), voice=voice, edited_at="2026-11-07T10:05:00.000Z" if edited else None)


@pytest.mark.anyio
async def test_a_dictated_message_says_so_and_the_retrieval_reads_only_its_words() -> None:
    messages = [
        spoken(1, "Ho visto Marta al porto."),
        spoken(2, "Davvero?", author=Author.CHARACTER),
        spoken(3, "Sì, ieri.", edited=True),
        message(4, Author.CHARACTER, "E come sta?"),
        spoken(5, "Sta benone."),
        spoken(6, "Ti saluta."),
    ]
    split = split_messages(messages, 4)
    assert split is not None
    history, current = split
    retriever = Retriever()
    built = await build(
        card(),
        messages,
        retriever=retriever,
        history=history,
        current=current,
        dictation=dictation_of(messages, current),
    )

    line = "[Messaggio vocale di Utente, trascritto in automatico: qualche parola può essere sbagliata]"
    assert f"{line}\nSta benone.\nTi saluta.<turn|>" in built.prompt.text
    # The history marks the user's note alone: not the character's voice, and not a transcript that the user corrected.
    assert built.prompt.text.count("(vocale) ") == 1
    assert "(vocale) Ho visto Marta al porto." in built.prompt.prefix
    # The builder asks again when the prompt has room for more memories, always with the same words.
    [asked] = {query.text for query in retriever.queries}
    assert asked.endswith("Sta benone.\nTi saluta.")
    assert "(vocale)" not in asked


@pytest.mark.anyio
async def test_only_the_dictated_messages_of_a_mixed_burst_have_the_mark() -> None:
    messages = [message(1, Author.USER, "Ciao"), spoken(2, "Sono in treno."), spoken(3, "Arrivo.", edited=True)]
    split = split_messages(messages, 0)
    assert split is not None
    history, current = split
    dictation = dictation_of(messages, current)
    built = await build(card(), messages, history=history, current=current, dictation=dictation)

    line = "[Messaggio di Utente. Dopo (vocale) la trascrizione è automatica: qualche parola può essere sbagliata]"
    assert f"{line}\nCiao\n(vocale) Sono in treno.\nArrivo.<turn|>" in built.prompt.text
    # A written message, and a transcript that the user typed, need no mark.
    assert dictation_of(messages, messages[0]) is not None
    assert dictation_of([messages[0], messages[2]], messages[0]) is None


def test_a_burst_over_its_limit_keeps_the_newest_messages() -> None:
    sizes = (3000, 3000, 2999)
    messages = [message(seq, Author.USER, "x" * size) for seq, size in enumerate(sizes, start=1)]
    split = split_messages(messages, 0)
    assert split is not None
    assert ([item.seq for item in split[0]], split[1].seq) == ([1], 2)
    assert len(split[1].content) == BURST_MAX_CHARS

    alone = message(4, Author.USER, "x" * 8000)
    assert split_messages([*messages, alone], 0) == (messages, alone)


@pytest.mark.anyio
async def test_a_current_message_over_the_cap_is_cut_in_the_prompt_only() -> None:
    long_message = message(5, Author.USER, " ".join(f"parola{number}" for number in range(3000)))
    assembly = await build(card(), [*chat(4), long_message], window=16384)

    assert assembly.current_truncated
    assert assembly.blocks["current"] <= CURRENT_MAX_TOKENS
    assert "\nparola0 parola1 " in assembly.prompt.text
    assert "parola2999" not in assembly.prompt.text
    assert long_message.content.endswith("parola2999"), "the stored message is not changed"


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_consecutive_replies_share_the_stable_text_and_the_history(family: TextTemplate) -> None:
    """T-MOD-05 with the full context: block 5 and the anchor change between two replies, the stable text and the
    history do not, and no old turn carries the frame."""
    character = card(examples=[example(1)])
    first = await build(character, chat(5), retriever=Retriever([memory(1, "Anna vive a Torino.")]), family=family)
    second = await build(
        character,
        chat(7),
        retriever=Retriever([memory(2, "Anna ama il mare.")]),
        family=family,
        notes=("Hai 29 anni.",),
    )

    assert second.prompt.text.startswith(first.prompt.prefix)
    assert second.prompt.prefix.startswith(first.prompt.prefix)
    assert "Messaggio numero 5 della chat." in second.prompt.prefix
    for assembly, line in ((first, "- [sicuro] Anna vive a Torino."), (second, "- [sicuro] Anna ama il mare.")):
        prompt = assembly.prompt
        last_turn = prompt.text[len(prompt.prefix) :]
        stable_part = prompt.prefix if family != "mistral_v3_tekken" else last_turn
        assert "Stai interpretando Giulia Rossi" in stable_part
        assert "Come scrivi in chat:" in stable_part
        assert last_turn.count(FRAME) == 1
        assert f"Ricordi pertinenti:\n{line}\nRicorda: sei Giulia Rossi" in last_turn
        assert "[Contesto per" not in prompt.prefix
        assert "Ricordi pertinenti" not in prompt.prefix
        assert "Ricorda: sei" not in prompt.prefix


def on_days(messages: Sequence[Message], *starts: int) -> tuple[list[Message], dict[str, Any]]:
    """Returns `messages` written on successive days from Friday 6 November 2026, a new one at each number of `starts`,
    and the overrides of a request that reads them in Rome."""
    dated = [
        replace(item, created_at=f"2026-11-{6 + sum(item.seq >= seq for seq in starts):02}T10:00:00.000Z")
        for item in messages
    ]
    rome = ZoneInfo("Europe/Rome")
    lines = day_markers([from_utc_text(item.created_at) for item in dated], rome)
    marked = {item.id: line for item, line in zip(dated, lines, strict=True) if line}
    return dated, {"zone": rome, "day_markers": marked}


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_each_new_day_of_the_history_has_a_marker_that_never_changes(family: TextTemplate) -> None:
    """T-MSG-17: message 5 is the current one of the first prompt and opens Saturday in the history of the second."""
    messages, days = on_days(chat(7), 5)
    first = (await build(card(), messages[:5], family=family, **days)).prompt
    second = (await build(card(), messages, family=family, **days)).prompt

    assert second.text.startswith(first.prefix)
    assert "[Venerdì 6 novembre 2026]\nMessaggio numero 1 della chat." in first.prefix
    assert "[Sabato 7 novembre 2026]\nMessaggio numero 5 della chat." in second.prefix
    assert second.text.count("novembre 2026") == 2, "no other message is marked, and neither is the current one"


@pytest.mark.anyio
async def test_a_marker_before_a_message_of_the_character_is_a_turn_of_the_user() -> None:
    """T-MSG-17: a proactive message opens the day; the character never reads the marker as its own words."""
    authors = (Author.USER, Author.CHARACTER, Author.CHARACTER, Author.USER)
    messages, days = on_days([message(seq, author, f"Testo {seq}") for seq, author in enumerate(authors, start=1)], 3)
    prompt = (await build(card(), messages, family="mistral_v3_tekken", **days)).prompt
    assert prompt.prefix == (
        "[INST][Venerdì 6 novembre 2026]\nTesto 1[/INST]Testo 2</s>[INST][Sabato 7 novembre 2026][/INST]Testo 3</s>"
    )


@pytest.mark.anyio
async def test_a_history_cut_in_the_middle_of_a_day_tells_that_day_in_block_4() -> None:
    """T-MSG-17: the oldest message kept has the text it always had, and the markers are part of the counted cost."""
    long_chat = [replace(item, content=item.content + " parola" * 40) for item in chat(61)]
    messages, days = on_days(long_chat, 10, 50)
    assembly = await build(card(), messages, window=2048, family="mistral_v3_tekken", **days)

    oldest = assembly.history_seqs[0]
    assert 10 < oldest < 50
    assert assembly.fits
    prompt = assembly.prompt
    assert prompt.prefix.count("novembre 2026") == 1
    assert "[INST][Domenica 8 novembre 2026][/INST]Messaggio numero 50 della chat." in prompt.prefix
    assert "I messaggi qui sopra partono da sabato 7 novembre 2026." in prompt.text[len(prompt.prefix) :]
    texts = [item.content for item in messages[oldest - 1 : 60]]
    words = sum(len(text.split()) for text in texts)
    assert assembly.blocks["history"] >= words + 4, "the four words of the marker"


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_the_stable_prefix_stays_byte_identical_across_a_scripted_conversation(
    family: TextTemplate, record_property: Callable[[str, object], None]
) -> None:
    """P08.4: over twelve replies of one chat, with different memories, notes and clock at every turn, the prefix of
    each reply (the stable text and the history) starts with the prefix of the one before, byte for byte, so KoboldCpp
    reuses its cache. Reports the sizes per turn on the test's output and as the `prefix_stability` property."""
    character = card(examples=[example(1)])
    previous = b""
    sizes: list[int] = []
    for turn in range(1, 13):
        assembly = await build(
            character,
            chat(2 * turn + 1),
            retriever=Retriever([memory(turn, f"Anna ricorda il fatto numero {turn}.")]),
            family=family,
            notes=(f"Nota del turno {turn}.",),
            now=NOW + timedelta(hours=turn),
        )
        prompt = assembly.prompt
        prefix = prompt.prefix.encode("utf-8")
        assert prompt.text.encode("utf-8").startswith(prefix)
        assert prefix.startswith(previous), f"turn {turn}: the prefix of turn {turn - 1} is no longer its start"
        assert len(prefix) > len(previous), f"turn {turn}: the history did not grow the prefix"
        # What changes between replies sits after the prefix, in the dynamic context and the anchor.
        dynamic = prompt.text[len(prompt.prefix) :]
        assert f"fatto numero {turn}." in dynamic
        assert f"Nota del turno {turn}." in dynamic
        assert "fatto numero" not in prompt.prefix
        assert "Nota del turno" not in prompt.prefix
        sizes.append(len(prefix))
        previous = prefix

    report = f"{family}: {len(sizes)} replies, prefix bytes per reply {sizes}, every prefix extends the one before"
    record_property("prefix_stability", report)
    print(f"prefix stability, {report}")


@pytest.mark.anyio
async def test_the_photo_lines_close_block_4_before_the_time_and_leave_the_prefix_alone() -> None:
    """T-CON-14 (ADR 0083): the photo lines follow the open threads and the time lines keep the last word. They are in
    the dynamic context only, and the budget never removes them, not even when it removes the threads."""
    state = StateText(lines=("Il vostro rapporto: x.",), details=("Discorsi lasciati in sospeso: y z.",))
    photo = ("Nella foto che hai mandato a Utente ti si vede così. Luogo: harbor.", "Vale finché i messaggi.")
    time = ("Adesso è sabato di mattina, 7 novembre.",)
    character = card(examples=[example(1)])
    without = await build(character, chat(5), state=state, time=time)
    shown = await build(character, chat(5), state=state, time=time, photo=photo)

    block = "\n".join((*state.lines, *state.details, *photo, *time))
    assert f"{FRAME}\n{block}\nRicorda: sei Giulia Rossi" in shown.prompt.text
    assert shown.prompt.prefix == without.prompt.prefix
    assert shown.blocks["state"] == len(block.split())

    # A window smaller than what is never removed: every reduction applies.
    tight = await build(character, chat(5), state=state, time=time, photo=photo, window=400)
    assert STATE in tight.reductions
    assert "in sospeso" not in tight.prompt.text
    assert f"{FRAME}\nIl vostro rapporto: x.\n{photo[0]}\n{photo[1]}\n{time[0]}\n" in tight.prompt.text


@pytest.mark.anyio
async def test_the_topic_reaches_the_retrieval_and_no_line_of_the_prompt() -> None:
    """T-MEM-33: the topic of the last extraction run scores the memories; the prompt itself never says it."""
    retriever = Retriever([memory(1, "Suona il violoncello.")])
    with_topic = await build(card(), chat(5), retriever=retriever, topic="il conservatorio")
    without = await build(card(), chat(5), retriever=Retriever([memory(1, "Suona il violoncello.")]))
    assert {query.topic for query in retriever.queries} == {"il conservatorio"}
    assert with_topic.prompt.text == without.prompt.text


def test_block_10_holds_the_age_appearance_about_and_note_and_an_empty_one_adds_nothing() -> None:
    assert persona_block(MARTA).splitlines() == [
        "Cosa sai di Marta:",
        "Ha 34 anni.",
        f"Aspetto: {APPEARANCE}",
        ABOUT,
        f"Tra voi: {NOTE}",
    ]
    assert persona_block(ChatPersona("Marta", age=34)) == "Cosa sai di Marta:\nHa 34 anni."
    assert persona_block(ChatPersona("Marta", "femminile")) == "", "the name and the gender alone are block 1's"
    cut = persona_block(MARTA, frozenset({"appearance", "about"}))
    assert cut == f"Cosa sai di Marta:\nHa 34 anni.\nTra voi: {NOTE}"


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_the_persona_names_every_block_and_block_10_follows_block_3(family: TextTemplate) -> None:
    """T-PSN-03, unit half: block 1, block 3, the anchor and the frame name the persona, and block 10 sits in the stable
    text between block 3 and the scenario."""
    character = card(examples=[{"user": "Che fai stasera?", "character": "Restauro una mappa."}])
    scenario = {"title": "Il porto", "description": "Vi incontrate al porto vecchio.", "setting": "Genova"}
    assembly = await build(character, chat(5), family=family, persona=MARTA, scenario=scenario)

    text = assembly.prompt.text
    assert "Stai interpretando Giulia Rossi in una chat privata con Marta." in text
    assert "- Quando ti rivolgi a Marta, usa il femminile." in text
    # ADR 0068: block 1 says where the two are, before how the chat works, and the anchor repeats it.
    where = (
        "Dove siete:\n- Tu e Marta non siete nello stesso posto: vi scrivete dal telefono, ognuno da dove si trova.\n"
        "- Non puoi toccare o abbracciare Marta"
    )
    assert text.index(where) < text.index("Come funziona questa chat:")
    # ADR 0074: the rule outranks every part of the prompt that may tell an in-person scene, and covers a gesture the
    # user writes as if it were happening.
    assert "Se Marta lo propone, o lo scrive come se stesse succedendo, rispondi come si fa per messaggio" in text
    assert "gli esempi, i ricordi, il riassunto o i messaggi già scritti raccontano scene di persona" in text
    assert "Stai scrivendo a Marta dal telefono: non siete nello stesso posto." in text[len(assembly.prompt.prefix) :]
    assert text.count("Dai del tu a Marta.") == 2, "block 3 and the anchor"
    block = persona_block(MARTA)
    assert f"{communication_profile(character, MARTA, 1)}\n\n{block}\n\nScenario: Il porto" in text
    assert "[Contesto per Giulia, non scritto da Marta]" in text
    assert "[Messaggio di Marta]\nMessaggio numero 5" in text
    assert "Utente" not in text
    assert assembly.blocks["persona"] == len(block.split())


@pytest.mark.anyio
async def test_a_persona_with_only_a_name_and_a_gender_adds_no_block_10() -> None:
    assembly = await build(card(), chat(5), persona=ChatPersona("Marta", "femminile"))
    assert "Cosa sai di" not in assembly.prompt.text
    assert assembly.blocks["persona"] == 0


@pytest.mark.anyio
async def test_block_10_leaves_out_appearance_then_about_to_stay_within_its_maximum() -> None:
    """Block 10 is rendered whole up to PERSONA_MAX_TOKENS. Over it, `appearance` goes first, then `about`; the age and
    the note always stay. The cut is part of rendering, like block 3's examples, not a reduction."""
    tall = " ".join(["alta"] * 120)
    cook = " ".join(["cuoca"] * 200)
    first = await build(card(), chat(5), persona=ChatPersona("Marta", "femminile", 34, tall, cook, NOTE))
    assert "alta alta" not in first.prompt.text
    assert cook in first.prompt.text
    assert first.blocks["persona"] <= PERSONA_MAX_TOKENS
    assert first.reductions == ()

    longer = " ".join(["cuoca"] * 320)
    second = await build(card(), chat(5), persona=ChatPersona("Marta", "femminile", 34, tall, longer, NOTE))
    assert "Aspetto:" not in second.prompt.text
    assert "cuoca" not in second.prompt.text
    assert f"Cosa sai di Marta:\nHa 34 anni.\nTra voi: {NOTE}" in second.prompt.text


@pytest.mark.anyio
async def test_under_pressure_block_10_loses_appearance_then_about_after_the_identity_parts() -> None:
    """docs/memory-engine.md (Planned for version 1.1): after the optional identity parts and before the state details,
    block 10 loses `appearance`, then `about`. The name and the gender in block 1, the age and the note stay."""
    assert REDUCTION_ORDER.index(IDENTITY) < REDUCTION_ORDER.index(PERSONA) < REDUCTION_ORDER.index(STATE)
    character = card()
    roomy = await build(character, chat(3), persona=MARTA)
    assert roomy.reductions == ()
    full_identity = len(canonical_identity(character).split())
    identity_parts = full_identity - len(canonical_identity(character, frozenset(OPTIONAL_IDENTITY)).split())
    appearance = len(f"Aspetto: {APPEARANCE}".split())

    def window(short: int) -> int:
        """A window `short` tokens too small for the roomy prompt."""
        return roomy.token_total - short + roomy.max_length + 64

    no_appearance = await build(character, chat(3), persona=MARTA, window=window(identity_parts + 1))
    assert no_appearance.fits
    assert no_appearance.reductions == (IDENTITY, PERSONA)
    assert "Aspetto:" not in no_appearance.prompt.text
    assert ABOUT in no_appearance.prompt.text

    neither = await build(character, chat(3), persona=MARTA, window=window(identity_parts + appearance + 1))
    assert neither.fits
    assert neither.reductions == (IDENTITY, PERSONA)
    kept = neither.prompt.text
    assert "Aspetto:" not in kept
    assert ABOUT not in kept
    assert "Stai interpretando Giulia Rossi in una chat privata con Marta." in kept
    assert "- Quando ti rivolgi a Marta, usa il femminile." in kept
    assert f"Cosa sai di Marta:\nHa 34 anni.\nTra voi: {NOTE}" in kept


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_consecutive_replies_share_block_10_in_the_stable_text(family: TextTemplate) -> None:
    """T-MOD-05 with block 10: two replies of a chat with a persona share the stable text, block 10 included, and the
    history byte for byte, while the memories and the notes change in the dynamic context."""
    first = await build(
        card(), chat(5), family=family, persona=MARTA, retriever=Retriever([memory(1, "Vive a Genova.")])
    )
    second = await build(
        card(),
        chat(7),
        family=family,
        persona=MARTA,
        retriever=Retriever([memory(2, "Ama il mare.")]),
        notes=("Hai 29 anni.",),
    )

    assert second.prompt.text.startswith(first.prompt.prefix)
    assert second.prompt.prefix.startswith(first.prompt.prefix)
    block = persona_block(MARTA)
    stable_parts = []
    for assembly in (first, second):
        prompt = assembly.prompt
        last_turn = prompt.text[len(prompt.prefix) :]
        before_frame, frame = last_turn.split("[Contesto per Giulia, non scritto da Marta]\n", 1)
        assert block not in frame
        if family == "mistral_v3_tekken":
            # This family writes the stable text into the last user turn, just before the frame.
            assert block in before_frame
            stable_parts.append(before_frame)
        else:
            assert block in prompt.prefix
    if family == "mistral_v3_tekken":
        assert stable_parts[0] == stable_parts[1]


# The facts of block 13 with the one to keep longest first, as lyrveil.memory.profile.choose_profile gives them.
PROFILE_FACTS = (
    ProfileFact("f3", "user_fact", "È allergica alle arachidi.", HEALTH, "chat"),
    ProfileFact("f2", "user_fact", "Lavora come cuoca.", WORK, "chat"),
    ProfileFact("f1", "user_fact", "Vive a Genova.", HOME, "other"),
)
PROFILE_LINES = (
    "Cosa ti ha raccontato Utente di sé, da tenere a mente senza ripeterlo:\n"
    "- Lavora come cuoca.\n- Vive a Genova.\n- È allergica alle arachidi."
)


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_the_profile_closes_the_stable_text_and_its_facts_are_not_recalled_too(family: TextTemplate) -> None:
    """T-MEM-31 (ADR 0097): block 13 follows the summary, so a changed fact moves nothing before it, and two replies
    with the same facts share it byte for byte. The retriever is told which memories it holds."""
    assert profile_block(USER, PROFILE_FACTS) == PROFILE_LINES
    retriever = Retriever([memory(1, "Suona il violoncello.")])
    summaries = (SummaryText(Checkpoint("s1", 0, 1, 2, 1, ACTIVE, 5, "h"), "Si sono scritti del mare."),)
    first = await build(card(), chat(5), family=family, retriever=retriever, profile=PROFILE_FACTS, summaries=summaries)
    second = await build(
        card(),
        chat(7),
        family=family,
        retriever=Retriever([memory(2, "Ama il mare.")]),
        profile=PROFILE_FACTS,
        summaries=summaries,
        notes=("Hai 29 anni.",),
    )

    assert f"Si sono scritti del mare.\n\n{PROFILE_LINES}" in first.prompt.text
    before_frame, frame = first.prompt.text.split(FRAME)
    assert PROFILE_LINES in before_frame
    assert "Vive a Genova." not in frame
    if family != "mistral_v3_tekken":
        assert PROFILE_LINES in first.prompt.prefix
    assert second.prompt.text.startswith(first.prompt.prefix)
    assert first.profile == PROFILE_FACTS
    assert first.blocks["profile"] == len(PROFILE_LINES.split())
    assert {query.known_ids for query in retriever.queries} == {frozenset({"f1", "f2", "f3"})}

    empty = await build(card(), chat(5), family=family)
    assert "Cosa ti ha raccontato" not in empty.prompt.text
    assert empty.blocks["profile"] == 0


@pytest.mark.anyio
async def test_under_pressure_the_profile_loses_its_last_facts_after_the_persona_and_keeps_health_longest() -> None:
    """T-MEM-31: block 13 goes one fact at a time, after what the user wrote about the persona and before the constant
    lore, and a limit of health is the last one to go."""
    order = REDUCTION_ORDER.index
    assert order(PERSONA) < order(PROFILE) < order(LORE_CONSTANT) < order(STATE)
    character = card()
    roomy = await build(character, chat(3), profile=PROFILE_FACTS)
    assert roomy.reductions == ()
    full_identity = len(canonical_identity(character).split())
    identity_parts = full_identity - len(canonical_identity(character, frozenset(OPTIONAL_IDENTITY)).split())

    def window(short: int) -> int:
        """A window `short` tokens too small for the roomy prompt."""
        return roomy.token_total - short + roomy.max_length + 64

    one = await build(character, chat(3), profile=PROFILE_FACTS, window=window(identity_parts + 1))
    assert one.fits
    assert one.reductions == (IDENTITY, PROFILE)
    assert one.profile == PROFILE_FACTS[:2]
    assert "Vive a Genova." not in one.prompt.text
    assert "- Lavora come cuoca.\n- È allergica alle arachidi." in one.prompt.text

    home, work = (len(PROFILE_FACTS[place].line.split()) for place in (2, 1))
    two = await build(character, chat(3), profile=PROFILE_FACTS, window=window(identity_parts + home + work))
    assert two.fits
    assert two.profile == PROFILE_FACTS[:1]


QUOTED = "  Parole di Utente, giovedì 1 ottobre: «Ho paura dei cani da quando uno mi ha morso al parco.»"


@pytest.mark.anyio
async def test_the_words_of_the_user_stand_under_their_memory_and_come_only_from_before_the_history() -> None:
    """T-MEM-32 (ADR 0098): block 5 shows the quotation right under its memory, and the retriever may quote only a
    message that a summary covers, because the history can hold every later one."""
    items = [replace(memory(1, "Ha paura dei cani."), quote=QUOTED), memory(2, "Suona il violoncello.")]
    retriever = Retriever(items)
    summaries = (SummaryText(Checkpoint("s1", 0, 1, 2, 1, ACTIVE, 5, "h"), "Si sono scritti del mare."),)
    assembly = await build(card(), chat(5), retriever=retriever, summaries=summaries)
    assert f"- [sicuro] Ha paura dei cani.\n{QUOTED}\n- [sicuro] Suona il violoncello." in assembly.prompt.text
    assert min(assembly.history_seqs) == 3
    assert {(query.quotes_before, query.user_name) for query in retriever.queries} == {(3, "Utente")}

    fresh = Retriever()
    await build(card(), chat(5), retriever=fresh)
    assert {query.quotes_before for query in fresh.queries} == {1}, "with no summary, no message is old enough"
    late = Retriever()
    covered = (SummaryText(Checkpoint("s1", 0, 1, 40, 1, ACTIVE, 5, "h"), "Si sono scritti del mare."),)
    await build(card(), chat(5), retriever=late, summaries=covered)
    assert {query.quotes_before for query in late.queries} == {5}, "never the message to answer, nor a later one"


@pytest.mark.anyio
async def test_under_pressure_the_words_go_before_any_memory() -> None:
    """T-MEM-32: the quotations are the first thing that a tight budget removes, before the examples and the summary,
    the one of the lowest memory before the others."""
    assert REDUCTION_ORDER[:3] == (QUOTES, EXAMPLES, SUMMARIES)
    items = [replace(memory(number, f"Ricordo numero {number}."), quote=QUOTED, token_cost=60) for number in (1, 2)]
    character = card()
    roomy = await build(character, chat(3), retriever=Retriever(items))
    assert roomy.reductions == ()
    cost = len(QUOTED.split())

    async def squeezed(short: int, *reductions: str) -> list[tuple[str, bool]]:
        window = roomy.token_total - short + roomy.max_length + 64
        assembly = await build(character, chat(3), retriever=Retriever(items), window=window)
        assert assembly.fits
        assert assembly.reductions == reductions
        for item in assembly.memories:
            assert item.quote or item.token_cost == estimate_tokens(item.line), "the record counts what is left"
        return [(item.id, bool(item.quote)) for item in assembly.memories]

    assert await squeezed(1, QUOTES) == [("memory-1", True), ("memory-2", False)]
    assert await squeezed(cost + 1, QUOTES) == [("memory-1", False), ("memory-2", False)]
    assert await squeezed(2 * cost + 1, QUOTES, MEMORIES) == [("memory-1", False)]
