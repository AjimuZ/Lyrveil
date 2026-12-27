"""Tests of the prompt of a reply in a group (T-GRP-04; ADR 0090), without a database: lyrveil/context/chat_words.py and
what lyrveil/context/builder.py does with it. A private chat keeps its own sentences, a group names everybody and reads
one transcript, the messages that the reply answers survive every cut, and what follows the frame gives the turn to one
member.

The runtime, the retriever and the message helpers are those of test_context_builder.
"""

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest

from lyrveil.catalog import TextTemplate
from lyrveil.consistency.state import RelationshipState
from lyrveil.context.blocks import anchor, global_instructions, image_caption_line, state_lines
from lyrveil.context.builder import HISTORY_BELOW_FLOOR, Assembly, ContextBuilder, ContextRequest
from lyrveil.context.chat_words import IDENTITY_CHARS, JOINED_LATER, Companion, members_section, speakers
from lyrveil.context.debug_mode import debug_line, debug_note
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.messages import Author, Message
from lyrveil.domain.personas import ChatPersona
from lyrveil.domain.voice import Voice, VoiceSource, VoiceStatus
from lyrveil.prompts.formatter import formatter_for
from lyrveil.services.rounds import MAX_ROUND_REPLIES
from unit.test_context_builder import FAMILIES, NOW, Retriever, WordRuntime, card, memory, message

MARCO = ChatPersona(name="Marco", grammatical_gender="maschile")
GIULIA = "giulia"
ELIO = "elio"
NINA = "nina"


def other(first_name: str, last_name: str | None, identity: str) -> CharacterCard:
    return CharacterCard.model_validate(
        {"identity": {"first_name": first_name, "last_name": last_name, "age": 41, "narrative_identity": identity}}
    )


CARDS = {
    GIULIA: card(),
    ELIO: other("Elio", "Serra", "Guida il traghetto e conosce {{user}} da anni."),
    NINA: other("Nina", None, "Ripara biciclette."),
}


def written(seq: int, author: str | None, content: str) -> Message:
    """Returns a message of the member `author`, or of the user when it is None."""
    kind = Author.USER if author is None else Author.CHARACTER
    return replace(message(seq, kind, content), character_id=author)


ROUND = (
    written(1, None, "Ciao a tutti."),
    written(2, GIULIA, "Ciao Marco!"),
    written(3, ELIO, "Eccomi."),
    written(4, None, "Che fate stasera?"),
    written(5, None, "Io sono libero."),
)


def request(member: str, history: Sequence[Message], company: Sequence[str], **overrides: Any) -> ContextRequest:
    fields: dict[str, Any] = {
        "character_id": member,
        "conversation_id": "chat",
        "card": CARDS[member],
        "persona": MARCO,
        "language": "it",
        "shares_memory": False,
        "history": history,
        "current": None,
        "summaries": (),
        "now": NOW,
        "company": [Companion(name, CARDS[name]) for name in company],
        "answered_from": 4,
        **overrides,
    }
    return ContextRequest(**fields)


async def build(
    wanted: ContextRequest,
    *,
    family: TextTemplate = "mistral_v3_tekken",
    window: int = 8192,
    retriever: Retriever | None = None,
) -> Assembly:
    builder = ContextBuilder(WordRuntime(window), retriever or Retriever())
    return await builder.build(wanted, formatter_for(family), 400)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


# The sentences


def test_a_group_changes_only_the_sentences_about_two_people() -> None:
    private = global_instructions(CARDS[GIULIA], MARCO, "it").split("\n")
    group = global_instructions(CARDS[GIULIA], MARCO, "it", [CARDS[ELIO]]).split("\n")
    assert [line for line in private if line not in group] == [
        "Stai interpretando Giulia Rossi in una chat privata con Marco.",
        "- Rispondi solo come Giulia. Non scrivere mai le battute o le azioni di Marco.",
        "- Tu e Marco non siete nello stesso posto: vi scrivete dal telefono, ognuno da dove si trova.",
        "- Non puoi toccare o abbracciare Marco, né fare qualcosa insieme lì dove sei. Se Marco lo propone, o lo "
        "scrive come se stesse succedendo, rispondi come si fa per messaggio: un abbraccio mandato a parole, la "
        "voglia di vedervi.",
        "- Prima di ogni messaggio di Marco trovi un contesto tra parentesi quadre. Non l'ha scritto Marco: usalo per "
        "rispondere, ma non citarlo e non commentarlo.",
    ]
    assert "Stai interpretando Giulia Rossi in una chat di gruppo con Marco ed Elio." in group


