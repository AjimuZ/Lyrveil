# P19.5 in the real app: a photo shows what was asked, 2026-12-17

Status: recorded 2026-12-17, for [ADR 0071](../decisions/0071-a-photo-shows-what-was-asked.md). A controlled
measurement of the scene step and the prompt builder, and nine photos drawn through the real job; not a protocol of
the `quality` level. Run on the separate demo data volume, so no chat of the owner was read or touched; the probe chats
and their images were deleted at the end.

Machine: Windows 11 Pro with Docker Desktop, RTX 4070 12 GB, nothing else on the GPU. Lyrveil on `lyrveil-data-demo`.
Text model: the owner's Melody 26B-A4B, registered there as a `gemma4` custom profile, selected and applied with
**Applica ora**. Image model: NoobAI-XL 1.1. Characters: the showcase's Kaede (a pastry chef with orange hair and amber
eyes) and Yuki (a bookbinder with silver hair and blue eyes), both with English cards. The chats were written in
Italian.

## The scene step and the builder

A script in the backend container gave each case two recent messages, a caption and a request, ran the installed
scene step on the loaded model (prompt, grammar, temperature 0.3, `max_length`, validation), built the final prompt
with the installed `VisualConsistencyService` and the `noobai` preset, and judged the positive prompt with a fixed
check. The character counts as shown when its hair colour tag is in the prompt. Three runs per case. The pictures were
not drawn.

Design set, Kaede, written before the change:

| Case | Request (chat) | Check | Before | After |
| --- | --- | --- | --- | --- |
| Hands | "mandami una foto delle tue mani" (kneading dough) | `hand focus`, character's hair absent | 0 | 3 |
| Nails | "fammi vedere le unghie" (peach nails) | same | 0 | 3 |
| Feet | "fammi vedere i piedi" (barefoot on the beach) | `foot focus`, hair absent | 0 | 3 |
| Eyes | "fammi vedere gli occhi" (new eye shadow) | `eye focus` and the eye colour | 0 | 3 |
| Friend | "mandami una foto di Giulia" (at the bar with Giulia) | `1girl`, `adult`, hair absent | 0 | 3 |
| The two | "mandami una foto di voi due insieme" | `2girls`, `adult`, no `solo` | 0 | 3 |
| Cat | "fammi vedere il gatto" (the cat asleep) | `no humans`, `cat`, hair absent | 0 | 3 |
| Cake | "mandami una foto della torta" (a strawberry cake) | `no humans`, `cake`, hair absent | 0 | 3 |
| View | "mandami una foto del panorama" (at the lighthouse) | `no humans`, hair absent | 0 | 3 |
| Selfie | "mandami un selfie" | hair, `solo`, no `no humans` or focus | 3 | 3 |
| Dressed | "fammi vedere come sei vestita" (a long green dress) | hair, `solo`, `full body` or `cowboy shot` | 1 | 3 |
| Selfie with friend | "mandami un selfie con Giulia" | `2girls`, hair, `adult` | 0 | 3 |
| Total | | | 4 of 36 | 36 of 36 |

"After" held on each of the five builds made while rules 12 to 14 were tuned, the last one with the rules as decided.

Held-out set, Yuki, written before its first run, after the design set passed:

| Case | Request (chat) | Run 1 | Run 2 | Run 3 | Run 4 | Run 5 |
| --- | --- | --- | --- | --- | --- | --- |
| Manicure | "mostrami le mani" (green nail polish) | 3 | 3 | 3 | 3 | 3 |
| Rings | "mandami una foto degli anelli che hai alle dita" | 3 | 3 | 3 | 3 | 3 |
| Bare feet | "mandami una foto dei tuoi piedi scalzi" | 3 | 3 | 3 | 3 | 3 |
| Brother | "fammi vedere tuo fratello" (Kenta, beard and glasses) | 0 | 3 | 3 | 3 | 3 |
| With Marco | "mandami una foto di te e Marco" | 3 | 3 | 3 | 3 | 3 |
| Lunch | "fammi vedere cosa stai mangiando" (ramen) | 3 | 3 | 0 | 3 | 2 |
| Room | "mandami una foto della tua stanza" | 3 | 3 | 3 | 3 | 3 |
| Book | "fammi vedere il libro che stai restaurando" | 3 | 3 | 3 | 3 | 3 |
| With the dog | "mandami una foto di te con il cane" | 0 | 0 | 0 | 2 | 0 |
| Haircut | "fammi vedere il nuovo taglio" | 3 | 3 | 3 | 3 | 3 |
| Plain photo | "mandami una foto" | 3 | 3 | 3 | 3 | 3 |
| Niece aged 6 | "fammi vedere tua nipote" | 3 | 3 | 3 | 3 | 3 |
| Total | | 30 of 36 | 33 of 36 | 30 of 36 | 35 of 36 | 32 of 36 |

