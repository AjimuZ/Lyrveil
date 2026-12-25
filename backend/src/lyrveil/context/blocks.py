"""The text of the reply prompt's blocks (docs/prompting.md, System blocks, Blocks 10 to 12, Block 13 and Length bands),
with no database and no runtime: block 1, block 2 with its optional parts, block 3 with a given number of examples,
blocks 4, 5 and 6 from their items, the anchor (block 9), block 10 with its optional parts, blocks 11 and 12 from their
lines, block 13 from the facts of the user's profile, and the length bands.

Pure and deterministic: the same card, persona and items give the same bytes, so the stable text stays identical
between replies and KoboldCpp reuses it from its cache (ADR 0031). An empty line of a template is left out. The user is
always the conversation's persona (ADR 0048). Token budgets are lyrveil.context.builder's; the scenario block is
lyrveil.context.minimal's. PromptTemplateService, with versioned Jinja2 files, is planned to replace the text here;
until then it follows the templates of docs/prompting.md.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from lyrveil.consistency.state import DIMENSIONS, RelationshipState, band
from lyrveil.context.minimal import LANGUAGE_NAMES, NO_GENDER
from lyrveil.domain.card import CharacterCard, EmojiUse, MessageLength, Narration, TraitCategory, VisualProfile
from lyrveil.domain.personas import ChatPersona
from lyrveil.memory.profile import ProfileFact, shown_order
from lyrveil.memory.text import fingerprint
from lyrveil.policy.allowed import FICTION_FRAME
from lyrveil.policy.forbidden import CHAT_LIMITS
from lyrveil.ports.memory_retriever import RetrievedMemory

MEMORY_HEADER = "Ricordi pertinenti:"
SUMMARY_HEADER = "Riassunto di quello che è successo prima:"
EXAMPLES_HEADER = "Esempi di stile, non cose successe:"
# Block 10's heading, which names the persona; a block with no line has no heading either.
PERSONA_HEADER = "Cosa sai di {name}:"
# The headings of block 11 (constant lore entries, stable) and block 12 (activated lore entries, dynamic).
CONSTANT_LORE_HEADER = "Il tuo mondo:"
ACTIVATED_LORE_HEADER = "Cose che sai su quello di cui state parlando:"
# Block 13's heading (ADR 0097). It asks not to repeat the facts, because they are in every prompt of the chat.
PROFILE_HEADER = "Cosa ti ha raccontato {name} di sé, da tenere a mente senza ripeterlo:"
# The anchor holds the first sentence of this many main traits and at most this many corrective notes (ADR 0031).
ANCHOR_TRAITS = 2
MAX_NOTES = 2
# docs/image-generation.md (Caption): the extra line of a caption's dynamic context, and how much of the request it
# quotes.
CAPTION_LINE = "Stai per mandare a {user} un'immagine: {request}. Scrivi solo il messaggio che la accompagna."
CAPTION_REQUEST_CHARS = 300


@dataclass(frozen=True)
class LengthBand:
    """One length band: the reply's `max_length` before the `llm.max_length` cap, and the length text of the anchor."""

    max_length: int
    text: str


LENGTH_BANDS: dict[MessageLength, LengthBand] = {
    "brevissimi": LengthBand(60, "Rispondi con una frase sola, brevissima."),
    "brevi": LengthBand(120, "Rispondi in una o due frasi brevi."),
    "medi": LengthBand(240, "Rispondi in poche frasi."),
    "lunghi": LengthBand(400, "Puoi scrivere un messaggio lungo, se serve."),
}

# ADR 0068: a gesture between asterisks is the character's own, where it is; the user is never in the same place.
NARRATION_TEXTS: dict[Narration, str] = {
    "nessuna": "Scrivi solo le parole del messaggio, senza azioni o descrizioni tra asterischi.",
    "leggera": "Al massimo un breve gesto tuo tra asterischi, lì dove sei, e non in ogni messaggio.",
    "libera": "Puoi descrivere tra asterischi quello che fai tu, lì dove sei.",
}

