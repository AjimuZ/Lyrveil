# The look from a picture on GitHub, 2026-12-26

Status: recorded 2026-12-26. The `lint`, `unit`, `integration` and `e2e` levels passed on the hosted runners of GitHub
for the code of P29.1 to P29.6, at commit `d90d131` ([run
51892724572](https://github.com/AjimuZ/Lyrveil/actions/runs/51892724572)). The model that reads a picture never ran,
there or on the computer where the code was written.

## What ran

| Tests | What took the place of the model | Result |
| --- | --- | --- |
| T-IMG-27, T-CHR-22 | Nothing: they need none | Passed, first in [run 51884454706](https://github.com/AjimuZ/Lyrveil/actions/runs/51884454706) |
| T-MOD-11, outside the `docker` level | The catalog, the command and the screen, with a stand-in for the download | Passed, first in [run 51891037799](https://github.com/AjimuZ/Lyrveil/actions/runs/51891037799) |
| T-CHR-23 | The real ONNX Runtime 1.32.0 in the image of the speech service, with a model of one node that a test writes | Passed, first in the same run |
| T-CHR-24, T-CHR-25 | Scores written by hand, and a fake service that gives the same scores for every picture | Passed |

The `e2e` job now also has Docker Compose read `compose.yaml` with all its profiles. The production images of the
backend and of the speech service were built, so ONNX Runtime loads beside the two speech engines.

## Not run

- WD SwinV2 Tagger v3 itself: which words it finds in a picture that Lyrveil drew, how often it is wrong, how long it
  takes and how much memory it needs beside the speech models. The thresholds come from the card of the model.
- The `docker` part of T-MOD-11, the download from Hugging Face, and the whole way on the owner's computer and phone.

[Checks still to run](../pending-checks.md) lists them.
