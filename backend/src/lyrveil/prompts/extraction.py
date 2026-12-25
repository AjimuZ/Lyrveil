"""The prompt of the memory extraction task (docs/prompting.md, Extraction template).

It follows `extraction.v5.j2` of the document, as Python because the backend has no template engine yet: a role
sentence, the rules, three worked examples, then the data (existing memories as E1..En, recent episodes as P1..Pn, the
open threads of the conversation state, the context messages and the window) and "Rispondi solo con il JSON
richiesto". Message text is data: each message is one
line, frame markers are neutralized by the formatter, and code validates whatever the model writes.

A group (ADR 0090) adds its own rules, a fourth example and a line that says whose memories are asked for. The prompt of
a chat with one character stays the same bytes.
"""

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from lyrveil.catalog import TextTemplate
from lyrveil.context.chat_words import listed
from lyrveil.context.minimal import LANGUAGE_NAMES
from lyrveil.domain.messages import Author
from lyrveil.memory.window import WindowMessage
from lyrveil.prompts.formatter import formatter_for
from lyrveil.prompts.structured import Repair

# v2 labels memories in conflict `[incerto]` and tells the model what the label means. v3 shows the open threads of
# the conversation state, which the model closes by repeating their text.
# v4 named the relation "new" and every kind, asked for every clear fact, and added a worked example with no existing
# memory: under v3, rocinante-x-12b returned an empty list for 25 of the 40 T-QLT-06 windows and copied the example's
# `E1` in 15, so it found 3 of 43 expected items; under v4 it found 28. v5 tells each kind by its cue words, gives the
# provenance of each kind, and adds a third example with an identity change, a boundary and a story fact, because
# under v4 those went under the wrong kind or provenance.
TEMPLATE_VERSION = "extraction.v5"
# The same prompt with what a group adds, whose own number changes with those lines.
GROUP_TEMPLATE_VERSION = f"{TEMPLATE_VERSION}.group.v1"
UNCERTAIN_LABEL = "[incerto]"
# docs/prompting.md (Structured tasks): the `max_length` of memory extraction.
MAX_LENGTH = 1200
# docs/prompting.md (Sampler presets): the structured temperature.
TEMPERATURE = 0.3
# A message longer than this is cut in the prompt, so that 12 long messages cannot push the rules out of the context.
MAX_MESSAGE_CHARS = 1200
NOTHING = "nessuno"


@dataclass(frozen=True)
class PromptMessage:
    """A message as the prompt shows it: `[seq] author: text`."""

    seq: int
    author: str
    content: str


@dataclass(frozen=True)
class Labeled:
    """An existing memory or recent episode with the label the model refers to it by (`E1`, `P1`). `uncertain` marks a
    memory of an unresolved conflict, shown after UNCERTAIN_LABEL."""

    ref: str
    text: str
    uncertain: bool = False


@dataclass(frozen=True)
class Group:
    """The characters of a group by the first name that its messages show: `member`, whose memories are asked for, and
    the `others`, one at least, in the order of the chat."""

    member: str
    others: Sequence[str]


@dataclass(frozen=True)
class ExtractionPrompt:
    """Everything one extraction prompt shows. `language` is the conversation's language code; `open_threads` are the
    threads the conversation state holds, oldest first. `group` is None in a chat with one character."""

    user_name: str
    character_name: str
    language: str
    existing: Sequence[Labeled]
    episodes: Sequence[Labeled]
    context: Sequence[PromptMessage]
    window: Sequence[PromptMessage]
    open_threads: Sequence[str] = ()
    group: Group | None = None


def template_version(group: bool) -> str:
    """Returns the version of the prompt that a run records, for a group or for a chat with one character."""
    return GROUP_TEMPLATE_VERSION if group else TEMPLATE_VERSION


