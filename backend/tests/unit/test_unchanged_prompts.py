"""The prompts that larger groups leave as they are (T-GRP-20; ADR 0120): those of a chat with one character and of a
group of two, byte by byte, by the SHA-256 that they had before a group could have more characters.

What the evaluations measured are these texts, so a digest changes only together with a decision to change a prompt.
The runtime, the retriever and the message helper are those of test_context_builder.
"""

from collections.abc import Sequence
from dataclasses import replace
from hashlib import sha256
from typing import Any

import pytest

from lyrveil.catalog import TextTemplate
from lyrveil.context.blocks import global_instructions
from lyrveil.context.builder import ContextBuilder, ContextRequest
from lyrveil.context.chat_words import Companion
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.messages import Author, Message
from lyrveil.domain.personas import ChatPersona
from lyrveil.prompts import extraction, summary
from lyrveil.prompts.extraction import ExtractionPrompt, PromptMessage
from lyrveil.prompts.formatter import formatter_for
from lyrveil.prompts.summary import SummaryPrompt
from unit.test_context_builder import NOW, Retriever, WordRuntime, memory, message

MARTA = ChatPersona("Marta", "femminile", 34, "Occhiali tondi.", "Fa la cuoca.", "Vi siete conosciute a vela.")
NEREA = CharacterCard.model_validate(
    {
        "identity": {
            "first_name": "Nerea",
            "last_name": "Costa",
            "age": 29,
            "grammatical_gender": "femminile",
            "narrative_identity": "Restaura mappe antiche a Genova. Conosce {{user}} dai tempi della scuola di vela.",
            "occupation": "restauratrice",
            "interests": ["mappe antiche", "gatti di porto"],
        },
        "traits": [{"category": "main_trait", "description": "Curiosa e testarda."}],
        "communication": {"message_length": "medi", "address_form": "tu"},
        "visual": {"hair": "Rossi e corti", "clothing": "Giacca di tela"},
    }
)
# Longer than one sentence and than 200 characters: what a pair reads of each other is never shortened.
ILARIO = CharacterCard.model_validate(
    {
        "identity": {
            "first_name": "Ilario",
            "last_name": "Serra",
            "age": 41,
            "grammatical_gender": "maschile",
            "narrative_identity": "Guida il traghetto per le isole da quando aveva vent'anni e conosce ogni scoglio "
            "della costa. Ha promesso a {{user}} un viaggio di notte. Suona la fisarmonica nelle sere d'inverno, "
            "quando il mare resta grosso per giorni e nessuno esce dal porto.",
        },
        "traits": [{"category": "main_trait", "description": "Calmo e ironico."}],
    }
)
SCENARIO = {
    "title": "La regata",
    "description": "{{char}} e {{user}} preparano la regata di primavera.",
    "setting": "Genova, marzo.",
}


def digest(*parts: str) -> str:
    return sha256("\x00".join(parts).encode()).hexdigest()


def written(seq: int, author: str | None, content: str) -> Message:
    """Returns a message of the member `author`, or of the user when it is None."""
    return replace(message(seq, Author.USER if author is None else Author.CHARACTER, content), character_id=author)


async def reply_prompt(family: TextTemplate, card: CharacterCard, history: Sequence[Message], **fields: Any) -> str:
    """Returns the digest of the whole prompt of a reply of `card` with the names at which it stops."""
    request = ContextRequest(
        character_id="n",
        conversation_id="chat",
        card=card,
        persona=MARTA,
        language="it",
        shares_memory=False,
        history=history,
        summaries=(),
        now=NOW,
        notes=("Nota uno.",),
        photo=("Una riga sulla foto.",),
        time=("È sabato mattina.",),
        **fields,
    )
    builder = ContextBuilder(WordRuntime(), Retriever([memory(1, "Marta ha un gatto.")]))
    assembly = await builder.build(request, formatter_for(family), 400)
    assert assembly.fits
    return digest(assembly.prompt.text, *request.stop_names)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def test_block_1_of_one_character_and_of_two_keeps_its_bytes() -> None:
    assert (
        digest(global_instructions(NEREA, MARTA, "it"))
        == "8227f8cdf28c4db068616851402d596c119f727bc405ea652d4c5c9d0944cf27"
    )
    assert (
        digest(global_instructions(NEREA, MARTA, "it", [ILARIO]))
        == "d3de0b8179ca4458a12957d290727890cbe4f1acc15098dd24ad6359f39aaade"
    )
    assert (
        digest(global_instructions(ILARIO, MARTA, "en", [NEREA]))
        == "69e09ff9d49eefba5cf16d4c10e687932a559110725f7b7ea424e9b0dc57f239"
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("family", "private", "pair"),
    [
        (
            "mistral_v3_tekken",
            "36094caae02625c577463e2082fcc604c5240d4cfd7727c032f5193646033992",
            "d4efef00ba3c715aadbfa8972b1b86379b3da7c7d4bc681dd9897093e50f96c5",
        ),
        (
            "chatml",
            "f798c3d6e37456c4d73ce891f0273f83e3a701020aba1d5df46150b7c52fe79d",
            "02a74af80b51395cc57a193d8604c03526a002cb5277b02b9ad45903e4766e3d",
        ),
        (
            "gemma4",
            "e75351a194e6086d192588600476a9a76a12dc1a71b2019623bc7065ded5fa14",
            "37206ac330f44924f27c5750ad3f0ba40d085b9e6ee66a7f66286f8bbc82598b",
        ),
    ],
)
async def test_the_reply_prompt_of_one_character_and_of_two_keeps_its_bytes(
    family: TextTemplate, private: str, pair: str
) -> None:
    chat = [written(1, None, "Ciao!"), written(2, "n", "Ciao Marta."), written(3, None, "Come va?")]
    alone = await reply_prompt(family, NEREA, chat[:2], current=chat[2], scenario=SCENARIO)
    assert alone == private
    group = [*chat[:2], written(3, "i", "Eccomi."), written(4, None, "Che fate?")]
    together = await reply_prompt(
        family, NEREA, group, current=None, company=[Companion("i", ILARIO)], answered_from=4, spoken=True
    )
    assert together == pair


def test_the_prompts_of_the_memory_of_one_character_and_of_two_keep_their_bytes() -> None:
    window = [PromptMessage(4, "Marta", "Ho cambiato lavoro."), PromptMessage(5, "Ilario", "Che bella notizia!")]
    alone = ExtractionPrompt("Marta", "Nerea Costa", "it", [], [], [], window)
    pair = replace(alone, group=extraction.Group("Nerea", ["Ilario"]))
    assert (
        digest(extraction.render_prompt("gemma4", alone, None))
        == "4ba7aeeaab4e55141f29b4dd3305d3e40edd25f5cbaa29bee4ba915894583177"
    )
    assert (
        digest(extraction.render_prompt("gemma4", pair, None))
        == "d287610ed759a9974bd21b7a2b2d3e1a95db6f94a5a9476344ff7a1db4ebd372"
    )
    told = SummaryPrompt("Marta", "Nerea Costa", "it", messages=window)
    assert (
        digest(summary.render_prompt("gemma4", told, None))
        == "263393f323814b1ac8320678ce2ede4ed6db596f15819abc210a4a0775f91eaa"
    )
    assert (
        digest(summary.render_prompt("gemma4", replace(told, companions=["Ilario Serra"]), None))
        == "b4e1345605822d61bb3a0e6b3cf7127da64524fd38dc0d38263492398654ffef"
    )
