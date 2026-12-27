# Risks, assumptions and open questions

Status: reviewed 2026-11-01, revised 2026-11-05 after the RAM upgrade and the model catalog, and 2026-11-06 for
consistency across text profiles and the structured image prompt.

## Open questions

None. Every question raised during design has an accepted decision in [the ADRs](decisions/README.md). What can only be known by running the system has a default, a measurement and a fixed rule for what to do with the result.

## Real blockers

None. Since 2026-11-05 the reference machine meets the setup conditions: Docker sees 23.47 GiB after the 32 GB
`.wslconfig`, and no Linux distribution is needed, because Lyrveil runs from Windows
([verification](verification/2026-11-05-environment.md#after-the-changes)).

## Assumptions

Each assumption is verified by a named check. A failure triggers the stated decision, so none stays open.

| ID | Assumption | Verified by | If false |
| --- | --- | --- | --- |
| A-01 | Each measured text profile loads at its default context with at least 512 MiB of VRAM margin | T-GPU-02 | Level B becomes that profile's default. Autofit keeps it working meanwhile |
| A-02 | Each template family matches its official template and stops cleanly | T-MOD-02, T-GPU-03, T-GPU-04 | Fix the formatter through a new template version. A profile that still fails is removed from the catalog |
| A-03 | The unpacked KoboldCpp launcher runs on a read-only root | P02.1, `tests/docker/TextRuntime.Tests.ps1` without a GPU, then the first model load in P02 | Keep the single-file binary with an exec tmpfs |
| A-04 | ComfyUI runs with `cap_drop: ALL` and a read-only root | P05.1, `tests/docker/ImageRuntime.Tests.ps1` in CPU mode without a GPU (a 2026-11-07 start as user 10001 with no network, in a build stage with a writable root, wrote only under `/tmp/comfy`, where `HOME` and `TMPDIR` point), then the first GPU generation, T-GPU-06. First run (GPU.5, 2026-11-25): 18 renders with the three catalog checkpoints, no writable path beyond the tmpfs ([evidence](verification/2026-11-25-gpu-image-profiles.md)). GPU.6 (2026-11-25): a second start of the same container could not write the tmpfs until the image created `/tmp/comfy` with mode 1777; the eight restarts of the two five-round runs then passed ([evidence](verification/2026-11-25-gpu-mode-switches.md)) | Add the smallest tmpfs or capability needed and record it |
| A-05 | SDXL at 1024 x 1024, and the **Alta** second pass at 1536 x 1536, fit in the VRAM left after the desktop | T-GPU-06, T-IMG-14. First run (GPU.5, 2026-11-25), square, every catalog image profile: no out of memory with the desktop's 856 MiB in use; peak 10479 to 10575 MiB for **Rapida** and 11631 MiB for **Alta** of 12282 MiB ([evidence](verification/2026-11-25-gpu-image-profiles.md)) | The tiled workflow is the default for that machine |
| A-06 | A full mode switch takes under 150 s | T-GPU-07. First run (GPU.6, 2026-11-25), `rocinante-x-12b` and `illustrious-xl-v2.0`: 41.7 to 43.7 s over ten round trips, of which the text model's load is 30.3 to 32.4 s ([evidence](verification/2026-11-25-gpu-mode-switches.md)) | Keep the design and improve the wait messages. Batching rules limit how often switches happen |
| A-07 | The default text profile's Italian reaches the quality targets | T-QLT-01 | Improve templates and examples, then samplers. Then the [default rule](models.md#defaults-and-how-they-can-change) applies. Record any limit in the README |
| A-08 | FTS5 with Snowball stemming reaches recall at 8 of 80 % | T-MEM-22. First run (P04.3): 58 of 61, 95.1 %, on the synthetic set; the three misses are paraphrases | Tune weights and stop words. Record the result. Embeddings need a new ADR |
| A-09 | GBNF grammar gives valid JSON with acceptable speed | T-GPU-05. First run (GPU.4, 2026-11-25), `character_draft` on `rocinante-x-12b`: 3 of 3 drafts valid JSON with the schema's keys and accepted at the first attempt, 3.3 % slower than without the grammar ([evidence](verification/2026-11-25-gpu-structured-output.md)); memory extraction ran in T-QLT-06 on 2026-12-09, with 40 of 40 outputs valid after the repair ([evidence](verification/2026-12-09-extraction-rocinante.md)) | Generic JSON grammar plus validation and repair |
| A-10 | Group 0 lets a non-root user use the Docker socket on Docker Desktop | P01.4. The socket's mode was measured | Run that one container as user 0, with all capabilities dropped |
| A-14 | Compose volume subpaths work with external volumes on Docker Desktop for Windows | T-DCK-04, T-DCK-13 | Mount whole volumes and keep launch files in a third small volume |
| A-11 | Docker `internal: true` networks work with `--gpus` on Docker Desktop | T-DCK-08, T-GPU-01, T-GPU-12. GPU.7, 2026-11-26: the backend, the orchestrator and both runtimes on internal networks only, with no default route, no connection out and no public name, answered and rendered on the real GPU ([evidence](verification/2026-11-26-gpu-resilience.md)) | Keep the network and add an egress check. Never publish a runtime port |
| A-12 | The default text profile meets the speed rule: median at least 15 tokens per second, first token of a 6000-token prompt within 20 s. Since [ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md) the default is `rocinante-x-12b`, dense and fully in VRAM; measured on 2026-11-25 at 53.0 tokens per second and 2.22 s at context 12288 | T-GPU-14 | Lower the context or the batch of the default, or make `rocinante-12b-v1.1` the default through a new ADR |
| A-13 | The **Alta** render stage stays at most 45 s at the 95th percentile | T-IMG-14. First run (GPU.5, 2026-11-25): 21.06 s for each catalog image profile over three square renders with the checkpoint loaded, so **Alta** stays the default ([evidence](verification/2026-11-25-gpu-image-profiles.md)) | **Rapida** becomes the default. **Alta** stays selectable |
| A-15 | Models treat the bracketed dynamic context in the last user turn as context, not as the user's words, and the split layout meets at least as many hard targets as a single system text | T-QLT-05, with the layout comparison of [ADR 0031](decisions/0031-stable-prefix-dynamic-context-and-anchor.md) | Return to a single system text through a new ADR, keeping the anchor at the end |
| A-16 | Each catalog text profile meets the hard targets of the consistency protocol and the extraction evaluation after one tuning round | T-QLT-05, T-QLT-06 | The profile leaves the catalog through a new ADR. Its file can still be registered as a custom profile |
| A-17 | The age bands and the structured identity render as intended on the default image profile | T-QLT-07 | Change the band tags in the vocabulary and measure again. Record the limit in the README |
| A-18 | One text model keeps the voices of two characters apart in the same chat, also those of up to six, and a change of speaker costs little | T-QLT-11, with two and with three; up to six, by hand ([Checks still to run](pending-checks.md#memory-and-group-chats)). Written, not yet run | The owner chooses between new wording, groups for one text model alone, and no groups ([ADR 0090](decisions/0090-group-conversations.md)). When only the larger ones fail, `MAX_MEMBERS` goes down ([ADR 0120](decisions/0120-larger-groups.md)) |

## Risk register

Owner for all rows: the project maintainer.

| ID | Risk | Likelihood | Impact | Mitigation | Response if it happens |
| --- | --- | --- | --- | --- | --- |
| R-01 | Italian sounds artificial, because no profile names Italian support | Medium | High | Quality protocol on both text profiles, examples per character, calque list, DRY | Tune and record. Apply the default rule. Accept the documented limit |
| R-02 | 16 GB machines swap or fail in image mode | Medium | Medium | Reduced tier with a 12B default that fits in VRAM, `.wslconfig`, swap, [ADR 0027](decisions/0027-hardware-tiers-after-ram-upgrade.md) | Tiled workflow, then **Rapida**. Advise closing programs |
| R-03 | The terms of `rocinante-x-12b` and `rocinante-12b-v1.1` are not stated, and since [ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md) one of them is the default | Medium | Medium | Base models under Apache 2.0, never redistribute, acceptance step before download, clear notice | Remove a profile from the catalog if its terms become incompatible |
| R-04 | NVML gives partial data on WSL2 | Known | Low | Docker is the authority. NVML is only a memory gauge | Show unknown values as unknown |
| R-05 | Other programs hold VRAM | High | Medium | Autofit, thresholds, blocked state with a clear message | Wait, inform, never touch them |
| R-06 | A socket compromise gives control of Docker | Low | Critical | [Controls](security.md#docker-socket) | Rotate token, rebuild, review. Residual risk accepted |
| R-07 | Upstream runtime breaks an API | Medium | Medium | Pinned versions, contract document, recorded fixtures | Stay pinned until re-verified |
| R-08 | A pinned download disappears upstream | Medium. It happened to KoboldCpp `v1.124.1` between 2026-11-01 and 2026-11-05 | High | Pinned revisions and hashes. Users keep local copies | Update the pin after verification, as in [ADR 0028](decisions/0028-koboldcpp-pin-v1-124-2.md) |
| R-09 | Mode switching feels slow | High | Medium | Batching, honest status, text queue | Measured targets and improved messages |
| R-10 | Prompt changes reduce cache reuse and slow replies | Medium | Medium | Stable prefix with the dynamic context after the history, selection bonus, coarse time values, SWA padding and SmartCache as measured levers | Measure `last_process`, and tune |
| R-11 | Models generate unwanted content | Medium | High | Global rules, content guard, safety negatives, license terms | Add terms to lists. Guards remain best-effort |
| R-12 | The product encourages unhealthy attachment | Low | High | Clear simulation notice, proactive off by default, no guilt, leaving fiction on danger | Reinforce the rules in templates |
| R-13 | Private data enters Git | Low | Critical | Ignore rules first, synthetic fixtures, audit | [Publishing](publishing.md#never-commit) procedure |
| R-14 | Docker Desktop updates change GPU behavior | Medium | Medium | Preflight on each start | Record the working versions in verification notes |
| R-15 | User loses data by resetting Docker Desktop's data or uninstalling it, which deletes the volumes | Low | High | External volumes, daily backups copied to a Windows folder, a README warning | Run setup, then restore the newest backup |
| R-16 | Memory extraction stores wrong facts | Medium | Medium | Provenance, labels, Memory Studio, tombstones, the long-memory protocol (T-QLT-09, not yet run) | The user corrects. Quality tests add the case |
| R-17 | SQLite corruption or a disk failure | Low | High | WAL with `synchronous=FULL`, Linux filesystem only, backups | Restore from backup |
| R-18 | Characters drift in long chats, or differ between text profiles | Medium | Medium | Identity block never cut, the anchor before each reply, the reply normalizer, corrected checks, the consistency protocol on every profile, the long-memory and phone-chat protocol (T-QLT-09 and T-QLT-10, not yet run) | Tune templates and examples. A profile that still fails leaves the catalog |
| R-19 | Image consistency disappoints | High | Low | Structured identity identical for every text profile, wardrobe, age bands, locks, honest documentation | img2img variations first after 1.0, then the other prepared extensions |
| R-20 | Angular or dependency versions move on | High | Low | Lock files. Angular 22 is active until 2027-06 | Upgrade in a dedicated change after 1.0 |
| R-21 | A custom model file is hostile or broken | Low | High | Only `.gguf` and `.safetensors`, folder checks, isolated runtimes, **non verificato** label ([Model files](security.md#model-files)) | Remove the registration and the file. Rebuild the runtime container |
| R-22 | A profile change leaves stale token counts or cache | Medium | Low | `tokenizer_id` per profile, full prompt reprocessed once | Counts are recomputed on demand |
| R-23 | The Italian gender and address-form checks fire on correct text, such as reported speech, and cost a needless regeneration | Medium | Low | Closed pattern lists, quotations skipped, V12 and V13 only recorded, one corrective generation at most | Add the case to the fixed texts of T-CON-08 and narrow the pattern |
| R-24 | The scene schema and the vocabulary are too narrow for some requests, so images ignore part of a request | Medium | Low | Free tags for location, objects and outfit, `extra` tags on the card, the fallback scene | Add vocabulary entries in a new file version. Record the request type in the verification note |
| R-25 | On Windows the NVIDIA driver puts what does not fit in VRAM into shared system memory instead of failing, so an oversized text load never ends in `LLM_LOAD_FAILED` and the launch level is never lowered. CUDA in the text runtime also reported memory another container held as free | Known: measured twice on 2026-11-26 in GPU.7 ([evidence](verification/2026-11-26-gpu-resilience.md)) | Medium | The orchestrator's VRAM hold before a load (T-GPU-09), the preferred VRAM warning | GPU.7b: the owner sets the driver's "CUDA - Sysmem Fallback Policy" or redefines T-GPU-10 for Windows |
| R-26 | A model download fills the disk of Docker, and the database, which is on the same disk, cannot write | Low | High | The app keeps 1 GiB free and the tool checks the space before the first byte ([Downloads from the app](operations.md#downloads-from-the-app)). The disk of Docker can still grow past what the Windows drive has left, so setup and start check the drive | Cancel the download, which deletes its unfinished files, or remove a model with `scripts\lyrveil.cmd models -Remove` |
| R-27 | Somebody gives the editor the photo of a real person to make a character that looks like them | Medium | High | Only words pass, never the pixels or the shape of the face; a closed list of words; nothing kept; a notice where the picture is chosen ([ADR 0116](decisions/0116-the-look-of-a-character-from-a-picture.md)) | No code recognises such a photo. Take words out of the list, or take the function away |
