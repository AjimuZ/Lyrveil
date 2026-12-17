# ADR 0067: Keep the CUDA kernel cache of the text runtime, and SmartCache for a gemma4 custom profile

Status: accepted (2026-12-17). Amends: the text runtime's mounts ([Operations](../operations.md#reference-compose-file),
[ADR 0003](0003-service-topology-and-networks.md)) and the launch values of a custom text profile
([Models](../models.md#selecting-a-profile)). Owner report of 2026-12-17: the system is sometimes slow, and text
replies and photos should be faster.

## Context
- The owner's active text profile is a custom `gemma4` model, Melody 26B-A4B in Q4_K_M (16.4 GiB). It does not fit
  the 12 GB card: the runtime keeps 8.9 GiB on the GPU and 9.1 GiB of experts in RAM.
- Measured from the stored lifecycle events (829 events, 2026-12-09 to 2026-12-17): loading the text model took 78.6 s
  at the median (p90 129 s), and the text model was ready again 80.3 s after a photo ended (41 photos). Text
  generations themselves took 2.5 s at the median; loading the image model 10.3 s, a render 29.9 s.
- Timed loads of the same file and launch values on the reference machine, with the stack stopped:

  | Load | Until the API answers | First generation |
  | --- | --- | --- |
  | As today, twice | 78.5 s, 72.3 s | 14.1 s, 14.3 s |
  | `--usemmap`, twice | 66.4 s, 61.5 s | 14.2 s, 13.7 s |
  | CUDA cache in a kept folder, first load | 73.9 s | 14.2 s |
  | CUDA cache in a kept folder, next load | **17.3 s** | **0.7 s** |

  Reading the tensors took 1 to 13 s. Each load spent about 55 s after creating the context, whatever the page cache
  or mmap. KoboldCpp prints "the following step may take a few minutes (only for first launch)": the CUDA driver
  compiles the kernels it needs and keeps them in `~/.nv/ComputeCache`. The runtime's `HOME` is `/tmp`, a tmpfs that
  the container loses at every stop, so every load compiled them again. The kept cache holds 34 MB.
- Replies reuse the cached prompt when it only grows, also with the dynamic block at its end (688 of 3,800 tokens
  processed). A different prompt in between, a memory extraction, a summary, a photo's caption or scene, replaces the
  cached one, and the next reply processes the whole prompt again: 3,986 tokens, 1.8 s for 4,000 tokens and about
  3.6 s at the full 8,192. With `SMART_CACHE=2` the first replies after a structured prompt processed 2,726 and 680
  tokens instead of 3,986 and 4,087 (58 % fewer at the median), and the runtime's peak RAM rose from 11.0 to 12.4 GiB
  of the 23.5 GiB Docker sees. That meets the rule of [GPU orchestration](../gpu-orchestration.md): at least 50 % less
  processing and a peak at least 4 GiB below the memory Docker sees.
- `SWA_PADDING` 2048 changed nothing in these trials, and a JSON grammar did not slow generation (33 to 36 tokens per
  second with or without). The 5 tokens per second seen in the logs for structured tasks were the first generation
  after a load, slowed by the same kernel compilation.

## Decision
- The text runtime gets one writable folder: the subpath `cache/cuda-llm` of the data volume, mounted at
  `/var/cache/lyrveil-cuda`, with `CUDA_CACHE_PATH` pointing there and `CUDA_CACHE_MAXSIZE` at 1 GiB. Everything else
  stays as before: read-only root, read-only model and launch file, no route out.
- Docker refuses to start a container whose volume subpath is missing, so the folder is made in three places: setup
  makes `cache` and `cache/cuda-llm` owned by 10001:10001, the backend makes it at every start before the orchestrator
  loads the text model (`ensure_cache_folder`), and the gpu level makes it in its test volume.
- A custom text profile of a family the catalog does not have, today `gemma4`, takes `SMART_CACHE=2` on the target
  tier. The reduced tier and every catalog profile keep 0.

## Alternatives
- `--usemmap`: 7 to 11 s faster, because the file is not copied, but the 55 s compilation stays. Not taken: GPU.3
  measured no gain for the catalog profiles, and the compilation is the real cost.
- Rebuild KoboldCpp with kernels for compute capability 8.9: no compilation at all, but a build of our own instead of
  the pinned release, for every card generation.
- A Docker volume of its own for the cache: it would need a folder owned by 10001 in the image, so a rebuilt image,
  and a third volume for setup, start and the backups to know.
- A switch that turns off memory extraction, summaries and the photo caption to slim the system, which the owner
  suggested if needed. Not built: these run while the user is idle and are aborted within a second when a reply or a
  photo is asked for, and their only cost to a reply was the prompt they replaced, which SmartCache now keeps. Turning
  them off would cost what the owner ranks first, the characters' coherence: no new memories, mood or relationship
  changes, and no summaries of a long chat. The owner can still ask for it.

## Consequences
- After a photo the text model answers again about 18 s after the image model stops, instead of about 80 s, and the
  first reply after any load takes under a second instead of 14 s. The first load after an installation, a driver
  update or a deleted folder still compiles once.
- The cache is not backed up and needs no backup: deleting it costs one slow load.
- An installation from before this ADR gets the folder from the backend at its next start, and the new mount with
  `setup.cmd -Rebuild`, which recreates the runtime containers. An existing launch file keeps `SMART_CACHE=0` until
  the profile is applied again in **Impostazioni**.
- Tests: `test_launch_file.py` makes the folder once and keeps its files; `test_model_profiles.py` writes
  `SMART_CACHE=2` for a gemma4 custom profile on the target tier and 0 on the reduced tier. The timings above are
  manual measurements of 2026-12-17; the gpu level's switch test (T-GPU-07) has not been rerun with the cache.
