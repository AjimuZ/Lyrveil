# Image models for anime and realistic characters, a study of sources (2026-12-24)

Status: research on public sources (P26.1). No model was downloaded or run for it, and Lyrveil has drawn nothing with the
models below except NoobAI-XL and Illustrious XL. The comparison on the target machine is P26.7.

## What was asked

On 2026-12-24 the owner asked for realistic people beside the anime characters, and whether the anime model in use is the
best one for an RTX 4070 with 12 GB of VRAM and 32 GB of RAM.

## How it was read

- Five agents read separate parts: anime models, realistic models, memory and time, the same person in many pictures, and
  the code of Lyrveil. Two more, one for each style, opened the sources again and corrected the first five. Where they
  differ, this page follows the second two.
- **Measured** means that the source gives a figure with its card. **Inferred** means a calculation from another card or
  another model. **Claimed** means that the author of the model says it.
- Read again at the source while this page was written: the sampler code of the pinned ComfyUI, the revisions, sizes and
  hashes of the first four files below, the release notes of Juggernaut XL Ragnarok, the card of NoobAI-XL 1.1, and the
  three times on an RTX 4070 that are not Lyrveil's own.

## The two verdicts

**Anime: NoobAI-XL 1.1 stays the default.** Nothing older is proven better. It is not proven to be the best either: the
serious rival is Anima, a newer and smaller model, and no public test compares the two on hands, on an adult look or on
the same person twice. Its **Aesthetic v1.1** file is the one to measure first.