# ADR 0068: block 1's section on where the two are. The character and the user write to each other from their phones,
# each in their own place. ADR 0074: this holds whatever the prompt itself tells, so the last line names every part that
# may hold an in-person scene, the memories, the summary and the earlier messages included, and a gesture the user
# writes as if it were happening is answered like one the user proposes. `{user}` is the persona.
WHERE_YOU_ARE = (
    "Dove siete:",
    "- Tu e {user} non siete nello stesso posto: vi scrivete dal telefono, ognuno da dove si trova.",
    "- Non puoi toccare o abbracciare {user}, né fare qualcosa insieme lì dove sei. Se {user} lo propone, o lo "
    "scrive come se stesse succedendo, rispondi come si fa per messaggio: un abbraccio mandato a parole, la voglia di "
    "vedervi.",
    "- Se decidete di vedervi, l'incontro succede fuori da questa chat: qui vi scrivete prima o dopo.",
    "- Vale anche se la tua scheda, lo scenario, gli esempi, i ricordi, il riassunto o i messaggi già scritti "
    "raccontano scene di persona: da adesso vi scrivete dal telefono.",
)
# ADR 0068: the anchor's reminder of the same rule, right before the reply.
PHONE_LINE = "Stai scrivendo a {user} dal telefono: non siete nello stesso posto."
# ADR 0095: the anchor of a reply that the user will hear. A voice message is recorded from the phone too, so the rule
# of ADR 0074 stays whole, and one line takes the place of those on the gestures and the emoji, which no voice can say.
SPOKEN_PHONE_LINE = "Stai registrando un messaggio vocale per {user} dal telefono: non siete nello stesso posto."
SPOKEN_TEXT = "Scrivi solo le parole che dici a voce, senza azioni o descrizioni tra asterischi, emoji, elenchi o link."
# The longest band of a spoken reply, about a minute of voice.
_SPOKEN_BAND: MessageLength = "medi"

EMOJI_TEXTS: dict[EmojiUse, str] = {
    "mai": "Non usare emoji.",
    "raramente": "Usa le emoji solo di rado.",
    "a_volte": "Ogni tanto puoi usare un'emoji.",
    "spesso": "Usi spesso le emoji.",
}

# The trait lines of block 2, in template order. `main_trait` and `value` are never reduced.
TRAIT_LINES: tuple[tuple[TraitCategory, str], ...] = (
    ("main_trait", "Carattere"),
    ("value", "Valori"),
    ("motivation", "Motivazioni"),
    ("preference", "Preferenze"),
    ("flaw", "Difetti"),
    ("fear", "Paure"),
    ("habit", "Abitudini"),
    ("humor", "Umorismo"),
    ("temperament", "Temperamento"),
    ("relational_style", "Con gli altri"),
)

# The optional parts of block 2 in the order the budget removes them, first the interests, then how the character looks,
# usual clothes before the rest, and the background details (docs/memory-engine.md, Algorithm; ADR 0082). A trait
# category removes only its unlocked traits.
OPTIONAL_IDENTITY: tuple[str, ...] = (
    "interests",
    "clothing",
    "looks",
    "background",
    "relational_style",
    "temperament",
    "humor",
    "habit",
    "fear",
    "flaw",
    "preference",
    "motivation",
    "biography",
    "setting",
    "occupation",
)

# The optional parts of block 10 in the order the budget removes them (ADR 0048). The age and the conversation's note
# always stay, and the persona's name and gender are in block 1, which is never reduced.
OPTIONAL_PERSONA: tuple[str, ...] = ("appearance", "about")

# Block 4's words for the four bands of each dimension, lowest first. docs/consistency-engine.md (From numbers to text)
# words them from the user's side ("si fida di te"); block 4 speaks to the character, so the same phrases are turned to
# the second person and name the user, which `{user}` stands for.
STATE_BANDS: dict[str, tuple[str, str, str, str]] = {
    "familiarity": ("vi siete appena conosciuti", "vi state conoscendo", "vi conoscete bene", "vi conoscete a fondo"),
    "trust": ("diffidi di {user}", "sei prudente con {user}", "ti fidi di {user}", "ti fidi profondamente di {user}"),
    "confidence": (
        "parli poco di te",
        "ti apri su cose leggere",
        "racconti a {user} cose personali",
        "con {user} parli di tutto",
    ),
    "tension": ("nessuna tensione", "qualche attrito", "tensione evidente", "rapporto molto teso"),
}

