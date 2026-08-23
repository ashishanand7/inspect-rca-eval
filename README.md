# inspect-rca-eval

A reproducible [Inspect AI](https://inspect.aisi.org.uk/) evaluation for
telemetry-grounded root-cause analysis, adapted from Microsoft's
[OpenRCA](https://github.com/microsoft/OpenRCA) benchmark.

The project answers a concrete evaluator-engineering question: can an agent
locate a software failure from metrics, traces, and logs while the harness keeps
labels private, constrains data access, scores deterministically, and records
enough provenance to reproduce the run?

**New here?** Open the
[live interactive walkthrough](https://ashishanand7.github.io/inspect-rca-eval/walkthrough.html)
for the six-minute version: study finding, evidence ablation, reliability audit,
architecture tour, scorer simulator, and interview-ready talking points. The
frozen protocol is in
[`configs/frozen-bank-v4-3-study.yaml`](configs/frozen-bank-v4-3-study.yaml).
For a plain-language, end-to-end treatment, read the
[`complete project explainer`](docs/project-explainer.md).

## What is implemented

- A registered Inspect task using the built-in ReAct agent, native run limits,
  retry-compatible logs, and `eval-set` support.
- An OpenRCA adapter with stable sample IDs. `record.csv` is used only to find
  the telemetry date; root-cause labels never enter agent-visible metadata.
- Five bounded, read-only tools that normalize Bank, Market, and Telecom CSV
  schemas without giving the model a shell or arbitrary file paths.
- A deterministic scorer that preserves OpenRCA's exact component/reason
  matching, ±60-second time tolerance, cause-count requirement, and best
  permutation for multi-cause incidents.
- Dataset and implementation provenance in every task/sample, plus a label-free
  log summarizer for slicing results by system and task.
- A frozen-study analyzer for paired evidence effects, case-clustered
  uncertainty, repeat stability, shared wrong answers, and full retry-inclusive
  resource accounting.
- Three explicitly synthetic contract fixtures for fast local and CI checks.

```mermaid
flowchart LR
    D["OpenRCA or contract fixtures"] --> S["Inspect samples"]
    S -->|"non-label metadata"| C["sample-local case context"]
    C --> T["bounded telemetry tools"]
    T <--> A["Inspect ReAct agent"]
    A --> P["numbered JSON submission"]
    S -->|"private target"| E["deterministic scorer"]
    P --> E
    E --> L["Inspect log"]
    L --> R["slice report"]
```

The trust boundary is intentional: the model chooses components, KPIs, time
ranges, and text filters, but never a filesystem path. It cannot read
`query.csv`, `record.csv`, or a target through a tool.

## Current evidence

As of 2026-08-17, on Python 3.13.7 and Inspect AI 0.3.258:

| Check | Result |
|---|---:|
| Unit and integration tests | 40 passed |
| Deterministic Inspect smoke samples | 3/3 completed and strictly scored |
| Tool path exercised per smoke sample | inventory → series → metric → trace → log → submit |
| Static checks | Ruff clean; mypy strict clean |
| Package check | wheel installs in isolation; namespaced task resolves |
| Bundled fixture fingerprint | `2c616f0809523e41ca20aacd3625a607fc9e0e10d85b76526b283413a6f2b289` |
| Frozen real Bank study | 25 model runs; 250/250 retained samples; 0 terminal sample errors |
| Repeated all-evidence primary | 0.178 ± 0.073 overall; 8/150 strict; 141/150 valid format |
| Paired epoch-one diagnostics | all 0.157; metrics 0.273; metrics + traces 0.307 |
| Semantic repeat stability | same answer in all epochs for 30/50 model–case cells; 102/135 valid pairs agree |
| Full study resources | 57.30M retry-inclusive tokens; 11h 46m cumulative model-run time |
| Frozen revision | `e7cdd8db3d1dfaff1645d373ca07c22f146faa18` |

The smoke model is scripted to make predictable tool calls and correct
submissions. It proves task/tool/scorer integration, not model RCA ability.
Synthetic scores and the superseded 4k-output development pilot are excluded
from the frozen study. Read the concise
[`findings memo`](reports/frozen-bank-v4-3-findings.md) first, then the
machine-generated [`study analysis`](reports/frozen-bank-v4-3-analysis.md) for
the complete tables and provenance boundary.

## Quick start

Prerequisites: Python 3.11–3.13 and
[`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev --locked
uv run openrca-validate --fixtures
uv run pytest
uv run ruff check .
uv run mypy src tests
uv run inspect list tasks
```

The end-to-end smoke test makes real calls through the Inspect ReAct loop and
all five tools without contacting a paid model API:

```bash
uv run pytest tests/test_inspect_smoke.py -vv
```

To run the synthetic cases with a model, replace `provider/model-name` with a
model configured in your environment:

```bash
uv run inspect eval inspect_rca_eval/openrca_rca \
  --model provider/model-name \
  --task-config configs/fixture.yaml
```

Do not publish that score as an OpenRCA result. The fixtures are transparent,
tiny, and designed only to validate the contract.

## Run the real OpenRCA corpus

OpenRCA distributes its large telemetry corpus separately. Follow its
[download instructions](https://github.com/microsoft/OpenRCA#-quick-start),
then validate one system before spending model budget:

```bash
uv run openrca-validate /absolute/path/to/OpenRCA --system Bank --limit 10

uv run inspect eval inspect_rca_eval/openrca_rca \
  --model provider/model-name \
  -T dataset=openrca \
  -T data_root=/absolute/path/to/OpenRCA \
  -T system=Bank \
  -T sample_indices=15,16,17,18,19,20,21,22,23,57 \
  -T message_limit=120 \
  -T token_limit=1000000 \
  -T time_limit=900 \
  --log-dir logs/pilot-bank \
  --max-samples 2 \
  --max-connections 2 \
  --max-retries 3 \
  --retry-on-error=1 \
  --no-fail-on-error \
  --continue-on-fail
```

Generate a report that omits prompts, targets, and raw telemetry:

```bash
uv run openrca-report logs/pilot-bank \
  --format markdown \
  --output reports/pilot-bank.md
```

Start with ten cases, inspect failures and tool traces, then expand only after
the pilot's correctness and cost checks pass. The full protocol and stopping
rules are in the [benchmark card](docs/benchmark-card.md); interruption and
recovery checks are in the [recovery drill](docs/recovery-drill.md).

## Reviewer path

For a focused review, read these in order:

1. [`task.py`](src/inspect_rca_eval/task.py) — task boundary, ReAct agent, limits,
   provenance.
2. [`tools.py`](src/inspect_rca_eval/tools.py) and
   [`telemetry.py`](src/inspect_rca_eval/telemetry.py) — constrained access and
   schema normalization.
3. [`scorer.py`](src/inspect_rca_eval/scorer.py) — deterministic evaluation
   semantics.
4. [`test_inspect_smoke.py`](tests/test_inspect_smoke.py) — end-to-end evidence.
5. [`study.py`](src/inspect_rca_eval/study.py) — frozen multi-run analysis and
   provenance checks.
6. [`frozen-bank-v4-3-findings.md`](reports/frozen-bank-v4-3-findings.md) —
   candidate-facing interpretation and follow-up experiment.
7. [`benchmark-card.md`](docs/benchmark-card.md) — validity, limitations, and
   release criteria.

## Design decisions

The upstream RCA-agent permits model-written Python over local files. This
implementation instead exposes typed, bounded operations. The trade-off is less
exploratory freedom in exchange for a smaller leakage surface, comparable tool
traces, and predictable output volume.

Thresholds in `summarize_metric` use observations outside the incident window,
falling back to the complete series only when no outside-window reference is
available. This prevents a subtle analysis bug where the fault window becomes
its own baseline. Windowed discovery returns the top 10 change candidates and
top 20 component summaries; series pages default to 20 and allow at most 100
rows per call. Trace and log queries must be targeted, return five rows by
default, and retain a hard maximum of 50. Inspect also enforces message, token,
time, and cost limits at the task level.

OpenRCA's source revision is pinned in task metadata. `uv.lock`, the fixture
SHA-256, task version, prompt version, scorer version, model identity, and
Inspect's native log data together form the reproducibility record.

## Scope and next evidence

The next meaningful work is deliberately narrow:

1. Predeclare held-out Bank cases and randomize an intervention on candidate
   ranking or causal evidence ordering.
2. Keep the official exact scorer fixed, then test whether the intervention
   improves diagnosis without increasing tool or submission failures.
3. Extend the frozen design to Telecom and Market, and add a non-transductive
   baseline plus a small human-on-call reference.

See [the validation snapshot](reports/validation-summary.md) for what is already
verified and what remains unclaimed.

## Attribution

This repository is MIT licensed. OpenRCA is an independent Microsoft project;
its code is MIT licensed and its paper is
[OpenRCA: Can Large Language Models Locate the Root Cause of Software Failures?](https://openreview.net/forum?id=M4qNIzQYpd)
(ICLR 2025). No Microsoft or UK AI Security Institute endorsement is implied.
