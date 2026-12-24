# ADR 0111: Accept the licenses of numpy and sherpa_onnx in the speech service

Status: accepted (2026-12-24, approved by the owner). Supersedes: none. Refines the production table of
[Licensing](../licensing.md#policy), as [ADR 0044](0044-accept-certifi-pillow-and-tslib-licenses.md) does.

## Context
- The speech service of [ADR 0092](0092-voice-messages-with-two-local-speech-models.md) runs on `numpy` and
  `sherpa_onnx`. The notices generator refuses both, because their license strings are not in the policy table.
- `numpy` 2.5.5 declares `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`.
- `sherpa_onnx` 2.0.4 declares `Apache licensed, as found in the LICENSE file`, which is no license name. That file is
  the text of the Apache License 2.0.

## Decision
- Both are accepted. BSD-3-Clause, MIT, Zlib and Apache-2.0 are in the table. 0BSD and CC0-1.0 ask for nothing.
- The acceptance is two exact `package` + `license` pairs in `scripts/notices/policy.json`.

## Alternatives
- **Other packages.** `numpy` carries the samples and `sherpa_onnx` runs the voice model. Without them no character speaks.
- **0BSD and CC0-1.0 in the general table.** It would also admit future packages without a review.

## Consequences
- A new version that changes its license string fails the check until it is reviewed again.
- The libraries inside the `numpy` package keep their own terms, listed in [Licensing](../licensing.md).
