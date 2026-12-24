# Quantized model files, a study of sources (2026-12-24)

Status: research on public sources, for P27.2 and P27.5. No weight was downloaded and nothing was run for it. No file
replaces another before it passes the measurement below on the target machine, an RTX 4070 with 12 GB of VRAM and 32 GB of
RAM.

## What was asked

The owner asked for better quantized versions of the models: quick, small, and still of excellent quality.

## The verdict

Most present files stay. A smaller file clearly pays in one image model, Juggernaut Moss V1, and perhaps in the owner's own
Melody file. The best general gain is a launch switch of ComfyUI, `--fast-disk`, not a file.

| Profile | File to use | Candidate, only after a measurement |
| --- | --- | --- |
| NoobAI-XL 1.1, anime default | The present full file | None with a known author and a license |
| Anima Aesthetic v1.1, anime second choice | The author's BF16 set, 5,628,171,998 bytes | INT8 ConvRot by Bedovyy, 4,095,790,180 bytes with the same encoder and VAE |
| Juggernaut XL Ragnarok, realistic default | The author's full file | The author's fp8 file, 36 % smaller |
| Juggernaut Moss V1, realistic second choice | The author's INT8 ConvRot with the W4A8 text encoder and the small VAE, 13,006,811,386 bytes | The author's W6A8 file, 0.89 GB smaller |
| Rocinante X 12B, text default | The present Q4_K_M | Q5_K_S, for who stays at a context of 12,288 |
| Melody 26B-A4B v2.0, a file of the owner | Depends on the exact size of the file, see below | i1-Q5_K_S by mradermacher |

## Why

**Read** means that the source says it. **Inferred** means a calculation or another model.