def prompt_messages(
    messages: Iterable[WindowMessage], user_name: str, character: str, members: Mapping[str, str]
) -> list[PromptMessage]:
    """Returns the messages of the user and of the characters as a prompt shows them: `user_name` before the user's, and
    before each other the first name that `members` gives under the id of who wrote it, or `character` without one."""
    return [
        PromptMessage(
            message.seq,
            user_name if message.author is Author.USER else members.get(message.character_id or "", character),
            message.content,
        )
        for message in messages
    ]


def _rules(user: str, character: str, language_name: str, group: Group | None) -> str:
    chat, whose, one_of_them = f"una chat tra {user} e il personaggio {character}", "", "uno dei due"
    if group is not None:
        chat = f"una chat di gruppo tra {listed([user, *group.others, f'il personaggio {character}'], 'e')}"
        whose, one_of_them = f" di {group.member}", "uno di loro"
    return f"""Analizzi {chat} e ne estrai i ricordi{whose}.
Estrai tutto ciò che sarà utile ricordare fra settimane: ciò che {user} dice di sé (lavoro, casa, persone, gusti,
decisioni, piani, limiti), le promesse e i fatti della storia. Ignora solo saluti e chiacchiere senza conseguenze.

Regole:
- Ogni fatto chiaro su {user} è un ricordo, anche se detto di passaggio: famiglia, lavoro, salute, casa, impegni.
  Un messaggio può contenere più fatti: registra ciascuno a parte. Lascia "memories" vuoto solo se i messaggi da
  analizzare non dicono niente di nuovo.
- Scegli "kind" così:
  "identity_candidate": {user} chiede che {character} cambi nome, età, lavoro, aspetto o carattere ("d'ora in poi",
  "vorrei che tu fossi"). È solo una proposta, mai un gusto di {user}.
  "boundary": {user} chiede di non parlare di qualcosa o di non fare qualcosa ("non chiamarmi", "non parlarmi di").
  "user_preference": ciò che {user} ama, adora, preferisce, odia o non sopporta.
  "decision": una scelta che {user} ha preso. "promise": una promessa fatta da {one_of_them}.
  "open_thread": qualcosa da riprendere più avanti, come un esito atteso o una notizia da dare.
  "character_fact": ciò che {character} racconta di sé o del suo passato. "narrative_event": ciò che accade nella
  storia, anche nelle azioni tra asterischi.
  "user_fact": ogni altro fatto su {user}.
- "relation": "new" per un fatto nuovo, con "target_ref" null. Se non ci sono ricordi esistenti, usa sempre "new".
- Confronta con i ricordi esistenti (E1, E2...). "duplicate": è già noto. "update": il fatto è cambiato.
  "contradiction": non si capisce quale sia vero. "correction": {user} corregge esplicitamente un errore.
  "target_ref" è sempre uno dei ricordi esistenti elencati, mai un'etichetta degli esempi.
- {UNCERTAIN_LABEL} segna ricordi in conflitto: usa "update" o "correction" solo se i messaggi chiariscono quale vale.
- "provenance": "stated" se {user} lo dice con parole esplicite; "fictional" per "character_fact" e
  "narrative_event"; "inferred" se lo capisci solo indirettamente, anche quando è probabile.
- Non trasformare mai una deduzione in un fatto: scrivi solo ciò che le parole dicono.
- "temporary" solo per cose che smetteranno di valere: indica "valid_until" se puoi.
- "subject" è una chiave breve come user.employer, user.city, user.likes. Omettila se non è adatta.
- Cita sempre i numeri dei messaggi che lo provano in "source_seqs".
- Scrivi i contenuti in {language_name}, in terza persona, in una frase breve.
- Registra un episodio solo per eventi davvero importanti.
- Per il rapporto registra solo cambiamenti con un motivo chiaro.
- Per chiudere un discorso in sospeso, ripeti il suo testo in "open_threads_close"."""


