# ADR 0069: Asking to see is asking for a photo

Status: accepted (2026-12-17). Amends: the image request detector of [Image generation](../image-generation.md#manual-mode)
([ADR 0065](0065-photo-requests-in-the-users-language-and-new-characters-in-the-interface-language.md)). Owner report
of 2026-12-17: "fammi vedere", "voglio vederti" and the like mean that the user wants a photo.

## Context
- The detector asked for a request phrase and an image noun within six words: "mandami una foto", "voglio un selfie".
  The way people ask on a phone often names no picture: "fammi vedere!", "fatti vedere", "fammi vedere come sei
  vestita", "mostrami le mani". Since [ADR 0068](0068-the-character-writes-from-the-phone.md) the two are never in the
  same place, so the only way the character can show something is a picture.
- A match replaces the text reply with an image request: about 50 s and a model switch, cancelled with one click. A
  false positive costs more than a miss, which the image button still covers.
- Measured on 2026-12-17 with two sets of everyday Italian phrases. The first was written to build the rule; the second
  was written afterwards and run once before any change, as an estimate on text the rule had not seen:

  | Set | Detector | Photo requests recognized | False positives |
  | --- | --- | --- | --- |
  | Design (45 requests, 34 look-alikes) | before | 1 of 45 | 0 of 34 |
  | Design | after | 45 of 45 | 0 of 34 |
  | Held out (25 and 25) | first version of the rule | 18 of 25 | 3 of 25 |
  | Held out | after the fixes it showed | 24 of 25 | 0 of 25 |

  The held-out run led to more leads (the colloquial "che hai addosso", "quanto sei", "di te"), "voglio proprio
  vederti", the noun "taglio", and cancel phrases ("con i miei occhi", "un giorno", "con te"), so its second line is no
  longer a held-out figure. The one miss left is "vorrei vederti mentre disegni": "disegni" is also an image noun, so the
  sentence goes to the first rule.

## Decision
- A sentence without an image noun goes to a second rule, the view rule. A view phrase asks to be shown something
  (`fammi vedere`, `mostrami`, `mi fai vedere`, `fammelo vedere`, `voglio vedere`, `posso vedere`) or to see the
  character (`voglio vederti`, `fatti vedere`, `fammiti vedere`, `mostrati`, `posso vederti`). It is a request when it is
  neither negated nor a statement, by the same lists as the first rule, and the rest of its clause:
  - holds no cancel phrase: a wish to meet (`stasera`, `domani`, `di persona`, `quando`, `con te`) or the user's own
    things (`mio`, `miei`);
  - and, once the fillers at its start (`dai`, `adesso`, `un po'`, `per favore`) are dropped, is empty, opens with a
    lead (`come sei`, `com'è`, `dove`, `cosa indossi`, `cosa stai`, `il tuo`, `la tua`, `te`; for the character also
    `in`, `con`, `mentre`, `come`), or holds a noun of something to see among its first four words (body, clothes,
    places, people, pets, food).
- Everything else stays as it was: a sentence with an image noun follows the first rule, so "mi fai vedere la foto di
  ieri?" is still a question about an existing photo, and `images.auto_detect_requests` turns both rules off.
- The lists are seven files in `prompts/it/`, one phrase per line, so a later language adds its own files and the rule
  reads them as ADR 0065 reads the others.

## Alternatives
- Ask the text model whether a message wants a picture: it understands more, but adds a generation before every reply
  or every ambiguous one, and gives a different answer for the same text. The detector stays deterministic.
- Any "vedere" without an image noun: "voglio vederti stasera", "fatti vedere dal medico" and "vorrei vedere un film"
  would each start a photo.
- A wider reach than four words for the noun of something to see: "fammi vedere il nuovo taglio di capelli" needed the
  noun "taglio" instead, while a wider reach let more look-alikes through.

## Consequences
- In the real app on the demo data volume, with the owner's Melody 26B-A4B and the showcase character Kaede: "Fammi
  vedere!" after she said what she was baking, "Voglio vederti" after she said what she wore, and "Fammi vedere dove
  sei" each produced a picture about 53 s later, with a scene drawn from the chat (the tarts and éclairs, the kitchen,
  the café); "Voglio vederti stasera" got a text reply
  ([verification](../verification/2026-12-17-p19-3-asking-to-see.md)).
- A vocative without a comma ("fatti vedere Kaede") is not a filler and the rule misses it; with a comma it matches.
- Tests: T-IMG-03 holds the 69 view requests and 59 look-alikes of both sets, the clause limit and the reach of four
  words.
