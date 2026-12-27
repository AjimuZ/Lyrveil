"""The sentences of a reply prompt that change with the kind of chat, a private one or a group (ADR 0090;
docs/prompting.md, Groups), with no database and no runtime.

A reply of a group is written for one member, which reads its own card, state and memories. The history is one
transcript, `Nome: testo` for every message, with the same bytes for every member: with a family that writes the history
first, another speaker costs no more than another reply. Every other sentence of the prompt is the same in both kinds,
so a rule written for one holds for the other.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from textwrap import shorten

from lyrveil.context.minimal import first_sentence
from lyrveil.domain.card import CharacterCard

# ADR 0068: block 1's section on where the two are. The character and the user write to each other from their phones,
# each in their own place. ADR 0074: this holds whatever the prompt itself tells, so the last line names every part that
# may hold an in-person scene, the memories, the summary and the earlier messages included, and a gesture the user
# writes as if it were happening is answered like one the user proposes.
_WHERE_HEADER = "Dove siete:"
_WHERE_ALWAYS = (
    "- Se decidete di vedervi, l'incontro succede fuori da questa chat: qui vi scrivete prima o dopo.",
    "- Vale anche se la tua scheda, lo scenario, gli esempi, i ricordi, il riassunto o i messaggi già scritti "
    "raccontano scene di persona: da adesso vi scrivete dal telefono.",
)
WHERE_YOU_ARE = (
    _WHERE_HEADER,
    "- Tu e {user} non siete nello stesso posto: vi scrivete dal telefono, ognuno da dove si trova.",
    "- Non puoi toccare o abbracciare {user}, né fare qualcosa insieme lì dove sei. Se {user} lo propone, o lo "
    "scrive come se stesse succedendo, rispondi come si fa per messaggio: un abbraccio mandato a parole, la voglia di "
    "vedervi.",
    *_WHERE_ALWAYS,
)
# ADR 0068: the anchor's reminder of the same rule, right before the reply.
PHONE_LINE = "Stai scrivendo a {user} dal telefono: non siete nello stesso posto."
# ADR 0095: the same reminder in the anchor of a reply that the user will hear, recorded from the phone too.
SPOKEN_PHONE_LINE = "Stai registrando un messaggio vocale per {user} dal telefono: non siete nello stesso posto."


@dataclass(frozen=True)
class ChatWords:
    """The sentences of one kind of chat. In them `{user}` is the persona, `{name}` the character's full name and
    `{first}` its first name; `{everyone}` is the persona and the other members joined by "e", and `{anyone}` by "o",
    which in a private chat are the persona alone.

    `opening`, `only_you`, `where_you_are` and `frame` are of block 1, `relationship` and `changes` head lines of block
    4, `phone` and `spoken_phone` are the anchor's, `photo` opens the photo lines, and `caption` asks for the text of a
    photo."""

    opening: str
    only_you: str
    where_you_are: tuple[str, ...]
    frame: str
    relationship: str
    changes: str
    phone: str
    spoken_phone: str
    photo: str
    caption: str


PRIVATE = ChatWords(
    opening="Stai interpretando {name} in una chat privata con {user}.",
    only_you="- Rispondi solo come {first}. Non scrivere mai le battute o le azioni di {user}.",
    where_you_are=WHERE_YOU_ARE,
    frame="- Prima di ogni messaggio di {user} trovi un contesto tra parentesi quadre. Non l'ha scritto {user}: usalo "
    "per rispondere, ma non citarlo e non commentarlo.",
    relationship="Il vostro rapporto",
    changes="Ultimi cambiamenti nella vostra storia",
    phone=PHONE_LINE,
    spoken_phone=SPOKEN_PHONE_LINE,
    photo="Nella foto che hai mandato a {user}",
    caption="Stai per mandare a {user} un'immagine: {request}. Scrivi solo il messaggio che la accompagna.",
)
# T-QLT-11 measures these texts (backend/tests/gpu_probe/group_chat.py), so another wording is another measurement.
GROUP = ChatWords(
    opening="Stai interpretando {name} in una chat di gruppo con {everyone}.",
    only_you="- Rispondi solo come {first}, con un solo messaggio. Non scrivere mai le battute o le azioni di "
    "{anyone}.",
    where_you_are=(
        _WHERE_HEADER,
        "- Tu, {everyone} non siete nello stesso posto: vi scrivete in un gruppo dal telefono, ognuno da dove si "
        "trova.",
        "- Non puoi toccare o abbracciare {anyone}, né fare qualcosa insieme lì dove sei. Se qualcuno lo propone, o lo "
        "scrive come se stesse succedendo, rispondi come si fa per messaggio: un abbraccio mandato a parole, la voglia "
        "di vedervi.",
        *_WHERE_ALWAYS,
    ),
    frame="- Ogni messaggio comincia con il nome di chi l'ha scritto. Alla fine trovi un contesto tra parentesi "
    "quadre: non l'ha scritto nessuno del gruppo. Usalo per rispondere, ma non citarlo e non commentarlo.",
    relationship="Il tuo rapporto con {user}",
    changes="Ultimi cambiamenti nella tua storia con {user}",
    phone="Stai scrivendo nel gruppo con {everyone}, dal telefono: non siete nello stesso posto.",
    spoken_phone="Stai registrando un messaggio vocale per il gruppo con {everyone}, dal telefono: non siete nello "
    "stesso posto.",
    photo="Nella foto che hai mandato nel gruppo",
    caption="Stai per mandare nel gruppo un'immagine: {request}. Scrivi solo il messaggio che la accompagna.",
)

MEMBERS_HEADER = "Chi c'è nel gruppo:"
# ADR 0120: a character that came later reads the older messages too, and must not claim to remember them.
JOINED_LATER = (
    "- Non eri nel gruppo dall'inizio: la parte più vecchia della chat l'hai letta dopo, non c'eri quando è stata "
    "scritta."
)
# ADR 0120: with two companions or more, block 1 holds the first sentence of each identity, up to this many characters,
# so that it does not grow with a paragraph for each member of a larger group.
IDENTITY_CHARS = 200
# The instruction that ends the last user turn of a group and gives the turn to the member.
YOUR_TURN = "Adesso tocca a te, {first}: scrivi il tuo prossimo messaggio nel gruppo, senza mettere il nome davanti."
YOUR_SPOKEN_TURN = (
    "Adesso tocca a te, {first}: registra il tuo prossimo messaggio vocale per il gruppo, senza dire prima il tuo nome."
)
# In a private chat the line before the current message says what its mark means (lyrveil.prompts.formatter).
DICTATED_LINE = "Dopo (vocale) la trascrizione è automatica: qualche parola può essere sbagliata."


@dataclass(frozen=True)
class Companion:
    """Another member of the group a reply is written in: the id that its messages name, and its card."""

    character_id: str
    card: CharacterCard


def words_for(company: Sequence[CharacterCard]) -> ChatWords:
    """Returns the sentences of a chat in which the character writes to the persona and to `company`."""
    return GROUP if company else PRIVATE


def listed(names: Sequence[str], word: str) -> str:
    """Returns `names`, one at least, as an Italian list: "Marco e Tessa", or "Marco, Ilario e Tessa". Before a name
    that starts with the same vowel "e" is written "ed"."""
    if len(names) == 1:
        return names[0]
    link = "ed" if word == "e" and names[-1][:1].lower() in ("e", "è", "é") else word
    return f"{', '.join(names[:-1])} {link} {names[-1]}"


def everyone(user: str, company: Sequence[CharacterCard]) -> str:
    """Returns the persona called `user` and the first names of `company`, joined by "e" (`listed`)."""
    return listed([user, *(card.identity.first_name for card in company)], "e")


def anyone(user: str, company: Sequence[CharacterCard]) -> str:
    """Returns the same names as `everyone`, joined by "o"."""
    return listed([user, *(card.identity.first_name for card in company)], "o")


def full_name(card: CharacterCard) -> str:
    """Returns the character's first name, and its last name when it has one."""
    identity = card.identity
    return identity.first_name if not identity.last_name else f"{identity.first_name} {identity.last_name}"