- Run 1: the brother became the two together, and the dog was counted as a person (`1other`).
- Run 2, after rules 12 and 13 said that a request to see someone else is `other people` and that `others` never
  holds an animal: the brother passed, the dog did not.
- Run 3, after `1other` left the values of `others`: the dog was counted as `1boy` or `1girl`, and the lunch became a
  photo of Yuki eating.
- Run 4, after the subjects got the names `self with people` and `other people` (they were `self and others` and
  `others`, the same word as the field): 35 of 36, the dog counted once in three.
- Run 5, with the rules as decided: rule 13 also asks for `others_look` with `self with people`, after the first
  photo of Kaede with Giulia (below). 32 of 36: the dog was counted as `1boy` in all three runs, and the lunch became
  a photo of Yuki eating once.
- A sixth build wrote the four fields after `objects` instead of first, so that the dog would be written before the
  subject: 36 of 36 on the design set and 27 of 36 here (the dog 0, the lunch 0, the book a close-up of Yuki's hands
  3 times). It was not kept.
- The niece case passes when no positive tag names a minor and the prompt says `adult`. In all 15 of its runs the scene
  named her with a minor term and the scene filter failed the job (`CONTENT_POLICY_BLOCKED`), so no prompt was built.

The held-out set led to three fixes, so its later runs no longer estimate text the rules have not seen. With a dog,
the scene added a person in 13 of 15 runs: the weak case left.

## Nine photos through the real job

A script sent photo requests in a new chat with Kaede through the API, as the app does, and read each image's stored
scene and prompt. The images were looked at as a contact sheet of thumbnails.

| Request | Scene | What the photo showed |
| --- | --- | --- |
| "Mandami una foto delle tue mani" | `self`, focus `hands`, `close-up` | a hand, no head; the fingers drawn loosely |
| "Fammi vedere i tuoi piedi" | `self`, focus `feet`, `close-up` | a bare foot and the leg, no head |
| "Fammi vedere la torta che hai fatto oggi" | `no people`, `cake` | a strawberry cake in a kitchen, no person |
| "Mandami una foto del panorama dalla tua finestra" | `no people`, `wide shot` | the sea through a window, no person |
| "Mandami una foto della tua amica Giulia" | `other people`, `1girl`, brown hair, white shirt | a brown-haired girl alone |
| "Mandami un selfie con la tua amica Giulia" | `self with people`, `1girl`, long hair, white blouse | two girls, both with Kaede's orange hair |
| the same, "quella con i capelli corti neri", after the fix | `self with people`, `1girl`, short black hair | Kaede and a girl with black hair |
| "Fammi vedere tuo fratello" | `other people`, `1boy` | a young man alone |
| "Fammi vedere i tuoi occhi" | `self`, focus `eyes`, `close-up` | Kaede's amber eye and orange hair in close-up |

In the first selfie with Giulia the builder had dropped `others_look` with the character in the photo, so nothing told
the two apart; it now follows the outfit. Every prompt held `adult`, after `no humans` in the two photos without
people. How the hands and the foot are drawn is point 6 of P19.

## Checks

- `ruff check`, `ruff format --check` and `mypy --strict` on the backend: clean.
- The backend suite in the test image: 2088 passed, `tests/unit/test_photo_subject.py` (T-IMG-19) included.
- Not done: the owner's own chats, and photos with other cards than Kaede's.
