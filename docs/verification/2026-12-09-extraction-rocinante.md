# Extraction evaluation on rocinante-x-12b, 2026-12-09

Status: recorded 2026-12-09. Three full runs of T-QLT-06 ([Extraction evaluation](../consistency-engine.md#extraction-evaluation))
on `rocinante-x-12b`, one per version of the extraction prompt. The last one, with `extraction.v5`, met all four
targets. One run per version is no stable score, and the other catalog profile, `rocinante-12b-v1.1`, has not run.

## What ran

```text
scripts/lyrveil.cmd test quality Extraction rocinante-x-12b    # extraction.v3, then v4, then v5
scripts/lyrveil.cmd test unit tests/unit/test_memory_extraction.py tests/unit/test_gpu_extraction_probe.py
```

- Machine: NVIDIA GeForce RTX 4070, 12282 MiB, 728 MiB in use by other programs at the start. Pester 5.7.1 under
  Windows PowerShell 5.1. Project `lyrveil-gpu-test`, data volume `lyrveil-gpu-test-data`, `lyrveil-models` read-only.
  Every run ended with `[ok  ] quality: no container or volume of the test project is left`.
- Launch values: the catalog's level A, context 12288, batch 512, `KV_QUANT=f16`, `SMART_CACHE=0`. The job's own
  grammar, `max_length` 1200, temperature 0.3 and two attempts per window.
- The models had been downloaded again the same day, after the cleanup of 2026-11-29, and verified by SHA-256.

## Results

| Measure | `extraction.v3` | `extraction.v4` | `extraction.v5` | Target |
| --- | --- | --- | --- | --- |
| Expected items found | 3 of 43 (7.0 %) | 28 of 43 (65.1 %) | 39 of 43 (90.7 %) | At least 85 % |
| Inferences stored as `stated` | 0 of 14 | 1 of 14 (7.1 %) | 0 of 14 | At most 3 % |
| Card changes under another kind | 0 | 3 | 0 | None |
| Valid output after the repair | 40 of 40 | 40 of 40 (1 repaired) | 40 of 40 (2 repaired) | At least 98 % |
| Verdict | Failed | Failed | **Passed** | |

Results files, ignored by Git: `test-results/quality/extraction-full-20261209-211038.json` (v3),
`extraction-full-20261209-211441.json` (v4) and `extraction-full-20261209-212009.json` (v5).

### What each version changed

- **`extraction.v3`** (the delivered prompt). The model returned an empty `memories` list for 25 windows. In the other
  15 it proposed an item against `E1`, the label of the only worked example (7 `duplicate`, 7 `update`, 1
  `correction`), although those windows list no existing memory, and the job drops such an item. The rules never named
  the relation `new`.
- **`extraction.v4`**. The rules name `new` (with `target_ref` null, always when no memory exists), list every kind,
  ask for every clear fact, and say that `target_ref` is never a label of the examples. A second worked example has
  no existing memory and two new facts. 35 items came as `new`. The misses were kinds and provenance: the four
  requests to change the character's age, name or job came as `user_fact` or `user_preference` (three counted as card
  changes), the three boundaries as `user_fact` or `promise`, the character's own stories as `inferred` or `stated`
  instead of `fictional`, and some facts said in passing were skipped.
- **`extraction.v5`**. Each kind is told by its cue words, the provenance follows the kind (`fictional` for
  `character_fact` and `narrative_event`, `inferred` when only implied), a message may yield several items, and a third
  worked example shows an identity change, a boundary and a story fact. The four remaining misses are likes stored as
  `user_fact` instead of `user_preference` (w11, w25, w38) and the wife of w37.

The topics of the worked examples (a guitar band in Genoa, horror films, a beard, politics, a sword won at a tournament,
a change of employer) appear in no T-QLT-06 window, so the score is not the examples repeated.

## Checks of the change

- `scripts/lyrveil.cmd test unit tests/unit/test_memory_extraction.py tests/unit/test_gpu_extraction_probe.py`:
  37 passed. New cases check that every worked example is a valid `ExtractionResult` with the grammar's key order,
  that the examples without memories use only `new`, and that the prompt writes the user's name into the examples.
- `ruff check`, `ruff format --check` and `mypy --strict` on the changed backend files passed in the backend test
  image.
- Not run: the full `unit`, `integration`, `lint` and `e2e` levels. `tests/integration/test_memory_extraction.py`
  now expects `extraction.v5`; it has not run.

## What has not run

- `rocinante-12b-v1.1`, so P04.10's extraction half is not complete for the catalog.
- Repeated runs of `extraction.v5`, so its spread from run to run is unknown.
- The effect on a real conversation in the application, and on T-QLT-05.