**Realistic: Juggernaut XL Ragnarok**, downloaded only on request. It is SDXL, so it uses the graph, the container and the
memory that are measured already, its negative prompt works, and it is one file without a login. Its
[release notes](https://civitai.com/api/v1/models/133005) say that two explicit image sets were merged into it, at 0.15 and
0.10. So the gaps in the
[safeguards](../decisions/0018-adult-only-characters-and-content-safeguards.md) are closed first (P26.2), and the
comparison checks that clothed people stay clothed. If they do not, the fallback is Juggernaut XL v9, an earlier model of
the same line whose card is only about photography. RealVisXL V5.0 is a candidate of the comparison. **Juggernaut Moss
V1**, a newer photographic model, is the likely later default, but nobody has compared it with SDXL.

| File | Repository and revision | Bytes | SHA-256 | License |
| --- | --- | --- | --- | --- |
| `juggernautXL_ragnarok.safetensors` | [`Kandoo/Juggernaut-XL-Ragnarok`](https://huggingface.co/Kandoo/Juggernaut-XL-Ragnarok) `aa701fd414bf7810d7403342d645c404cd307459` | 7,105,350,162 | `dd08fa32f98d05a2443ca1419e46df1575a0811f6e3b246d9dd47ff20f5eb66a` | CreativeML OpenRAIL-M |
| `anima-aesthetic-v1.1.safetensors` | [`circlestone-labs/Anima`](https://huggingface.co/circlestone-labs/Anima) `1bb9a04f43992ebb2ad28bcdb79bf14fc6ddf101` | 4,182,230,656 | `3c1868387a3a1ff504bbb87c33678321965ead381fcf87afbd0264daa600c082` | CircleStone Labs Non-Commercial 1.2; private use allowed |
| `qwen_3_06b_base.safetensors` | The same | 1,192,135,096 | `cd2a512003e2f9f3cd3c32a9c3573f820bb28c940f73c57b1ddaa983d9223eba` | The same |
| `qwen_image_vae.safetensors` | The same | 253,806,246 | `a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f` | The same |
| `juggernaut_moss_v1_int8_convrot.safetensors` | [`Kandoo/Juggernaut-Moss`](https://huggingface.co/Kandoo/Juggernaut-Moss) `b5c2a12da7d112dd674c33da0393fab965f63399` | 5,413,698,958 | `5d114e08684ce9e069c3812df8a51aa97c0fbe14ba7b9c8ecd4367aa8559f429` | Apache 2.0 |

Juggernaut Moss also needs a text encoder and a VAE, 13.0 GB in all. The rows are records of what was read, not entries of
the [catalog](../models.md#image-profiles).

## The numbers

| Number | Kind | Card, and who | Source |
| --- | --- | --- | --- |
| SDXL in Lyrveil: 9.0 s **Rapida**, 21.1 s **Alta**, 7.0 to 10.7 s to load, peak 11,631 of 12,282 MiB | Measured | RTX 4070 12 GB, this project | [2026-11-25](2026-11-25-gpu-image-profiles.md) |
| Ragnarok: about 9 s and 22 s | Inferred | From the row above: same architecture and size | None |
| Anima at 1024x1536: Aesthetic v1.0 38.5 s (30 steps, CFG 4), Turbo v1.0 7.6 s (10 steps, CFG 1); peak 8.5 GB of VRAM for the whole card, about 14.5 GB of RAM | Measured | RTX 4070 12 GB on Windows, one user, mean of 3 | [note.com](https://note.com/sepiablue/n/nc0b2feee1ae8) |
| Anima with the two passes of **Alta**: 45 to 54 s, at or over the 45 s of [ADR 0026](../decisions/0026-two-pass-image-rendering.md) | Inferred | From the row above | None |
| MOSS-Image Base, the base of Juggernaut Moss, at 1024x1536 in 8 steps: 20.5 to 22.8 s, peak 11.24 GB | Measured | RTX 4070 12 GB, one author, 4 cases | [civarchive.com](https://civarchive.com/articles/38915) |
| Juggernaut Moss V1: 23 s at 1024x1024, 40 s at 1024x1536, 60 to 80 s at the size its card advises | Inferred | From other cards | None |
| MOSS-Image SFT, int8: 11.0 to 11.5 GB of VRAM, 3.8 to 5.2 GB of RAM | Measured | RTX 3060 12 GB, the author of the workflow | [civarchive.com](https://civarchive.com/models/3050400) |
| SDXL in Docker Desktop: 12.45 GB of RAM as it is, 7.44 GB with `--disable-pinned-memory`, 5.30 GB with `--fast-disk` | Measured | RTX 5060 Ti, one user | [ComfyUI issue 15679](https://github.com/Comfy-Org/ComfyUI/issues/15679) |
| Qwen-Image-2.1 int8 at 1024x1024 in 12 steps: 9.6 s, 16 to 17 s with a reference picture | Measured | RTX 4070 12 GB, one author | [qwen21-fast-comfyui](https://github.com/kuraneko1/qwen21-fast-comfyui) |
| Qwen-Image-2.1 keeps a drawn face at 0.875 near and 0.406 far, by a face comparison | Measured | 9 near pictures of 3 women, full weights, one author | [imago issue 148](https://github.com/huangyingting/imago/issues/148) |
| Krea 2 Turbo draws people 9.9 years older than asked, about 25 years for 18 to 29 | Measured | 80 prompts read by an automatic age estimator, which has its own error | [civarchive.com](https://civarchive.com/articles/40019) |

Qwen-Image-2.1 has the best evidence of the realistic models, but its
[license](https://huggingface.co/Qwen/Qwen-Image-2.1/blob/main/LICENSE) allows only "research or evaluation".

## What is only opinion

- **Anima follows a scene better and keeps two people apart.** Several
  [small tests](https://lilting.ch/en/articles/one-obsession-anima-2b-2-9b-illustrious-compare) say so, with one to four
  seeds, judged by their author's eye.
- **Hands.** Two users prefer Anima's ([one](https://note.com/stray_dog0012/n/n9d14432b3818),
  [two](https://note.com/nobinlog/n/n68e6174cf4da)), and [one](https://huggingface.co/circlestone-labs/Anima/discussions/155)
  reports many errors on a very hard pose. Nobody counts.
- **Ragnarok against RealVisXL.** One [test](https://stablediffusion.online/blog/juggernaut-xl-vs-realvisxl-v5) with 4
  pictures each, and no winner.
- **Juggernaut Moss beats its base in 73 % of the pairs.** Claimed: the test is by its own author. Two small outside tests
  ([one](https://note.com/jitann/n/n2f540494b191), [two](https://github.com/CodyChuGit/ShotoPhopEX/pull/143)) also
  prefer it for photographs, but only against other MOSS models.
- **NoobAI-XL 1.1 over Illustrious XL 2.0.** [Lyrveil's own test](2026-12-09-image-quality-tags.md) gave 9 pairs to 4, but
  an agent judged it, and not blind. Of 13 pairs with a winner, chance alone gives 9 or more about 13 times in 100. An
  adult look in 18 images of 18 still allows a real failure rate of about 15 %. Choosing it was reasonable, not proven.

## What nobody has measured

- Anima against NoobAI-XL 1.1 on hands, on an adult look and on the same person twice.
- Any photographic SDXL model against a newer one, and whether Ragnarok undresses a clothed person unasked.
- The age that a realistic model draws when the prompt says a number, for any model but Krea 2 Turbo.
- Juggernaut Moss V1 on an RTX 4070, and the RAM that a model in separate files takes under WSL2.
- Two checkpoints one after the other in the same ComfyUI session.
- Any of these models with Lyrveil's own prompts.

## Claims that did not hold

| Claim of the first reading | What the source says |
| --- | --- |
| Anima has no time on an RTX 4070, and would take 17 to 20 s | It has one, in the table above, and it is slower |
| Anima Base draws nudity whatever the prompt says | [Both prompts](https://lilting.ch/en/articles/anima-2-9b-derivatives-latest-compare) of that test asked for nudity |
| The license of Anima is stricter than NoobAI's | Not for the pictures: the [NoobAI card](https://huggingface.co/Laxhar/noobai-XL-1.1) forbids their commercial use, and Anima's license allows it. Private use is allowed by both |
| Anima Turbo at CFG 2 is a usual way to run it | The author made it for 8 steps at CFG 1. CFG 2 is advice of two users |
| Juggernaut XL Ragnarok is only a photographic model | Its release notes name the two explicit sets. RealVisXL's page lists explicit parts too, and NoobAI was trained on whole image boards, so no SDXL model here is clean |
| RealVisXL costs as much time as the others | Its card asks for a sampler that runs the model twice for each step, or for 50 steps |
| Juggernaut Moss takes 35 to 55 s at the size its card advises | Too optimistic: 60 to 80 s, inferred |
| MOSS is weak on people | That score is of another variant, with one picture for each task |
| The model with the fewest gigabytes to load is the realistic choice | Z-Image Turbo and FLUX.2 klein run at CFG 1, where the safety negative does nothing |

## What follows

- **CFG 1 switches the negative prompt off.** The pinned ComfyUI drops it in
  [`sampling_function`](https://github.com/Comfy-Org/ComfyUI/blob/426f5eea52a7ece1dd599fff4cb6cd1f352ddd24/comfy/samplers.py#L609-L613).
  A model made for CFG 1 cannot keep the safety negative, whatever its pictures look like. P26.2 closes this and the other
  gaps that the reading of the code found.
- **The default changes only by a measurement.** P26.7 compares the models blind on the target machine, with a rule that is
  written before anybody looks.
- **The same person twice.** No model that only reads text guarantees it. A picture that Lyrveil itself drew can be a
  reference later (P26.9), never a photo of a person.