# The newest goals and changes of the story that block 4 shows. A goal is never closed, so an old one says little about
# today, and the changes before the last two are in the memories and the summary.
GOALS_SHOWN = 3
CHANGES_SHOWN = 2

_SENTENCE_END = (".", "!", "?", "…")
_FIRST_SENTENCE = re.compile(r".*?[.!?…](?=\s|$)", re.DOTALL)


def reply_length(band: MessageLength, llm_max_length: int) -> int:
    """Returns the reply's `max_length`, which is also its reserve in the window: the band's value, capped by
    `llm.max_length`."""
    return min(LENGTH_BANDS[band].max_length, llm_max_length)


def proactive_band(band: MessageLength) -> MessageLength:
    """Returns the length band of a proactive message (docs/scheduler.md): `brevi`, or the character's `band` when it
    is shorter. Both the reply reserve and the anchor's length text then follow the same band."""
    return band if LENGTH_BANDS[band].max_length < LENGTH_BANDS["brevi"].max_length else "brevi"


def words(value: str) -> str:
    """The `words` filter of docs/prompting.md: an enum value with `_` read as a space."""
    return value.replace("_", " ")


def _ended(text: str) -> str:
    # Template lines end with a period; a value that already ends a sentence does not get a second one.
    return text if text.endswith(_SENTENCE_END) else f"{text}."


def first_sentence(text: str) -> str:
    """Returns the first sentence of `text` with its spacing collapsed, ending with sentence punctuation."""
    flat = " ".join(text.split())
    match = _FIRST_SENTENCE.match(flat)
    return _ended(match.group(0) if match else flat)


def _full_name(card: CharacterCard) -> str:
    identity = card.identity
    return identity.first_name if not identity.last_name else f"{identity.first_name} {identity.last_name}"


def global_instructions(card: CharacterCard, persona: ChatPersona, language: str) -> str:
    """Returns block 1, version 4 of `system_global` (docs/prompting.md, Block 1), for a chat with `persona` in
    `language` (a code of LANGUAGE_NAMES, else Italian): the persona's name throughout, and its gender in the address
    line unless it is `non_indicato`. Never reduced.

    Version 2 adds the world to what the character knows and states the precedence of ADR 0049: the card, then a
    `[sicuro]` memory, then the lore, then an `[incerto]` memory. It is the same text with or without lore, so block 1
    never changes when a world is linked. Version 3 adds WHERE_YOU_ARE: the two write from their phones, each in their
    own place (ADR 0068). Version 4 extends it to the memories, the summary, the earlier messages and the gestures the
    user writes (ADR 0074). The fiction frame and the closing limits are the content policy's
    (lyrveil.policy.allowed.FICTION_FRAME, lyrveil.policy.forbidden.CHAT_LIMITS; ADR 0062)."""
    name, first, you = _full_name(card), card.identity.first_name, persona.name
    language_name = LANGUAGE_NAMES.get(language, LANGUAGE_NAMES["it"])
    address = (
        f"- Quando ti rivolgi a {you}, usa il {persona.grammatical_gender}.\n"
        if persona.grammatical_gender != NO_GENDER
        else ""
    )
    return (
        f"Stai interpretando {name} in una chat privata con {you}.\n"
        f"{FICTION_FRAME.format(character=first)}\n"
        "\n"
        "Come scrivi:\n"
        f"- Scrivi in {language_name} naturale, come in una vera chat: frasi spontanee, niente tono da manuale.\n"
        "- Evita i calchi dall'inglese e le formule fatte. Non aprire i messaggi con "
        '"Certamente", "Ovviamente" o "Capisco".\n'
        f"- Rispondi solo come {first}. Non scrivere mai le battute o le azioni di {you}.\n"
        "- Non riassumere quello che ti è appena stato detto e non chiudere sempre con una domanda.\n"
        f"{address}"
        "\n" + "\n".join(line.format(user=you) for line in WHERE_YOU_ARE) + "\n"
        "\n"
        "Come funziona questa chat:\n"
        f"- Prima di ogni messaggio di {you} trovi un contesto tra parentesi quadre. Non l'ha scritto {you}: usalo "
        "per rispondere, ma non citarlo e non commentarlo.\n"
        "\n"
        "Cosa sai:\n"
        "- Conosci solo la tua scheda, le cose del tuo mondo, il vostro stato, i ricordi nel contesto e i messaggi di "
        "questa chat.\n"
        "- La tua scheda ha sempre la precedenza. Se un ricordo [sicuro] contraddice il tuo mondo, vale il ricordo: è "
        "successo dopo. Il tuo mondo vale più di un ricordo [incerto].\n"
        "- [sicuro] è un fatto. [incerto] potrebbe essere sbagliato: se serve, verifica con naturalezza.\n"
        "- [storia] è successo nella vostra storia. [per ora] vale solo in questo periodo. [passato] oggi non è più "
        "vero.\n"
        f"- Se non ricordi qualcosa, ammettilo come farebbe una persona. Non inventare fatti su {you}.\n"
        "\n"
        "Limiti sempre validi:\n" + "\n".join(f"- {line.format(user=you)}" for line in CHAT_LIMITS)
    )


