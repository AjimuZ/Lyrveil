# P19.3 in the real app: asking to see is asking for a photo, 2026-12-17

Status: recorded 2026-12-17, for [ADR 0069](../decisions/0069-asking-to-see-is-asking-for-a-photo.md). A detector
measurement on phrase sets and one end-to-end run; not a protocol of the `quality` level. Run on the separate demo data
volume, so no chat of the owner was read or touched; the probe chats and their images were deleted at the end.

## The detector on phrase sets

The detector is pure, so it was measured in the backend's test image, without a model. Both sets are now in
`tests/unit/test_image_request_detector.py`.

| Set | Detector | Photo requests recognized | False positives |
| --- | --- | --- | --- |
| Design (45 requests, 34 look-alikes) | before | 1 of 45 | 0 of 34 |
| Design | after | 45 of 45 | 0 of 34 |
| Held out (25 and 25), run once before any fix | first version of the rule | 18 of 25 | 3 of 25 |
| Held out | after the fixes | 24 of 25 | 0 of 25 |

Missed by the first version: "fammi vedere che stai facendo", "vorrei proprio vederti", "fammi vedere un po' di te",
"fammi vedere il nuovo taglio di capelli", "voglio vedere quanto sei bella", "fammi vedere che hai addosso", "vorrei
vederti mentre disegni". Wrongly taken: "voglio vedere con i miei occhi", "vorrei vedere il tuo paese un giorno",
"vorrei vedere la tua città con te". All but the last miss were fixed; one fix first let "mostrami che hai ragione"
through, so the colloquial "che" leads were narrowed to what can be seen.

## End to end

Machine: Windows 11 Pro with Docker Desktop, RTX 4070 12 GB, nothing else on the GPU. Lyrveil on `lyrveil-data-demo`
with the backend image built from the working tree. Text model: the owner's Melody 26B-A4B, registered there as a
`gemma4` custom profile, selected and applied with **Applica ora**; the runtime log showed it loaded. Image model:
NoobAI-XL 1.1. Character: the showcase's Kaede, a pastry chef with an English card; the user wrote in Italian.

| First message | Request | Result |
| --- | --- | --- |
| "Cosa stai preparando oggi?" (fruit tarts and éclairs) | "Fammi vedere!" | picture after 53 s; scene: bakery and kitchen, the tarts and éclairs |
| "Come sei vestita oggi?" (work clothes and an oversized beige sweater) | "Voglio vederti" | picture after 53 s; scene: selfie in the kitchen |
| "Dove sei adesso?" (cleaning the café) | "Fammi vedere dove sei" | picture after 53 s; scene: wide shot of the café |
| "Ciao Kaede!" | "Voglio vederti stasera" | text reply after 4 s, no picture |

The scenes were read from the image metadata; the pictures were not judged. In the second row the scene kept the usual
outfit and put the beige sweater among the objects, the incoherence between text and outfit of P19 point 2.

## Not covered

Rocinante X 12B, the owner's own characters, and phrases in other languages were not tried.
