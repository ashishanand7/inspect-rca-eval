# Benchmark card

## Summary

`openrca_rca` evaluates whether a tool-using language-model agent can identify
one or more software root causes from incident telemetry. It adapts the public
OpenRCA task to Inspect AI while narrowing the model's access to auditable,
read-only queries.

- Version: `0.1.0`
- Prompt: `rca-agent-v4.3-official-catalog`
- Scorer: `openrca-compatible-v2`
- Upstream source: `microsoft/OpenRCA@c1bd4af7f635171a1c31cdd567c07d698dff6abc`

## Intended use

Use this evaluation to compare tool-capable models or agent configurations on
the same OpenRCA cases, inspect how evidence sources affect results, and test
evaluation-infrastructure behavior under realistic multi-step workloads.

Do not use it as a measure of general software-engineering ability, production
on-call readiness, causal understanding outside the supplied telemetry, or
performance on organizations whose systems differ materially from OpenRCA.

## Unit of evaluation

One sample is one natural-language incident query, an incident window, a known
failure count, a telemetry directory for one system/day, and private requested
root-cause fields. Stable sample IDs are `{system}:{zero-padded-row}` for the real
corpus and `fixture:{case}` for contract fixtures.

The agent receives the query and tool descriptions. It does not receive the
target, scoring points, `query.csv`, `record.csv`, or a caller-selected path.

## Data modes

### `openrca`

The scientific target. The adapter aligns `query.csv` and `record.csv`; only the
record timestamp is used to select `telemetry/YYYY_MM_DD`. Targets are parsed
from official scoring points and remain in Inspect's scorer boundary.

The project does not redistribute OpenRCA telemetry. Users must obtain it from
the upstream project, preserve its directory structure, and confirm applicable
data terms before redistribution.

### `fixture`

Three synthetic cases exercise Bank-, Market-, and Telecom-shaped schemas.
Their labels and telemetry are visible in this repository. They exist for
contract, regression, and CI testing only. A fixture score is not a scientific
result and must never be compared with an OpenRCA paper result.

## Agent and tools

The task uses Inspect's built-in ReAct agent. A typed submission tool rejects a
malformed or query-mismatched field set before scoring, allowing the same
trajectory to correct its output. Reports therefore distinguish first-submit
contract compliance from final format validity. Five telemetry tools are
available in the full condition:

| Tool | Purpose | Bound |
|---|---|---|
| `list_components` | Inventory identifiers and source files | 500 metric components |
| `list_metric_series` | Inventory or window-ranked component/KPI pairs | 20 rows by default; max 100 per page; top 10 change candidates |
| `summarize_metric` | Outside-window baseline plus incident-window statistics | Aggregate only |
| `query_traces` | Normalize targeted trace spans | 5 rows by default; hard max 50 |
| `search_logs` | Filter targeted log text | 5 rows by default; hard max 50 |

Trace and log calls require a component or a specific trace/text filter. When a
response reaches its row limit, the reported match count is explicitly marked
as a lower bound rather than scanning the rest of a multi-gigabyte file merely
to compute an exact count.

`evidence=metrics`, `metrics-traces`, and `all` enable controlled source
ablations. No condition provides shell, Python, network, or arbitrary path
access.

Default per-sample limits are 120 messages, 1,000,000 total tokens, 900 seconds,
and USD 1.00. Provider configs cap each generated response separately. Runs
using models without registered price data must provide cost data or explicitly
disable the cost limit; do not silently remove it from paid runs.

## Scoring

The parser requires a non-empty numbered JSON object with contiguous keys
starting at `"1"`. Every root-cause object must contain exactly the fields asked
for in that query.

The scorer mirrors upstream matching:

- component and reason: exact string equality;
- occurrence time: absolute difference no greater than 60 seconds;
- number of predicted causes: must equal the expected number;
- multiple causes: select the prediction permutation with the most matched
  criteria.

Reported values are `overall` partial credit, `strict`, `format_valid`,
`count_match`, and the requested per-field values. Mean and standard error are
computed by Inspect for every value. Unrequested field dimensions are recorded
as unscored (`NaN`) so mixed OpenRCA task types aggregate without treating an
absent criterion as incorrect.

The implementation intentionally makes JSON validity stricter than upstream's
regular-expression extraction. Consequently, malformed JSON that upstream
might partially extract receives zero here. Valid OpenRCA-format answers have
parity tests against an independent transcription of the upstream scorer.