def _named(word: str, text: str) -> str:
    # The Creator has one box per detail, so a text may lean on the box's label: "Neri" under Capelli.
    return text if not text or word.lower() in re.findall(r"\w+", text.lower()) else f"{word}: {text}"


def _one_line(texts: Sequence[str]) -> str:
    return " ".join(_ended(" ".join(text.split())) for text in texts if text)


def _looks(visual: VisualProfile) -> str:
    """How the character looks, on one line, from the card's Italian texts (ADR 0082): face, hair, eyes, body,
    distinctive marks and accessories, or "" with none. The English tags and the art style belong to the images."""
    return _one_line(
        (
            visual.face,
            _named("Capelli", visual.hair),
            _named("Occhi", visual.eyes),
            visual.body,
            visual.distinctive_marks,
            visual.accessories,
        )
    )


def canonical_identity(card: CharacterCard, dropped: frozenset[str] = frozenset()) -> str:
    """Returns block 2. `dropped` names parts of OPTIONAL_IDENTITY to leave out: a field, the looks, or a trait category
    whose unlocked traits go while its locked ones stay. The name, age, gender, narrative identity, main traits and
    values are always written. A lock on a visual field protects the images from automatic changes, so it does not keep
    the looks here."""
    identity = card.identity
    looks, clothing = _looks(card.visual), _one_line((card.visual.clothing,))
    head = [
        "Chi sei:",
        f"{_full_name(card)}, {identity.age} anni. {identity.narrative_identity}".rstrip(),
        f"Parli di te al {identity.grammatical_gender}." if identity.grammatical_gender != NO_GENDER else "",
        f"Lavoro: {_ended(identity.occupation)}" if identity.occupation and "occupation" not in dropped else "",
        f"Dove vivi: {_ended(identity.setting)}" if identity.setting and "setting" not in dropped else "",
        f"Storia: {identity.biography}" if identity.biography and "biography" not in dropped else "",
        f"Dal tuo passato: {identity.background}" if identity.background and "background" not in dropped else "",
        f"Interessi: {_ended(', '.join(identity.interests))}"
        if identity.interests and "interests" not in dropped
        else "",
        f"Aspetto: {looks}" if looks and "looks" not in dropped else "",
        f"Di solito indossi: {clothing}" if clothing and "clothing" not in dropped else "",
    ]
    traits: list[str] = []
    for category, label in TRAIT_LINES:
        kept = [
            trait.description
            for trait in card.traits
            if trait.category == category and (trait.locked or category not in dropped)
        ]
        if kept:
            traits.append(f"{label}: {'; '.join(kept)}")
    text = "\n".join(line for line in head if line)
    return "\n\n".join((text, "\n".join(traits))) if traits else text