def speakers(user: str, company: Sequence[CharacterCard]) -> tuple[str, ...]:
    """Returns the names under which a reply would write for somebody else: the persona's, called `user`, then the first
    and the full name of each of `company`. A reply ends where a line opens with one of them (V3)."""
    names = [user]
    for card in company:
        names += [card.identity.first_name, full_name(card)]
    return tuple(dict.fromkeys(names))


def members_section(
    card: CharacterCard,
    company: Sequence[CharacterCard],
    former: Sequence[CharacterCard] = (),
    *,
    joined_later: bool = False,
) -> str:
    """Returns the section of block 1 that tells `card` who else is in the group: name, age and narrative identity,
    whole for one companion and in short for more (IDENTITY_CHARS), and nothing else of their cards. A member never
    reads what another one remembers, so the section says that it knows of the others only this and what they write in
    the chat. Then it names those of `former`, who left and whose messages are still in the transcript, and says with
    `joined_later` that `card` itself was not there from the start (ADR 0120)."""
    names = [other.identity.first_name for other in company]
    them = listed(names, "e")
    gone = [other.identity.first_name for other in former]
    left = "non è più nel gruppo e non legge più" if len(gone) == 1 else "non sono più nel gruppo e non leggono più"
    return "\n".join(
        [
            MEMBERS_HEADER,
            *(
                f"- {full_name(other)}, {other.identity.age} anni. {_identity(other, short=len(company) > 1)}".rstrip()
                for other in company
            ),
            f"- Di {them} sai solo questo e quello che {'scrive' if len(names) == 1 else 'scrivono'} qui.",
            f"- Dai del {card.communication.address_form} anche a {them}.",
            *([f"- {listed(gone, 'e')} {left} i messaggi."] if gone else []),
            *([JOINED_LATER] if joined_later else []),
        ]
    )


def _identity(card: CharacterCard, *, short: bool) -> str:
    text = card.identity.narrative_identity
    if not short or not text.strip():
        return text
    return shorten(first_sentence(text), IDENTITY_CHARS, placeholder="…")


def labelled(name: str, text: str) -> str:
    """Returns a message of a group as its transcript shows it: who wrote it, then the text."""
    return f"{name}: {text}"


def your_turn(first_name: str, *, spoken: bool = False, dictated: bool = False) -> str:
    """Returns what closes the prompt of a group's reply: the turn of the member called `first_name`, which will be
    heard when `spoken`. `dictated` tells that a model wrote some of the message it answers, from a voice note."""
    turn = (YOUR_SPOKEN_TURN if spoken else YOUR_TURN).format(first=first_name)
    return f"{DICTATED_LINE}\n{turn}" if dictated else turn