## Validity risks

- The benchmark localizes injected failures in four fixed software systems; it
  may reward familiarity with their names and telemetry patterns.
- Exact reason strings can under-credit semantically equivalent diagnoses.
- A ±60-second label is a practical tolerance, not proof that the model inferred
  causal onset.
- Outside-window percentile baselines can be sparse or unavailable. The metric
  summarizer falls back to the full series only when no outside-window reference
  exists, which can be distorted by a long incident.
- Tool normalization necessarily drops source-specific columns. Raw-source
  parity should be spot-checked during pilots.
- CSV files are streamed but rescanned across calls; full-corpus latency and the
  need for a content-addressed index remain to be measured in the pilot.
- Public labels and telemetry create contamination risk for pretrained models.
  Report model version/date and treat unusually strong results cautiously.
- A tool call trace shows what the model accessed, not that its stated reasoning
  faithfully caused its answer.
- Inspect AI 0.3.258's Responses adapter does not forward Vercel's
  `providerOptions` extension. Requested routing policy is therefore not treated
  as enforced; reports read the gateway's recorded final provider instead.
- The static model-cost table cannot express gateway context-length tiers. Use
  full-run token counts as the primary resource measure and label cost as an
  estimate.

## Leakage and security checks

Before every release:

1. Assert targets and scoring points are absent from sample metadata and tool
   outputs.
2. Confirm every tool constructs paths from sample-local context, never model
   arguments.
3. Review a random sample of logs for filenames, unexpected fields, and hidden
   label text.
4. Keep fixture and real-corpus summaries separate by `source_kind`.
5. Publish tool descriptions if submitting to OpenRCA, consistent with its
   evaluation guidance.

## Run protocol

For each reported configuration:

1. Validate the corpus and record its fingerprint.
2. Freeze package lock, git revision, task/prompt/scorer versions, model ID, all
   task arguments, and generation configuration.
3. Predeclare sample IDs, evidence condition, retry policy, and number of epochs.
4. Run a 10-case pilot with at most two concurrent samples.
5. Manually audit every pilot trace, parsing failure, and zero score.
6. If the pilot passes, run the frozen configuration over the declared corpus.
7. Report overall and strict scores with case-clustered standard errors, plus
   system/task slices, format/count failure rates, sample errors, retries, full
   run tokens, estimated cost, and latency.
8. Preserve Inspect logs and generate a label-free report with
   `openrca-report`.
9. For multi-model or repeated studies, run `openrca-study` over the completed
   logs. Require matching frozen provenance, pair ablations by epoch/model/case,
   cluster uncertainty by case, and report semantic answer stability separately
   from score stability.

For stochastic configurations, use at least three declared epochs and an
explicit reducer. Never rerun only low-scoring samples without reporting the
selection rule.

The paid Bank study's predeclared matrix, limits, fingerprints, estimands, and
exclusions are recorded in
[`configs/frozen-bank-v4-3-study.yaml`](../configs/frozen-bank-v4-3-study.yaml).

## Pilot gates and stopping rules

Do not expand beyond ten samples if any of these occurs:

- label or scoring-point leakage;
- a scorer disagreement on a valid answer;
- silent schema drops for a source used by the agent;
- an unbounded tool response;
- more than 10% sample errors after the declared retry policy;
- estimated full-run cost exceeds the predeclared budget.

Do not publish comparative results until all configurations use identical
sample IDs, data fingerprint, evidence access, limits, and retry policy.

## Current status

The fixture validator, 40-test unit/integration suite, strict typing/lint, task
discovery, and three-sample deterministic Inspect run pass. The frozen real
Bank study completed 25 model runs and retained all 250 samples with zero
terminal sample errors. The three-epoch all-evidence primary is
0.178 ± 0.073 overall with 8 / 150 strict solves and 141 / 150 valid outputs.

The paired epoch-one diagnostics scored 0.157 for all evidence, 0.273 for
metrics only, and 0.307 for metrics plus traces. These are mechanism probes,
not a stable evidence ranking: only 30 / 50 model–case cells kept the same
canonical diagnosis across all three primary epochs. Twelve samples hit a
declared scientific limit and eight used a whole-sample retry; no run was
credit-limited. Held-out intervention testing, cross-system validation, human
baselines, and inter-rater checks remain future work.