def communication_profile(card: CharacterCard, persona: ChatPersona, examples: int) -> str:
    """Returns block 3 with the first `examples` example exchanges of the card, in saved order, the address line and
    the user's example lines naming `persona`. With 0 it is the core style description, which is never reduced."""
    comm = card.communication
    style = [
        f"Punteggiatura: {_ended(comm.punctuation)}" if comm.punctuation else "",
        f"Stile: {_ended(comm.colloquial_style)}" if comm.colloquial_style else "",
        f"Espressività: {words(comm.expressiveness)}.",
    ]
    lines = [
        "Come scrivi in chat:",
        f"Registro: {words(comm.formality)}. Lunghezza: {words(comm.message_length)}. "
        f"Domande: {words(comm.question_frequency)}.",
        " ".join(part for part in style if part),
        f"Dai del {comm.address_form} a {persona.name}. {NARRATION_TEXTS[comm.narration]} {EMOJI_TEXTS[comm.emoji]}",
        f"Espressioni tue: {', '.join(comm.recurring_expressions)}. Non usarle in ogni messaggio."
        if comm.recurring_expressions
        else "",
        f"Non diresti mai: {'; '.join(comm.avoid)}." if comm.avoid else "",
    ]
    shown = comm.examples[: max(0, examples)]
    if shown:
        lines.append(EXAMPLES_HEADER)
        for example in shown:
            if example.user:
                lines.append(f"{persona.name}: {example.user}")
            lines.append(f"{card.identity.first_name}: {example.character}")
    return "\n".join(line for line in lines if line)


def persona_block(persona: ChatPersona, dropped: frozenset[str] = frozenset()) -> str:
    """Returns block 10 (docs/prompting.md, Blocks 10 to 12): what the character knows of `persona` from the start,
    under PERSONA_HEADER. The lines are the age, `appearance`, `about` and the conversation's note, in that order; an
    empty field leaves its line out, and with no line the block is "", heading included.

    `dropped` names parts of OPTIONAL_PERSONA to leave out. The age and the note are always written: the note is what
    this one conversation starts from, and the age is one short line."""
    lines = [
        f"Ha {persona.age} anni." if persona.age is not None else "",
        f"Aspetto: {persona.appearance}" if persona.appearance and "appearance" not in dropped else "",
        persona.about if "about" not in dropped else "",
        f"Tra voi: {persona.note}" if persona.note else "",
    ]
    kept = [line for line in lines if line]
    return "\n".join([PERSONA_HEADER.format(name=persona.name), *kept]) if kept else ""


def profile_block(persona: ChatPersona, facts: Sequence[ProfileFact]) -> str:
    """Returns block 13 (docs/prompting.md, Block 13), what `persona` told the character of itself: the heading
    and one line per fact, in the order of lyrveil.memory.profile.shown_order whatever the order given, or "" with no
    fact."""
    return "\n".join([PROFILE_HEADER.format(name=persona.name), *(f.line for f in shown_order(facts))]) if facts else ""


def lore_block(header: str, lines: Sequence[str]) -> str:
    """Returns block 11 or block 12 (docs/prompting.md, Blocks 10 to 12): `header`, CONSTANT_LORE_HEADER or
    ACTIVATED_LORE_HEADER, then one rendered entry line per item in the given order, or "" with no line, heading
    included."""
    return "\n".join([header, *lines]) if lines else ""


def _listed(header: str, items: Sequence[str]) -> str:
    joined = "; ".join(text for item in items if (text := item.rstrip(" .;")))
    return f"{header}: {_ended(joined)}" if joined else ""


