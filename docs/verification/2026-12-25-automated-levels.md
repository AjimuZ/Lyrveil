# Automated levels of P21 to P28 on GitHub, 2026-12-25

Status: recorded 2026-12-25. The `lint`, `unit`, `integration` and `e2e` levels passed on the hosted runners of GitHub
for the code of P21 to P28 at commit `1ab91c4` ([run 181](https://github.com/AjimuZ/Lyrveil/actions/runs/51844253787)).
The models are stand-ins there. No real model, no graphics card, no phone and no Windows computer of a user took part.

## What ran

The [workflow](../testing.md#continuous-integration) runs on every push. Each job does what the local level does:

| Job | Level | Result |
| --- | --- | --- |
| Documentation checks, PowerShell lint and script tests, on Windows | `lint`, `unit` | Passed |
| Python backend, orchestrator and speech: `ruff`, `mypy --strict`, unit and integration tests | `lint`, `unit`, `integration` | Passed |
| Frontend lint, strict build and unit tests | `lint`, `unit` | Passed |
| End-to-end tests with fakes, Playwright on Chromium, no second try | `e2e` | Passed |
| Image frontend, backend, orchestrator and speech: the production images build | Part of `docker` | Passed |
| gitleaks, Mermaid diagrams | None | Passed |

A green run shows no counts to a reader without a GitHub account, so these come from the code at that commit: 1,077 unit
and 843 integration test functions of the backend, 169 and 20 of the orchestrator, 76 and 13 of the speech service, 830
frontend unit tests, 114 end-to-end tests and 417 tests of the scripts. A run counts more of them, because one function
can hold several cases. The last run that named them had 1,130 backend integration tests, of which two failed (commit
`72dd3a1`); both were repaired in the next commits, and the five runs after them, 177 to 181, are green. No Python test
was skipped: the two that need Linux run there. The five cases of T-GPU-10 belong to the `gpu` level.

The tests of the catalog that ran here for the first time: T-CHR-16 to T-CHR-21, T-CON-12 to T-CON-15, T-GRP-01 to
T-GRP-12, T-IMG-20 to T-IMG-26, T-LOR-09, T-MEM-24 to T-MEM-34, T-MOD-06 to T-MOD-08, T-MOD-10, T-MSG-14 to T-MSG-22,
T-PSN-07, T-SCH-08, T-SCH-09 and T-VOC-04 to T-VOC-13. T-VOC-02 ran without a model. Of T-DCK-15, T-MOD-09, T-VOC-01 and
T-VOC-03 only the part outside the `docker` level ran. What P22.1 added to T-SEC-06 is in the `docker` level, so it has
not run.

## What failed first

The code had been written where nothing could run. The first run of it (157, commit `8ba2feb`) failed in `lint`, `unit`
and `e2e`: the jobs of the scripts, the backend and the orchestrator stopped at `lint`, so their tests did not start.
The first green run was 161, one hour later. Most failures were tests that did not follow a later change. These were
defects of the product, found here and repaired:

| Defect | Repaired in |
| --- | --- |
| The backend did not start: the modules of the voice messages imported each other in a circle | `2aefc3b` |
| On a folder that passes no access on, Windows added entries of its own to `.env`, so others could read it | `07b5c85` |
| What the user asks not to talk about entered the short profile as a fact of work or of home | `9e1187d` |
| The line of a model download was outside every landmark, so a screen reader skipped it | `aef2697` |
| A dialog opened again right after it closed was closed by the late event of the first time | `50bdfca` |
| Two jobs queued in the same millisecond could swap | `605eb0a` |
| After a reload every message of a group looked written by the first character | `5b6ba15` |

One failure was never explained: in run 170 the lint case of `TestCommand.Tests.ps1` ended with "A parameter cannot be
found that matches parameter name 'Function'". It did not come back.

## Not run

- The `docker` level: T-DCK-01 to T-DCK-15 with the real Compose project, and the `docker` part of the tests above. It
  needs Windows with Linux containers.
- The `gpu` and `quality` levels, so nothing here says how a real model writes, remembers, draws or speaks.
- The app on the owner's computer, and a real phone.

[Checks still to run](../pending-checks.md) lists them all.