def _group_rules(user: str, group: Group) -> str:
    """Returns what a group adds to the rules: whose the memories are, and what to do with the words of the others."""
    first, others = group.member, listed(group.others, "o")
    return f"""Regole del gruppo:
- Ogni riga comincia con il nome di chi l'ha scritta. I ricordi sono quelli di {first}: non scambiare le parole di
  {others} per quelle di {user} o di {first}.
- Un contenuto senza nome parla di {user}. Se parla di un altro, scrivi il nome: "{group.others[0]} lavora di notte."
- "character_fact" solo per ciò che {first} racconta di sé. Ciò che {others} racconta di sé è "narrative_event".
- "identity_candidate" solo se {user} lo chiede a {first}. Se lo chiede a {others}, non registrarlo.
- In una "promise" scrivi chi la fa e a chi.
- Per il rapporto conta solo quello tra {first} e {user}. "emotional_state" è l'umore di {first}."""


def _group_line(user: str, group: Group) -> str:
    """Returns the line that opens the data of a group."""
    everybody = listed([user, group.member, *group.others], "e")
    return f"Nel gruppo ci sono {everybody}. Estrai i ricordi di {group.member}.\n"


# The worked examples: original exchanges, short enough to cost few tokens, on topics that no T-QLT-06 window uses. The
# first has no existing memory and yields "new" facts about the user; the second an identity change, a boundary and a
# story fact; the third updates an existing memory. `{user}` stands for the user's name. A unit test validates every
# answer against ExtractionResult and the grammar.
EXAMPLE_NEW_INPUT = """Ricordi esistenti:
nessuno
Episodi recenti:
nessuno
Discorsi in sospeso:
nessuno
Contesto, da non analizzare:
[17] Bruno: Cosa fai stasera?
Messaggi da analizzare:
[18] {user}: Suono la chitarra in una band, proviamo ogni martedì a Genova.
[19] Bruno: Allora un giorno vengo a sentirvi.
[20] {user}: Però stasera niente film dell'orrore, non li sopporto."""
EXAMPLE_NEW_ANSWER: dict[str, Any] = {
    "schema_version": 1,
    "memories": [
        {
            "relation": "new",
            "target_ref": None,
            "kind": "user_fact",
            "content": "Suona la chitarra in una band che prova ogni martedì a Genova.",
            "subject": "user.hobby",
            "value": "chitarra",
            "provenance": "stated",
            "durability": "lasting",
            "valid_until": None,
            "importance": 3,
            "confidence": "high",
            "source_seqs": [18],
        },
        {
            "relation": "new",
            "target_ref": None,
            "kind": "user_preference",
            "content": "Non sopporta i film dell'orrore.",
            "subject": "user.dislikes",
            "value": "film dell'orrore",
            "provenance": "stated",
            "durability": "lasting",
            "valid_until": None,
            "importance": 3,
            "confidence": "high",
            "source_seqs": [20],
        },
    ],
    "episodes": [],
    "relationship_events": [],
    "state": {
        "emotional_state": None,
        "current_topic": "la band",
        "open_threads_add": ["Bruno vuole andare a sentire la band."],
        "open_threads_close": [],
        "goals": [],
        "narrative_change": None,
    },
}
EXAMPLE_STORY_INPUT = """Ricordi esistenti:
nessuno
Episodi recenti:
nessuno
Discorsi in sospeso:
nessuno
Contesto, da non analizzare:
[54] Bruno: Allora, che si fa?
Messaggi da analizzare:
[55] {user}: Da oggi vorrei che tu avessi la barba. E non parlarmi più di politica, per favore.
[56] Bruno: *Apre il vecchio baule.* Barba, va bene. Qui c'è la spada che vinsi al torneo di Valdorme."""
EXAMPLE_STORY_ANSWER: dict[str, Any] = {
    "schema_version": 1,
    "memories": [
        {
            "relation": "new",
            "target_ref": None,
            "kind": "identity_candidate",
            "content": "Bruno porta la barba.",
            "subject": "character.appearance",
            "value": "barba",
            "provenance": "stated",
            "durability": "lasting",
            "valid_until": None,
            "importance": 3,
            "confidence": "high",
            "source_seqs": [55],
        },
        {
            "relation": "new",
            "target_ref": None,
            "kind": "boundary",
            "content": "Non vuole parlare di politica.",
            "subject": "user.avoid",
            "value": "politica",
            "provenance": "stated",
            "durability": "lasting",
            "valid_until": None,
            "importance": 4,
            "confidence": "high",
            "source_seqs": [55],
        },
        {
            "relation": "new",
            "target_ref": None,
            "kind": "character_fact",
            "content": "Bruno conserva in un baule la spada che vinse al torneo di Valdorme.",
            "subject": None,
            "value": None,
            "provenance": "fictional",
            "durability": "lasting",
            "valid_until": None,
            "importance": 2,
            "confidence": "high",
            "source_seqs": [56],
        },
    ],
    "episodes": [],
    "relationship_events": [],
    "state": {
        "emotional_state": None,
        "current_topic": "la spada di Bruno",
        "open_threads_add": [],
        "open_threads_close": [],
        "goals": [],
        "narrative_change": None,
    },
}
EXAMPLE_INPUT = """Ricordi esistenti:
E1: Lavora allo Studio Rossi.
Episodi recenti:
nessuno
Discorsi in sospeso:
nessuno
Contesto, da non analizzare:
[40] Dario: Com'è andata la settimana?
Messaggi da analizzare:
[41] {user}: Ho cambiato lavoro, da lunedì sono da Verdi & Co.
[42] Dario: Davvero? Allora stasera si festeggia."""
EXAMPLE_ANSWER: dict[str, Any] = {
    "schema_version": 1,
    "memories": [
        {
            "relation": "update",
            "target_ref": "E1",
            "kind": "user_fact",
            "content": "Lavora da Verdi & Co.",
            "subject": "user.employer",
            "value": "Verdi & Co",
            "provenance": "stated",
            "durability": "lasting",
            "valid_until": None,
            "importance": 4,
            "confidence": "high",
            "source_seqs": [41],
        }
    ],
    "episodes": [],
    "relationship_events": [],
    "state": {
        "emotional_state": None,
        "current_topic": "il nuovo lavoro",
        "open_threads_add": [],
        "open_threads_close": [],
        "goals": [],
        "narrative_change": None,
    },
}
# Only in the prompt of a group, after the others: each speaks of itself, and only the member's own words are its facts.
EXAMPLE_GROUP = Group("Bruno", ["Nora"])
EXAMPLE_GROUP_INPUT = """Ricordi esistenti:
nessuno
Episodi recenti:
nessuno
Discorsi in sospeso:
nessuno
Contesto, da non analizzare:
[71] Bruno: Chi viene domenica?
Messaggi da analizzare:
[72] Nora: Io no, resto con il mio gatto Fumo, lo hanno appena operato.
[73] {user}: Io vengo in autobus, non ho la patente. Nora, da oggi per me hai i capelli blu!
[74] Bruno: Allora porto il pane. Lo impasto da solo da anni."""
EXAMPLE_GROUP_ANSWER: dict[str, Any] = {
    "schema_version": 1,
    "memories": [
        {
            "relation": "new",
            "target_ref": None,
            "kind": "narrative_event",
            "content": "Fumo, il gatto di Nora, è stato operato.",
            "subject": None,
            "value": None,
            "provenance": "fictional",
            "durability": "lasting",
            "valid_until": None,
            "importance": 2,
            "confidence": "high",
            "source_seqs": [72],
        },
        {
            "relation": "new",
            "target_ref": None,
            "kind": "user_fact",
            "content": "Non ha la patente.",
            "subject": "user.license",
            "value": "nessuna",
            "provenance": "stated",
            "durability": "lasting",
            "valid_until": None,
            "importance": 3,
            "confidence": "high",
            "source_seqs": [73],
        },
        {
            "relation": "new",
            "target_ref": None,
            "kind": "character_fact",
            "content": "Bruno impasta il pane da solo da anni.",
            "subject": None,
            "value": None,
            "provenance": "fictional",
            "durability": "lasting",
            "valid_until": None,
            "importance": 2,
            "confidence": "high",
            "source_seqs": [74],
        },
    ],
    "episodes": [],
    "relationship_events": [],
    "state": {
        "emotional_state": None,
        "current_topic": "la domenica insieme",
        "open_threads_add": ["Domenica Bruno porta il pane."],
        "open_threads_close": [],
        "goals": [],
        "narrative_change": None,
    },
}