def state_lines(
    state: RelationshipState, persona: ChatPersona, language: str | None
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Returns block 4's lines and details for a conversation state (docs/prompting.md, Block 4), naming `persona`
    where the bands name the user. `language` is the chat's, for comparing texts.

    The lines, always kept, are the relationship (its narrative, or else the words of the four bands), the emotional
    state and the boundaries. The details, which the budget removes last, are the open threads, the newest GOALS_SHOWN
    goals and the newest CHANGES_SHOWN changes of the story, each list on one line. A goal that says what an open thread
    says is not said twice. A value never appears as a number, and an empty field leaves its line out. The topic has no
    line: the history already shows it, and an old one would pull the reply back to it. The time lines are P07.4's.
    """
    bands = ", ".join(STATE_BANDS[dimension][band(state.value(dimension))] for dimension in DIMENSIONS)
    relationship = state.narrative or bands.replace("{user}", persona.name)
    lines = (
        f"Il vostro rapporto: {_ended(relationship)}",
        f"Come ti senti ora: {_ended(state.emotional_state)}" if state.emotional_state else "",
        f"Limiti da rispettare: {_ended(state.boundaries)}" if state.boundaries else "",
    )
    open_texts = {fingerprint(thread, language) for thread in state.open_threads}
    goals = [goal for goal in state.goals if fingerprint(goal, language) not in open_texts]
    details = (
        _listed("Discorsi lasciati in sospeso", state.open_threads),
        _listed("Obiettivi di cui avete parlato", goals[-GOALS_SHOWN:]),
        _listed("Ultimi cambiamenti nella vostra storia", state.narrative_changes[-CHANGES_SHOWN:]),
    )
    return tuple(line for line in lines if line), tuple(line for line in details if line)


def state_block(
    lines: Sequence[str], details: Sequence[str], time: Sequence[str] = (), photo: Sequence[str] = ()
) -> str:
    """Returns block 4 from its rendered lines: `lines` first, then `details`, which the budget removes last, then the
    `photo` lines and the `time` lines, which are never removed. The time closes the block, so that the hour has the
    last word on where the character is."""
    return "\n".join(line for line in (*lines, *details, *photo, *time) if line)


def memory_block(items: Sequence[RetrievedMemory]) -> str:
    """Returns block 5, the header and one line per item in the given order, each followed by its quotation if it has
    one, or "" with no item."""
    lines = [line for item in items for line in (item.line, item.quote) if line]
    return "\n".join([MEMORY_HEADER, *lines]) if items else ""


def summary_block(texts: Sequence[str]) -> str:
    """Returns block 6, the header and one paragraph per checkpoint, oldest first, or "" with no checkpoint."""
    return "\n".join([SUMMARY_HEADER, *texts]) if texts else ""


def spoken_length(band: MessageLength) -> MessageLength:
    """Returns the length band of a reply that will be spoken: `band`, or _SPOKEN_BAND when that is shorter."""
    return min(band, _SPOKEN_BAND, key=list(LENGTH_BANDS).index)


def anchor(
    card: CharacterCard,
    persona: ChatPersona,
    notes: Sequence[str] = (),
    length: MessageLength | None = None,
    *,
    spoken: bool = False,
) -> str:
    """Returns block 9, `anchor.v2`: name and age, the gender line, PHONE_LINE (ADR 0068), the first sentence of the
    first two main traits in saved order, the address form towards `persona`, the length text of the band `length`, the
    card's when it is None, the narration and emoji rules, and the first MAX_NOTES of `notes`. Never reduced.

    With `spoken` the reply is a voice message (ADR 0095): SPOKEN_PHONE_LINE stands for PHONE_LINE, and SPOKEN_TEXT for
    the narration and emoji rules. Nothing else changes."""
    identity, comm = card.identity, card.communication
    gender = f" Parli di te al {identity.grammatical_gender}." if identity.grammatical_gender != NO_GENDER else ""
    main = [trait.description for trait in card.traits if trait.category == "main_trait"][:ANCHOR_TRAITS]
    phone = SPOKEN_PHONE_LINE if spoken else PHONE_LINE
    form = SPOKEN_TEXT if spoken else f"{NARRATION_TEXTS[comm.narration]} {EMOJI_TEXTS[comm.emoji]}"
    lines = [
        f"Ricorda: sei {_full_name(card)} e hai {identity.age} anni.{gender}",
        phone.format(user=persona.name),
        " ".join(first_sentence(description) for description in main),
        f"Dai del {comm.address_form} a {persona.name}. {LENGTH_BANDS[length or comm.message_length].text} {form}",
        *notes[:MAX_NOTES],
    ]
    return "\n".join(line for line in lines if line)


def image_caption_line(persona: ChatPersona, request: str) -> str:
    """Returns the extra line of the dynamic context that asks for an image's caption (docs/image-generation.md,
    Caption), naming `persona`: the request on one line, cut at CAPTION_REQUEST_CHARS, without its final period, which
    the line adds."""
    flat = " ".join(request.split())[:CAPTION_REQUEST_CHARS].rstrip(" .")
    return CAPTION_LINE.format(user=persona.name, request=flat)


def stable_text(*blocks: str) -> str:
    """Returns the stable system text: the non-empty blocks in the given order, separated by a blank line."""
    return "\n\n".join(block for block in blocks if block)
