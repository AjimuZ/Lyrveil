"""The prompt that asks whether the character would like to send a photo of what the chat is about
(docs/image-generation.md, Contextual mode; ADR 0117).

Most talk shows nothing, so the prompt calls no the usual answer and closes its two worked examples with one. The model
speaks of the two in the third person; only the notes about the relationship and the last photo are the character's own.
Message, state and photo text is data: each piece is one line, frame markers are neutralized by the formatter, and code
validates whatever the model writes. No word depends on the character's gender or the user's.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from lyrveil.catalog import TextTemplate
from lyrveil.context.minimal import LANGUAGE_NAMES
from lyrveil.prompts.extraction import PromptMessage
from lyrveil.prompts.formatter import formatter_for
from lyrveil.prompts.structured import Repair

TEMPLATE_VERSION = "image_proposal.v1"
# The decision is a short JSON object.
MAX_LENGTH = 200
# docs/prompting.md (Sampler presets): the structured temperature.
TEMPERATURE = 0.3
# A line longer than this is cut in the prompt.
MAX_LINE_CHARS = 400
_NOTHING = "nessuno"


@dataclass(frozen=True)
class ProposalPrompt:
    """What one prompt shows: the two who write, the relationship state lines (block 4's), the lines about the last
    photo of the character (`photo`, empty when there is none to tell) and the newest messages. Both kinds of lines
    speak to the character. `language` is the conversation's language code."""

    user_name: str
    character_name: str
    language: str
    state: Sequence[str] = ()
    photo: Sequence[str] = ()
    recent: Sequence[PromptMessage] = ()


def _one_line(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= MAX_LINE_CHARS else flat[: MAX_LINE_CHARS - 1].rstrip() + "…"


def _list(lines: Sequence[str]) -> str:
    return "\n".join(f"- {_one_line(line)}" for line in lines) or _NOTHING


def _compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


@dataclass(frozen=True)
class Example:
    """A worked example: the lines of another chat, where `{first}` stands for its character and `{second}` for its
    user, and the decision about them."""

    talk: Sequence[str]
    answer: Mapping[str, Any]


@dataclass(frozen=True)
class Words:
    """What the prompt says in the language that the model writes: how a scene names the character (`{character}`) and
    how it does not, and the examples."""

    named: str
    unnamed: str
    examples: Sequence[Example]


# Everyday talk between people who are in no chat: a model copies what an example shows, so none names the two of the
# prompt and the last one offers nothing.
WORDS: Mapping[str, Words] = {
    "it": Words(
        named="un selfie di {character} sul divano",
        unnamed="«una donna» o «un uomo»",
        examples=(
            Example(
                talk=(
                    "{first}: Sono sul molo, il sole sta calando dietro le barche.",
                    "{second}: Che invidia, dal mio ufficio vedo solo un muro grigio.",
                ),
                answer={
                    "schema_version": 1,
                    "propose": True,
                    "scene": "il sole che cala dietro le barche, visto dal molo",
                    "reason": "Dall'ufficio il tramonto non si vede, e se ne sta parlando adesso.",
                },
            ),
            Example(
                talk=(
                    "{second}: Due ore di riunione sul bilancio, non ne potevo più.",
                    "{first}: E alla fine avete deciso qualcosa?",
                    "{second}: Macché, se ne riparla giovedì.",
                ),
                answer={
                    "schema_version": 1,
                    "propose": False,
                    "scene": "",
                    "reason": "Si parla di una riunione e non c'è niente da vedere.",
                },
            ),
        ),
    ),
    "en": Words(
        named="a selfie of {character} on the sofa",
        unnamed="«a woman» o «a man»",
        examples=(
            Example(
                talk=(
                    "{first}: I'm on the pier, the sun is going down behind the boats.",
                    "{second}: Lucky you, all I can see from my office is a grey wall.",
                ),
                answer={
                    "schema_version": 1,
                    "propose": True,
                    "scene": "the sun going down behind the boats, seen from the pier",
                    "reason": "The sunset cannot be seen from the office, and they are talking about it now.",
                },
            ),
            Example(
                talk=(
                    "{second}: Two hours in a budget meeting, I couldn't take any more.",
                    "{first}: And did you decide anything in the end?",
                    "{second}: Of course not, we start again on Thursday.",
                ),
                answer={
                    "schema_version": 1,
                    "propose": False,
                    "scene": "",
                    "reason": "They are talking about a meeting and there is nothing to see.",
                },
            ),
        ),
    ),
}
# The people of the examples: two of them are neither of the two of the prompt.
EXAMPLE_NAMES = ("Bruno", "Irene", "Dario", "Livia")


def _rules(user: str, character: str, language_name: str, words: Words) -> str:
    return f"""Decidi se {character} propone a {user} una foto, adesso. Di solito la risposta è no: "propose" è false.
"propose" è true solo se negli ultimi messaggi {character} parla di qualcosa che si può vedere e che {user} vorrebbe \
vedere ora: un luogo, un oggetto, un piatto, un animale. Quello che {character} sta facendo conta solo se {user} ne \
chiede o ne ride.
"propose" è false quando si parla d'altro, quando è un momento difficile o triste, quando {user} ha appena detto di no \
a una foto o ne ha appena ricevuta una, e quando c'è un dubbio.

Regole:
- "propose": true o false.
- "scene": quello che la foto mostra, in {language_name}, in poche parole: al massimo 15, con un articolo minuscolo \
all'inizio e senza punto finale. Se "propose" è false, è vuota.
- La scena segue quello che {character} e {user} hanno detto (luogo, ora del giorno, tempo che fa) e non inventa fatti \
nuovi.
- Se nella foto c'è {character}, la scena lo dice con il nome: «{words.named.format(character=character)}», mai \
{words.unnamed}. Nessun altro nome di persona, e nessuna persona famosa.
- La foto è di tutti i giorni. Chi si vede è una persona adulta e vestita, e la scena non ha bisogno di dirlo.
- "reason": una frase breve in {language_name}, al massimo 200 caratteri, con il motivo della scelta."""


def _examples(user: str, character: str, words: Words) -> str:
    taken = {name.casefold().split()[0] for name in (user, character) if name}
    first, second = [name for name in EXAMPLE_NAMES if name.casefold() not in taken][:2]
    shown = []
    for number, example in enumerate(words.examples, 1):
        talk = "\n".join(line.format(first=first, second=second) for line in example.talk)
        question = f"Esempio {number}, da un'altra chat: {first} propone a {second} una foto?"
        shown.append(f"{question}\n{talk}\nRisposta:\n{_compact(example.answer)}")
    return "\n\n".join(shown)


def render_prompt(template: TextTemplate, data: ProposalPrompt, repair: Repair | None) -> str:
    """Returns the whole prompt in the format of `template`.

    With `repair`, the prompt also carries the refused output and its error, and asks for the whole JSON again. An
    unknown language code writes the scene in Italian, as block 1 does. The examples are in the language of the scene
    when WORDS has it, else in Italian, and then a sentence says which language to write.
    """
    user = _one_line(data.user_name)
    character = _one_line(data.character_name)
    language = data.language if data.language in LANGUAGE_NAMES else "it"
    language_name = LANGUAGE_NAMES[language]
    words = WORDS.get(language, WORDS["it"])
    recent = "\n".join(f"{_one_line(m.author)}: {_one_line(m.content)}" for m in data.recent) or _NOTHING
    user_parts = [f"Appunti per {character} sul rapporto con {user}:\n{_list(data.state)}"]
    if data.photo:
        user_parts.append(f"Appunti per {character} sull'ultima foto:\n{_list(data.photo)}")
    user_parts.append(f"Ultimi messaggi:\n{recent}")
    if repair is not None:
        user_parts.append(
            f"La tua risposta precedente:\n{repair.previous_output}\n"
            f"Non era valida: {repair.error}\nCorreggi l'errore e riscrivi tutto il JSON."
        )
    user_parts.append("Rispondi solo con il JSON richiesto.")
    system = [_rules(user, character, language_name, words)]
    if language not in WORDS:
        system.append(f'Gli esempi sono in italiano, ma "scene" e "reason" vanno scritti in {language_name}.')
    system.append(_examples(user, character, words))
    return formatter_for(template).structured("\n\n".join(system), "\n\n".join(user_parts))