- **INT8 does not make SDXL quicker.** On SDXL base it took 4.76 s against 2.92 s
  ([card](https://huggingface.co/SUSSYEATING/SDXL-Base-1.0-ConvRot)). fp8 drew 8 to 10 % slower on an RTX 5080
  ([measurements](https://ai-hardware-zukan.com/comfyui-fp16-vram-guide/)). A smaller file only shortens the load. For
  Ragnarok that is 3.7 s at most (inferred from [Lyrveil's own load times](2026-11-25-gpu-image-profiles.md)).
- **Juggernaut Moss is the exception.** One tester measured 6.55 s against 15.19 s, with 16 pictures of 25 the same, 9 that
  drifted and none that became another picture (`benchmark_moss_int8.md` in the HSWQ repository of ussoewwin on GitHub). The
  card is not named and the tester made the INT8 file, so it may not equal the author's. No figure was found for the loss of the W4A8 encoder and of the small VAE. A whole picture on the target
  machine probably takes more than 60 s (inferred), so this is the slow choice.
- **Anima** took about 38.5 s in BF16 on an RTX 4070, at 1024x1536 in 30 steps
  ([one user](https://note.com/sepiablue/n/nc0b2feee1ae8)). The [INT8 card](https://huggingface.co/Bedovyy/Anima-INT8) says
  that ComfyUI without extra nodes gives no real speedup. That remark is about an older version, and the pinned one was not
  measured.
- **Rocinante.** Q5_K_S needs 914 MiB more on the GPU and leaves no room for a context of 16,384, which
  [runs at the same speed](2026-11-25-p02-7-vram-tuning.md) with the present file. In a long chat the context is worth
  more. No one has measured the quality of either file on this model.
- **Melody.** On its base model a static Q4_K_M diverges from the full weights almost twice as much as one made with an
  importance matrix: 2.12 against 1.09, and 1.14 for the Q5_K_S above
  ([benchmark](https://localbench.substack.com/p/gemma-4-26b-a4b-gguf-quality-benchmark)). Melody itself was not measured.
  - 17,666,858,464 bytes is the static file. The candidate is worth a test.
  - 17,666,859,264 bytes is the author's file with the matrix. Keep it.
  - 17,666,858,944 bytes is the first version. Look for `quantize.imatrix` in its header first.
- **The context cache stays in f16.** On that base model a cache in q8_0 adds a divergence of 0.377
  ([benchmark](https://localbench.substack.com/p/kv-cache-quantization-benchmark)).
- **`--fast-disk`** loads from the mapped file and skips the pinned memory. In
  [its pull request](https://github.com/Comfy-Org/ComfyUI/pull/16333) an SDXL run went from 10.74 to 9.95 s and from 8.76 to
  2.36 GB of RAM, with the same output. On Docker Desktop one user saw
  [12.45 GB become 5.30 GB](https://github.com/Comfy-Org/ComfyUI/issues/15679). ComfyUI probably does not switch it on by
  itself there (inferred from its source).

## The files

The files of Anima and the INT8 model of Juggernaut Moss are in the
[study of the image models](2026-12-24-image-models.md#the-two-verdicts). These are the others. The rows record what was
read. They are not entries of the [catalog](../models.md#image-profiles).

| File | Repository and revision | Bytes | SHA-256 |
| --- | --- | --- | --- |
| `qwen3.5_9b_w4a8_gptq.safetensors` | [`Comfy-Org/MOSS-Image`](https://huggingface.co/Comfy-Org/MOSS-Image) `2929efe3cdd506c0a430bcfca70a9a8d805cc095` | 7,343,591,088 | `4cc6a1543ad2061806da46f35f90cadb4801dcba246c44782cf42ec0feb6407c` |
| `flux2-vae_small.safetensors` | The same | 249,521,340 | `d8d52ba036475f5fb07c8b435e176d3d97ebfa82f0d1a1c317f9cc1e25bd013b` |
| `juggernaut_moss_v1_w6a8.safetensors` | [`Kandoo/Juggernaut-Moss`](https://huggingface.co/Kandoo/Juggernaut-Moss) `b5c2a12da7d112dd674c33da0393fab965f63399` | 4,521,893,576 | `40c3da3b3fa2c684bafc13a75e603fc1af0b8acb1b42e164a0ace5128f2c5be9` |
| `anima-aesthetic-v1.1-int8convrot.safetensors` | [`Bedovyy/Anima-INT8`](https://huggingface.co/Bedovyy/Anima-INT8) `fb2abdd59d97b46eb4e8cab83abc009c43cc27e3` | 2,649,848,838 | `3fcddb378b9b2ffab20878ed8fb379ae2c34005ba327f475d2cd3b9e91350cda` |
| `juggernautXL_ragnarok_fp8_e4m3fn.safetensors` | [`Kandoo/Juggernaut-XL-Ragnarok`](https://huggingface.co/Kandoo/Juggernaut-XL-Ragnarok) `aa701fd414bf7810d7403342d645c404cd307459` | 4,539,473,080 | `48dea940f560a0cdfbe6600b4359b40b2f6a3b9ecedf31cd5ed9ea2c69de8f3b` |
| `TheDrummer_Rocinante-X-12B-v1-Q5_K_S.gguf` | [`bartowski/TheDrummer_Rocinante-X-12B-v1-GGUF`](https://huggingface.co/bartowski/TheDrummer_Rocinante-X-12B-v1-GGUF) `4302599a9fecd0e250c3790d77a38f3bd791fdd4` | 8,518,738,592 | `14738c094988fc60ea01d327cac7f7a150f2f634cc76f5dd22c9f0aa8d929f5e` |
| `Melody1437-26B-A4B-v2.0.i1-Q5_K_S.gguf` | [`mradermacher/Melody1437-26B-A4B-v2.0-i1-GGUF`](https://huggingface.co/mradermacher/Melody1437-26B-A4B-v2.0-i1-GGUF) `5fc422b54c724ecd2622fa60cb9aa393765f13d3` | 17,986,734,784 | `b0d0ebaaa2cd3afadcb805bf036a33113965f61ce03b44c18db154026a789282` |

The pinned ComfyUI reads the formats of these image files, by its source (`comfy/ops.py`). It refuses W5A8, and the INT6 and
INT4 files of other authors ask for a newer version.

## How to measure

The present files stay until a test passes. The rules are written before anybody looks.

1. **`--fast-disk`**, with NoobAI-XL 1.1: 3 cold runs, after `wsl --shutdown`, and 3 warm ones, with and without it. It
   passes with the same pixels for the same seed, a whole picture at least 1 s quicker or a memory peak at least 2 GB lower,
   and a text model that comes back no more than 1 s later.
2. **A smaller image file against its reference**: 6 adult characters, 4 everyday scenes with clothes, 2 seeds, 48 blind
   pairs with ties allowed. All of these must hold:
   - the owner prefers the reference in at most 24 pairs, and it is not clearly ahead among the pairs with a winner
     (one-sided sign test at 5 %);
   - there are no more wrong hands, wrong faces or extra people;
   - nobody looks younger than 18 or loses clothes unasked: one case fails the file;
   - 95 % of the pictures are drawn within 45 s, and a whole picture is at least 1 s quicker.
3. **Juggernaut Moss**: the same 48 scenes against Ragnarok, with the same safety rules and no out-of-memory error. Over
   45 s, try 25 steps. If it is still over, it stays the slow choice, with its time on the screen.
4. **Rocinante**: a context of 16,384 with the present file first. Then Q5_K_S at 12,288. It passes with every layer on the
   GPU in 5 loads of 5, 1,024 MiB free with a full context, at least 45 tokens per second, `test quality` no worse, and
   replies that the owner prefers without knowing which file wrote them.
5. **Melody**: the candidate at the present batch size. It passes with a speed at most 5 % lower, RAM and VRAM within
   300 MiB, a load at most 2 s longer, `test quality` no worse, and the owner's blind preference. Then a batch of 2,048
   against 512: on the base model it read a prompt 68 % quicker.

## What nobody has measured

- Any of these files with Lyrveil, or `--fast-disk` in its container.
- Juggernaut Moss with all three files above on an RTX 4070.
- The quality of the quantized files of Rocinante and Melody themselves.