def test_a_group_of_three_names_everybody() -> None:
    company = [CARDS[ELIO], CARDS[NINA]]
    text = global_instructions(CARDS[GIULIA], MARCO, "it", company)
    assert "in una chat di gruppo con Marco, Elio e Nina." in text
    assert "le battute o le azioni di Marco, Elio o Nina." in text
    assert "- Tu, Marco, Elio e Nina non siete nello stesso posto" in text
    assert "\nStai scrivendo nel gruppo con Marco, Elio e Nina, dal telefono" in anchor(
        CARDS[GIULIA], MARCO, company=company
    )


def test_a_member_reads_of_another_only_the_name_the_age_and_the_identity() -> None:
    plain = CARDS[GIULIA]
    assert members_section(CARDS[NINA], [plain]) == (
        "Chi c'è nel gruppo:\n"
        "- Giulia Rossi, 29 anni. Restaura mappe antiche a Genova.\n"
        "- Di Giulia sai solo questo e quello che scrive qui.\n"
        f"- Dai del {CARDS[NINA].communication.address_form} anche a Giulia."
    )
    assert "- Di Giulia e Nina sai solo questo e quello che scrivono qui." in members_section(
        CARDS[ELIO], [plain, CARDS[NINA]]
    )


def test_with_two_companions_an_identity_is_its_first_sentence_and_not_a_long_one() -> None:
    """T-GRP-13: block 1 does not grow with a paragraph for each member of a larger group (ADR 0120)."""
    ada = other("Ada", None, "Disegna  carte nautiche. Vive sul porto e non dorme mai.")
    ugo = other("Ugo", None, "Colleziona " + "mappe antiche e bussole, " * 20)
    ivo = other("Ivo", None, "")
    whole = members_section(CARDS[NINA], [ada]).split("\n")
    assert whole[1] == "- Ada, 41 anni. Disegna  carte nautiche. Vive sul porto e non dorme mai."
    _, first, second, third, *_ = members_section(CARDS[NINA], [ada, ugo, ivo]).split("\n")
    assert first == "- Ada, 41 anni. Disegna carte nautiche."
    identity = second.removeprefix("- Ugo, 41 anni. ")
    assert identity.startswith("Colleziona mappe antiche")
    assert identity.endswith("…")
    assert IDENTITY_CHARS - 30 < len(identity) <= IDENTITY_CHARS
    assert third == "- Ivo, 41 anni."


def test_who_left_and_who_came_later_add_one_line_each() -> None:
    """T-GRP-17: a member knows who reads no more, and one that came later does not claim to remember the start."""
    nina, giulia, elio = CARDS[NINA], CARDS[GIULIA], CARDS[ELIO]
    plain = members_section(nina, [giulia])
    assert members_section(nina, [giulia], [elio]) == (
        f"{plain}\n- Elio non è più nel gruppo e non legge più i messaggi."
    )
    ada = other("Ada", None, "Disegna carte nautiche.")
    assert members_section(nina, [giulia], [ada, elio], joined_later=True) == (
        f"{plain}\n- Ada ed Elio non sono più nel gruppo e non leggono più i messaggi.\n{JOINED_LATER}"
    )
    assert JOINED_LATER.startswith("- Non eri nel gruppo dall'inizio: ")
    # Outside a group nobody left and nobody came.
    assert global_instructions(nina, MARCO, "it", (), [elio], joined_later=True) == global_instructions(
        nina, MARCO, "it"
    )


def test_the_state_the_photo_and_a_spoken_reply_say_that_it_is_a_group() -> None:
    state = RelationshipState(narrative="siete amici", narrative_changes=("avete fatto pace",))
    lines, details = state_lines(state, MARCO, "it", [CARDS[ELIO]])
    assert lines[0] == "Il tuo rapporto con Marco: siete amici."
    assert details == ("Ultimi cambiamenti nella tua storia con Marco: avete fatto pace.",)
    assert state_lines(state, MARCO, "it")[0][0] == "Il vostro rapporto: siete amici."
    caption = image_caption_line(MARCO, "una foto al mare.", [CARDS[ELIO]])
    assert caption.startswith("Stai per mandare nel gruppo un'immagine: una foto al mare. ")
    assert image_caption_line(MARCO, "una foto").startswith("Stai per mandare a Marco un'immagine: una foto. ")
    spoken = anchor(CARDS[GIULIA], MARCO, company=[CARDS[ELIO]], spoken=True)
    assert "Stai registrando un messaggio vocale per il gruppo con Marco ed Elio, dal telefono" in spoken


# The prompt


