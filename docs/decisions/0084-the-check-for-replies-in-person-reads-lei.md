# ADR 0084: The check for replies in person reads "lei"

Status: accepted (2026-12-24). Amends: the list and the matching of
[ADR 0076](0076-a-recorded-check-for-replies-in-person.md)
([Consistency engine](../consistency-engine.md#delivered-in-p048b), V14).

## Context
- V14 finds replies that act as if the two were in the same place. Its list holds only "tu" forms ("ti prendo la mano",
  "accanto a te"), so for a character that says "lei" it finds only the replies that also slip into "tu".
- The courtesy forms are ambiguous where "ti" is not. "Le" is also "to her", "la" also a thing, "lei" also another woman
  or a female character that tells of itself, and "si sieda" also depends on "voglio che". A model may leave out the
  capital of "Lei".

## Decision
- `prompts/it/in_person.txt` gets the sections `[lei narrated]`, `[lei spoken]`, `[lei excused]` and `[lei others]`,
  read with the common ones only when the card's address form is `lei`. A missed case is preferred to a wrong hit:
  - an entry with a capital ("La abbraccia", "accanto a Lei", "Sua mano") counts only with that capital and inside a
    sentence, as V13 already reads "Lei";
  - without a capital, only inside a span, and only a gesture that the character itself makes on another body ("le
    prendo la mano"). What the wind, a cat or a third person does as well ("le accarezza il viso") needs the capital or
    the first person, and "mi avvicino a lei" always the capital, because "lei" may be a stove or a locomotive;
  - outside a span, without a capital, only a request to the user ("si sieda accanto a me", "mi dia la mano");
  - a wish, a plan or a memory in its "lei" form ("se viene", "immagini", "che si sieda") rules out its span or
    sentence, together with the common excuses;
  - a reply that names somebody else ("nonna", "collega", "la vicina", "passeggera") counts no "lei" form at all. A
    title does so only with its article: "la signora" is another person, "signora" alone may call the user.
- The rest of ADR 0076 holds: the check is Italian only, recorded only, and one hit starts the same note. The note does
  not change: it speaks to the character with "tu" and names the user, as every line of the prompt does.

## Alternatives
- Counting every "le" and "la" inside a span: simple, and wrong for a cup, a cat or a grandmother.
- Only the forms with a capital: precise, but a model that writes "le" in lowercase would never be noticed.
- Looking for the last woman named before "le": a parser of references, for a number that only starts a reminder.

## Consequences
- V14 misses more for a "lei" character than for a "tu" one: "Le prendo la mano." at the start of a message, a gesture in
  a reply that also names a relative, "\*mi siedo accanto a lei\*" without the capital, and "gli" for a male user. The
  two rates cannot be compared.
- "\*La abbraccio forte\*" is missed too, although it is a natural way to write that gesture: the capital at the start
  of a span may be only that of the start, and "la" a blanket. The forms with "La" count only after another word.
- A person given only by name ("Giulia ha paura. \*le prendo la mano\*"), or by a word that the list does not hold, is
  still counted by mistake.
- Characters that say "tu" get the same counts as before.
- Not measured: how the two text models write the courtesy forms in a gesture, and how many hits are wrong.
- Tests: T-CON-08 covers the new forms, what they leave out and the note. They were written and have not run.
