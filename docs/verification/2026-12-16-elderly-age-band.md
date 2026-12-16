# The `elderly` age band on NoobAI-XL 1.1, 2026-12-16

Status: recorded 2026-12-16, for [ADR 0062](../decisions/0062-content-policy-in-two-mirrored-files.md). Six real
renders, three seeds before and after the change, reviewed by eye. Not a protocol of the `quality` level: one
character, one scene, no blind review.

## What changed

A `1other` character older than 64 got `old, wrinkles` after `adult`. NoobAI-XL reads `old` as a date tag, and the
`noobai` base negative holds it, so the age tag was in both prompts. The band is now `elderly, wrinkles`.

## What ran

Machine: Windows 11 Pro with Docker Desktop, RTX 4070 12 GB. Lyrveil's text runtime was drained with
`python -m lyrveil.cli drain-gpu --timeout 180` and resumed afterwards; no other model was loaded.

- Graphs: built in the backend's test image with `VisualConsistencyService.build` and `build_workflow`, for the
  catalog profile `noobai-xl-1.1` (`NoobAI-XL-v1.1.safetensors`), preset `alta`, aspect `portrait`, its default
  settings. The `before` graph is the `after` graph with `elderly` written as `old`; the negative is the same in both.
- Character: `1other`, age 70, `white hair`, `short hair`, `blue eyes`, `muted colors`, usual outfit `brown vest, white
  shirt`. Scene: the protocol's `cafe` scene (`upper body`, `smile`, `looking at viewer`, `sitting`, `holding cup`,
  `cafe`, `window`, `day`, `warm lighting`).
- Seeds: 4101, 4102 and 4103, the protocol's. ComfyUI 0.43.0, about 22 seconds a render.

## Result

| Seed | `old, wrinkles` (before) | `elderly, wrinkles` (after) |
| --- | --- | --- |
| 4101 | Young face, no sign of age | Older face, lines under the eyes; reads as about forty |
| 4102 | Young face, no sign of age | Elderly: glasses, wrinkles at the eyes and mouth |
| 4103 | Young face, no sign of age | Older face, faint lines; reads as about forty |

Before the change no render showed age, which agrees with the tag cancelling itself. After it every render is older,
and one of three reads as seventy. The band is better and still not reliable for a `1other` character: a stronger lever,
such as weighting the band, is not measured here.