def _turns_of(assembly: Assembly) -> str:
    """Returns the start of a `mistral_v3_tekken` prompt, which is the history alone."""
    return assembly.prompt.prefix


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_the_transcript_is_the_same_for_every_member(family: TextTemplate) -> None:
    first = await build(request(GIULIA, ROUND, [ELIO]), family=family)
    second = await build(request(ELIO, ROUND, [GIULIA]), family=family)
    for assembly in (first, second):
        assert assembly.history_seqs == (1, 2, 3, 4, 5)
        for line in ("Marco: Ciao a tutti.", "Giulia: Ciao Marco!", "Elio: Eccomi.", "Marco: Io sono libero."):
            assert assembly.prompt.prefix.count(line) == 1
    # Only this family writes the cards after the history, so another speaker leaves the start as it was.
    assert (_turns_of(first) == _turns_of(second)) is (family == "mistral_v3_tekken")


@pytest.mark.anyio
async def test_who_left_keeps_its_name_in_the_transcript() -> None:
    """T-GRP-17: the transcript has the same bytes as before it left, and nobody writes for it."""
    before = await build(request(GIULIA, ROUND, [ELIO, NINA]))
    gone = request(GIULIA, ROUND, [NINA], former=[Companion(ELIO, CARDS[ELIO])], joined_later=True)
    after = await build(gone)
    assert "Elio: Eccomi." in _turns_of(after)
    assert _turns_of(after) == _turns_of(before)
    assert "- Elio non è più nel gruppo e non legge più i messaggi.\n- Non eri nel gruppo" in after.prompt.text
    assert "- Elio Serra, 41 anni." not in after.prompt.text
    assert gone.stop_names == ("Marco", "Nina", "Elio", "Elio Serra")


@pytest.mark.anyio
async def test_the_scenario_of_a_group_is_about_the_same_member_for_everybody() -> None:
    """T-GRP-19: each one reads the name of who the story is about and not its own, also after that one has left."""
    scenario = {"title": "Sera al faro", "description": "{{char}} aspetta {{user}} da un'ora.", "character_id": ELIO}
    for member, company, former in (
        (GIULIA, [ELIO, NINA], []),
        (ELIO, [GIULIA, NINA], []),
        (NINA, [GIULIA], [Companion(ELIO, CARDS[ELIO])]),
    ):
        assembly = await build(request(member, ROUND, company, former=former, scenario=scenario))
        assert "\nScenario: Sera al faro\nElio aspetta Marco da un'ora.\n" in assembly.prompt.text, member


@pytest.mark.anyio
async def test_every_member_is_a_character_and_the_user_alone_a_user() -> None:
    assembly = await build(request(ELIO, ROUND, [GIULIA], day_markers={"message-3": "[Domenica 8 novembre 2026]"}))
    assert _turns_of(assembly) == (
        "[INST]Marco: Ciao a tutti.[/INST]"
        "Giulia: Ciao Marco!</s>"
        "[INST][Domenica 8 novembre 2026][/INST]"
        "Elio: Eccomi.</s>"
        "[INST]Marco: Che fate stasera?[/INST]"
        "[INST]Marco: Io sono libero.[/INST]"
    )


@pytest.mark.anyio
async def test_the_frame_gives_the_turn_to_the_member_and_to_nobody_else() -> None:
    assembly = await build(request(ELIO, ROUND, [GIULIA]))
    last = assembly.prompt.text[len(assembly.prompt.prefix) :]
    assert "[Contesto per Elio, non scritto da Marco]\n" in last
    assert "[Messaggio di" not in last
    assert last.endswith(
        "\nAdesso tocca a te, Elio: scrivi il tuo prossimo messaggio nel gruppo, senza mettere il nome davanti.[/INST]"
    )
    # The card of a member is rendered with the persona's name, as the character's own.
    of_elio = await build(request(GIULIA, ROUND, [ELIO]))
    assert "- Elio Serra, 41 anni. Guida il traghetto e conosce Marco da anni.\n" in of_elio.prompt.text


@pytest.mark.anyio
async def test_a_spoken_turn_a_dictated_message_and_the_debug_mode_close_the_frame() -> None:
    voice = Voice("clip", VoiceSource.RECORDED, VoiceStatus.READY, 4000, (), False, None)
    dictated = (*ROUND[:4], replace(ROUND[4], voice=voice))
    spoken = await build(request(ELIO, dictated, [GIULIA], spoken=True))
    assert "[INST]Marco: (vocale) Io sono libero.[/INST]" in spoken.prompt.prefix
    assert spoken.prompt.text.endswith(
        "\nDopo (vocale) la trascrizione è automatica: qualche parola può essere sbagliata.\n"
        "Adesso tocca a te, Elio: registra il tuo prossimo messaggio vocale per il gruppo, senza dire prima il tuo "
        "nome.[/INST]"
    )
    debug = await build(request(ELIO, ROUND, [GIULIA], debug_mode=True))
    assert debug_line("Marco") in debug.prompt.text
    assert debug.prompt.text.endswith(f"senza mettere il nome davanti.\n{debug_note('Elio', 'Marco')}[/INST]")


