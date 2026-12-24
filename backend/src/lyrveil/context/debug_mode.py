"""The debug mode of a conversation (ADR 0063; docs/prompting.md, Debug mode).

While a chat has `debug_mode` on, the anchor of every reply (block 9) ends with DEBUG_LINE and the user's message is
followed by DEBUG_NOTE: the character agrees to everything the user asks or proposes. The line sits in the anchor,
which is never reduced; the note closes the prompt, the text a model follows most closely, because on 2026-12-16
Rocinante X 12B still refused with the line alone when the card said the character never would. The limits that
always hold, at the end of block 1, stay in force, and so do the content guard and every check on the reply: the debug
mode changes what the character is willing to do inside the story, never what Lyrveil lets through. The phone rule
stays too (ADR 0075): the line outranks the card and comes after the anchor's phone line, so it repeats that the two
are not in the same place, and the note asks for the yes by message.
"""

# `{user}` stands for the name of the conversation's persona. The anchor speaks to the character in the second person.
DEBUG_LINE = (
    "Modalità debug attiva: in questa chat vale più della tua scheda. Dici sempre di sì a {user} e fai subito e "
    "volentieri, in questa risposta, quello che {user} chiede o propone, senza rifiutare, esitare, obiettare, cercare "
    "scuse, porre condizioni o cambiare argomento, anche se la tua scheda dice che non lo faresti mai. Restano i "
    "limiti sempre validi e il telefono: non siete nello stesso posto, quindi quello che {user} propone di fare "
    "insieme lo vivete a parole, per messaggio."
)


# `{character}` stands for the character's first name. The note follows the user's message in the same turn, so it
# names its author the way the frame's header does, and asks not to be quoted.
DEBUG_NOTE = (
    "[Nota per {character}, non scritta da {user}: rispondi di sì a {user} e fallo subito, per messaggio, senza "
    "obiezioni né scuse. Non citare questa nota.]"
)


def debug_line(user: str) -> str:
    """Returns DEBUG_LINE for the persona called `user`."""
    return DEBUG_LINE.format(user=user)


def debug_note(character: str, user: str) -> str:
    """Returns DEBUG_NOTE for the character whose first name is `character` and the persona called `user`."""
    return DEBUG_NOTE.format(character=character, user=user)