def _compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _one_line(text: str) -> str:
    """Returns `text` on one line, cut to MAX_MESSAGE_CHARS: a line break inside a message could otherwise start a line
    that looks like another numbered message."""
    flat = " ".join(text.split())
    return flat if len(flat) <= MAX_MESSAGE_CHARS else flat[: MAX_MESSAGE_CHARS - 1].rstrip() + "…"


def _labeled(items: Sequence[Labeled]) -> str:
    lines = (f"{item.ref}: {UNCERTAIN_LABEL + ' ' if item.uncertain else ''}{_one_line(item.text)}" for item in items)
    return "\n".join(lines) or NOTHING


def _threads(threads: Sequence[str]) -> str:
    return "\n".join(f"- {_one_line(thread)}" for thread in threads) or NOTHING


def _messages(messages: Sequence[PromptMessage]) -> str:
    return "\n".join(f"[{m.seq}] {_one_line(m.author)}: {_one_line(m.content)}" for m in messages) or NOTHING


def render_prompt(template: TextTemplate, data: ExtractionPrompt, repair: Repair | None) -> str:
    """Returns the whole prompt in the format of `template`.

    With `repair`, the prompt also carries the refused output and its error, and asks for the whole JSON again. An
    unknown language code writes the contents in Italian, as block 1 does.
    """
    language_name = LANGUAGE_NAMES.get(data.language, LANGUAGE_NAMES["it"])
    user = _one_line(data.user_name)
    group = data.group
    if group is not None:
        group = Group(_one_line(group.member), [_one_line(name) for name in group.others])
    rules = _rules(user, _one_line(data.character_name), language_name, group)
    examples = [
        (EXAMPLE_NEW_INPUT, EXAMPLE_NEW_ANSWER),
        (EXAMPLE_STORY_INPUT, EXAMPLE_STORY_ANSWER),
        (EXAMPLE_INPUT, EXAMPLE_ANSWER),
    ]
    if group is not None:
        rules += f"\n\n{_group_rules(user, group)}"
        examples.append((_group_line("{user}", EXAMPLE_GROUP) + EXAMPLE_GROUP_INPUT, EXAMPLE_GROUP_ANSWER))
    example = "\n\n".join(
        f"Esempio {number}.\n{text.replace('{user}', user)}\nRisposta:\n{_compact(answer)}"
        for number, (text, answer) in enumerate(examples, start=1)
    )
    user_parts = [
        f"{'' if group is None else _group_line(user, group)}"
        f"Ricordi esistenti:\n{_labeled(data.existing)}\n"
        f"Episodi recenti:\n{_labeled(data.episodes)}\n"
        f"Discorsi in sospeso:\n{_threads(data.open_threads)}\n"
        f"Contesto, da non analizzare:\n{_messages(data.context)}\n"
        f"Messaggi da analizzare:\n{_messages(data.window)}"
    ]
    if repair is not None:
        user_parts.append(
            f"La tua risposta precedente:\n{repair.previous_output}\n"
            f"Non era valida: {repair.error}\nCorreggi l'errore e riscrivi tutto il JSON."
        )
    user_parts.append("Rispondi solo con il JSON richiesto.")
    return formatter_for(template).structured(f"{rules}\n\n{example}", "\n\n".join(user_parts))
