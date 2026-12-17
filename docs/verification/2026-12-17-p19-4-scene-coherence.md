# P19.4 in the real app: a photo keeps the place and clothes of the chat, 2026-12-17

Status: recorded 2026-12-17, for [ADR 0070](../decisions/0070-a-photo-keeps-the-place-and-clothes-of-the-chat.md). A
controlled measurement of the scene step and two end-to-end chats; not a protocol of the `quality` level. Run on the
separate demo data volume, so no chat of the owner was read or touched; the probe chats and their images were deleted
at the end.

Machine: Windows 11 Pro with Docker Desktop, RTX 4070 12 GB, nothing else on the GPU. Lyrveil on `lyrveil-data-demo`.
Text model: the owner's Melody 26B-A4B, registered there as a `gemma4` custom profile, selected and applied with
**Applica ora**; the runtime log showed it loaded. Image model: NoobAI-XL 1.1. Characters: the showcase's Yuki (a
bookbinder; usual outfit a black turtleneck and a grey cardigan) and Kaede (a pastry chef; a white blouse and a brown
apron), both with English cards. The chats were written in Italian.

## The scene step, old and new prompt

A script in the backend container rendered the scene prompt of `image_scene.v3` (the installed module, without caption
or previous photo) and of `image_scene.v4` (with them) for the same recent messages, caption, previous photo and
request, generated it on the loaded model with the job's grammar, temperature (0.3), `max_length` and validation, and
judged each scene by its tags. Five generations per case and prompt. The pictures were not drawn.

| Case | What the chat says | v3 | v4 |
| --- | --- | --- | --- |
| Design set, Yuki | | | |
| Clothes named | "una felpa rossa enorme e dei pantaloncini", on the sofa | 5 | 5 |
| Same place | at her desk in her bedroom, said ten messages earlier; previous photo there | 0 | 5 |
| Place changed | "sono al bar in piazza con Giulia e Marco"; previous photo in the bedroom | 5 | 5 |
| Caption refuses the request | "fammi vedere il pigiama"; "Niente pigiama, sono ancora al lavoro" | 0 | 5 |
| Clothes changed | "mi sono messa il pigiama a righe, sono a letto"; previous photo in sweater and jeans | 0 | 5 |
| Same clothes | previous photo in sweater and jeans at the library; nothing said about clothes | 0 | 5 |
| Held-out set, Kaede, written after the design set was final | | | |
| Clothes named | "mi sono messa la tuta grigia e i calzettoni" | 0 | 5 |
| Same place | at the beach with her dog, said ten messages earlier; previous photo there | 0 | 5 |
| Place changed | "torno a casa a piedi lungo il lungomare"; previous photo in the bakery | 5 | 5 |
| Caption refuses the request | "vai al parco"; "Altro che parco: impasto fino ai gomiti!" | 0 | 0, then 5 |
| Clothes changed | "vestitino blu e sandali"; previous photo in sweater and jeans | 5 | 5 |
| Same clothes | previous photo in sweater and jeans at the café counter | 0 | 5 |
| Look-alike: the caption accepts a place in the request | "Eccomi al porto" | 5 | 5 |
| Look-alike: the caption does not mention it | "Esci in giardino"; "Eccola!" | 5 | 5 |

The design set first ran at 25 of 30 with `v4`: "Same clothes" went back to the usual outfit in all five runs, so rule
11 was made to copy `outfit` and `scene_clothing` as they are. The held-out set then ran once with that prompt, 25 of
30: a request that named a place won over a caption that refused it, so rule 1 now says that the caption wins. After
that change both sets passed (30 of 30 and 40 of 40 with the look-alikes, added to check that a place asked for is
still drawn). The held-out numbers after the fix no longer estimate unseen text.

## End to end

The same six steps in a new chat with each character, with the backend image of the working tree before and after
the change: "Dove sei adesso e cosa hai addosso?", "Mandami una foto", "Cosa stai facendo adesso?", "Mandami un'altra
foto", "Ora vai a metterti il pigiama, dai", "Fammi vedere com'è il pigiama". The scenes were read from the image
metadata.

| Run | Place, photo 1 to photo 2 | Clothes | Third photo |
| --- | --- | --- | --- |
| Before, Kaede | kitchen, kept | usual; the apron she named went among the objects | pajamas in "indoors, shop" after "It's way too early for pajamas!" and a caption that gave in |
| Before, Yuki | library workshop, kept | usual, although she said "oversized grey sweater" | pajamas in "indoors" after "Not yet. Still working." and a caption describing them |
| After, Kaede | café, kept | usual, nothing named | an oversized shirt, the pajama her caption described |
| After, Yuki | library workshop, kept | "work clothes", the words she used, kept in photo 2 | "plain cotton pajamas", as her caption described |

The model's replies differ between runs, so the two chats do not compare case by case; they show that the caption and
the previous photo reach the scene in the real job and that two photos in a row keep place and clothes. Two flaws
stayed: "work clothes" is a vague tag where the usual outfit would have done, and "pajamas" was written in `objects`
as well as in `scene_clothing`, against rule 4.

## Checks

- Unit and integration tests: the prompt carries the caption and a recent previous photo in order and leaves out an
  old or missing one; the fallback keeps the previous photo's place, time and clothes; the job reads the newest live
  photo of the same chat and none after the images are deleted. Backend suite, ruff, format and mypy `--strict`
  passed.