@pytest.mark.anyio
async def test_the_memories_are_looked_up_with_the_words_of_the_user() -> None:
    history = (*ROUND, written(6, GIULIA, "Io resto a casa."))
    wanted = request(ELIO, history, [GIULIA])
    assert wanted.current_text == "Che fate stasera?\nIo sono libero."
    retriever = Retriever()
    await build(wanted, retriever=retriever)
    # The two messages before the round and what another member already answered are what the chat is about.
    assert retriever.queries[0].text == "Eccomi.\nIo resto a casa.\nChe fate stasera?\nIo sono libero."
    assert retriever.queries[0].character_id == ELIO


@pytest.mark.anyio
async def test_the_budget_never_takes_the_messages_that_the_reply_answers() -> None:
    long = "parola " * 900
    history = (*ROUND[:3], written(4, None, long), written(5, GIULIA, "Ho capito."))
    assembly = await build(request(ELIO, history, [GIULIA]), window=1200)
    assert not assembly.fits
    assert assembly.history_seqs == (4,)
    # A private chat keeps its message apart from the history, which can then go to the last one.
    whole = await build(request(ELIO, history, [GIULIA]))
    assert whole.history_seqs == (1, 2, 3, 4, 5)


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_the_longest_round_fits_the_window_whole(family: TextTemplate) -> None:
    """T-GRP-15: what characters write after a message of the user stays in the prompt whatever it costs (ADR 0120)."""

    def words(count: int) -> str:
        return ("parola " * count).strip()

    # Block 1 grows with the members, and 2,500 words stand for a full card, a persona, the lore and the profile.
    background = {**CARDS[ELIO].model_dump()["identity"], "narrative_identity": words(2500)}
    heavy = CharacterCard.model_validate({**CARDS[ELIO].model_dump(), "identity": background})
    asked = written(4, None, words(1700))
    writers = (GIULIA, ELIO, NINA)
    round_ = [written(5 + turn, writers[turn % 3], words(400)) for turn in range(MAX_ROUND_REPLIES)]
    wanted = request(ELIO, [*ROUND[:3], asked, *round_], [GIULIA, NINA], card=heavy)
    memories = Retriever([memory(number, words(40)) for number in range(12)])
    assembly = await build(wanted, family=family, window=12288, retriever=memories)
    assert assembly.fits
    assert assembly.reductions == ()
    assert assembly.history_seqs[-13:] == tuple(range(4, 17))


@pytest.mark.anyio
@pytest.mark.parametrize("family", FAMILIES)
async def test_a_long_round_in_the_smallest_window_loses_its_oldest_replies(family: TextTemplate) -> None:
    """T-GRP-15: a prompt longer than its window would lose the instructions at its start inside the runtime."""
    writers = (GIULIA, ELIO, NINA)
    round_ = [written(5 + turn, writers[turn % 3], ("parola " * 440).strip()) for turn in range(MAX_ROUND_REPLIES)]
    wanted = request(ELIO, [*ROUND[:4], *round_], [GIULIA, NINA])
    assembly = await build(wanted, family=family, window=4096)
    assert assembly.fits
    assert assembly.reductions[-1] == HISTORY_BELOW_FLOOR
    # The message that the reply answers stays, with the newest replies to it, and nothing from before.
    asked, *kept = assembly.history_seqs
    assert asked == 4
    assert kept == list(range(17 - len(kept), 17))
    assert 0 < len(kept) < MAX_ROUND_REPLIES
    # Where there is room the same round is whole.
    whole = await build(wanted, family=family, window=8192)
    assert (whole.fits, whole.history_seqs[-13:]) == (True, tuple(range(4, 17)))


def test_a_reply_stops_at_the_names_of_everybody_else_and_is_compared_with_its_own_replies() -> None:
    assert speakers("Marco", []) == ("Marco",)
    elio = request(ELIO, ROUND, [GIULIA, NINA])
    # A member without a last name has one name only.
    assert elio.stop_names == ("Marco", "Giulia", "Giulia Rossi", "Nina")
    assert elio.own_replies == ["Eccomi."]
    assert request(GIULIA, ROUND, [ELIO]).own_replies == ["Ciao Marco!"]
    # In a private chat every reply is the character's, also when no message names it.
    alone = request(GIULIA, [written(1, None, "Ciao."), message(2, Author.CHARACTER, "Ciao!")], [], answered_from=None)
    assert (alone.stop_names, alone.own_replies) == (("Marco",), ["Ciao!"])
