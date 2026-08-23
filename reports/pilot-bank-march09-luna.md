# Real OpenRCA Bank pilot — 2026-08-15

> **Superseded development run.** This report used an early 4,096-token
> generation ceiling and a 20k-token sample cap during harness bring-up. It is
> retained as engineering history, but it is excluded from the paid frozen
> study and from every model-performance claim in the current project.

## Status and scope

This is a real-corpus pilot on ten fixed Bank cases from OpenRCA, not a
synthetic-fixture result. It compares one model and one epoch across three
evidence conditions. The result is useful for debugging the evaluation and
forming hypotheses; it is too small and too stochastic to establish a stable
model ranking.

All three final runs completed successfully: 30 samples, zero sample errors,
zero sample-limit events, and USD 0.05247 total recorded cost.

## Frozen configuration

| Item | Value |
|---|---|
| Model | `openrouter/openai/gpt-5.6-luna` |
| Route | OpenRouter, Azure only, fallback disabled |
| Reasoning | medium |
| Output preauthorization | 4,096 tokens per generation |
| Samples | `Bank:0015`–`Bank:0023`, plus `Bank:0057` |
| Epochs | 1 |
| Evidence conditions | `metrics`, `metrics-traces`, `all` |
| Sample concurrency | 2 |
| Per-sample limits | 24 messages; 20k tokens; 300 s; USD 1.00 |
| Dataset fingerprint | `25e1c09cb948b8e54f8e2f880e7f961bdfab11866864cf4223368d752a9b55c6` |
| Implementation | `29303f1346d71b5ee219b8c7bb8b4a7a166065bf` |
| Prompt | `rca-agent-v3` |
| Scorer | `openrca-compatible-v2` |
| Inspect AI | `0.3.258` |

The logs record the same model, source rows, dataset fingerprint, prompt,
scorer, lockfile, and implementation revision for every condition. Evidence
access is the only declared task difference. Sampling was not seeded, so
condition deltas include model variance.

## Result

Mean ± standard error for overall is calculated across the ten samples. Field
means include only cases that requested that field.

| Evidence | Overall | Strict | Format | Time | Component | Reason | Mean tokens | Mean seconds | Total cost |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Metrics | 0.167 ± 0.086 | 0.000 | 0.700 | 0.333 | 0.333 | 0.000 | 5,743 | 38.30 | $0.01521 |
| Metrics + traces | 0.167 ± 0.086 | 0.000 | 0.700 | 0.333 | 0.333 | 0.000 | 8,834 | 74.35 | $0.01750 |
| All evidence | 0.167 ± 0.086 | 0.000 | 0.700 | 0.167 | 0.500 | 0.000 | 10,300 | 74.95 | $0.01976 |

Metrics and metrics+traces produced identical scored outcomes on every case in
this epoch. Adding logs changed two case outcomes in opposite directions, so
the aggregate remained unchanged. All evidence improved component accuracy in
this small sample while reducing time accuracy; it did not improve overall or
strict accuracy.

Relative to all evidence, metrics-only used 44.2% fewer tokens, 48.9% less
sample time, and 23.0% less cost. This is evidence that the richer tool context
was not cost-effective in this pilot—not proof that traces or logs are generally
unhelpful.

## All-evidence case audit

| Sample | Requested fields | Overall | Format | Audit finding |
|---|---|---:|---:|---|
| `Bank:0015` | time, reason | 0.000 | 0 | Extra unrequested component; time was within 60 s, reason was wrong |
| `Bank:0016` | time | 0.000 | 1 | Predicted time was 12 minutes early |
| `Bank:0017` | component, reason | 0.000 | 0 | Extra unrequested time; component and reason were wrong |
| `Bank:0018` | component, reason | 0.500 | 1 | Component correct; reason wrong |
| `Bank:0019` | component | 0.000 | 1 | Component wrong |
| `Bank:0020` | time, component | 0.500 | 1 | Component correct; time was 7 minutes early |
| `Bank:0021` | time, component | 0.000 | 1 | Component wrong; time was 5 minutes early |
| `Bank:0022` | time | 0.000 | 1 | Predicted time was 2 minutes late, outside the ±60 s tolerance |
| `Bank:0023` | time, component, reason | 0.667 | 1 | Time and component correct; reason wrong |
| `Bank:0057` | reason | 0.000 | 0 | Extra unrequested time/component; verbose reason missed exact label |

All ten submissions were syntactically valid JSON. The three `format_valid=0`
scores came from extra fields, because the evaluator deliberately requires the
field set to match the query exactly.

## What the trace audit showed

- The all-evidence run made 58 bounded tool calls: 10 ranked metric queries, 20
  metric summaries, 9 trace queries, 9 log queries, and 10 submissions.
- Every sample obeyed the investigation budget: one ranked query, at most two
  summaries, at most one targeted trace call, and at most one targeted log call.
- The largest ranked-metric result was 3,000 characters and 10 rows; trace and
  log results never exceeded 5 rows.
- No tool result exposed `query.csv`, `record.csv`, `scoring_points`, or the
  private `root_causes` structure.
- There were no tool errors, sample errors, retries recorded as final samples,
  or token/time/cost limit events.

## Useful failure-mode insights

### Peak time is not onset time

For all six all-evidence cases that requested time, the submitted timestamp was
copied exactly from a `largest_deviation.time` returned by `summarize_metric`.
Only two of those six timestamps were within ±60 seconds of the benchmark
onset; one then lost credit because of an extra output field. The tool currently
surfaces a peak, so the agent predictably treats a peak as a cause onset.

### Ranking depth changes localization

Among the six cases that requested a component, the target component's best
metric-series rank was 1, 1, 2, 4, 7, and outside the top 20. The agent was 3/3
when the target appeared in the first two ranks and 0/3 otherwise. This tiny
slice suggests the search policy and context budget are part of the benchmark,
not neutral infrastructure.

### Exact reason labels are the dominant semantic miss

Reason accuracy was 0/5 in every evidence condition. The model produced verbose
incident descriptions rather than the benchmark's canonical reason strings.
More modalities did not solve that output-vocabulary mismatch.

### Protocol and semantic failure should remain separate

Three answers per condition failed the exact-field contract even though the JSON
was syntactically valid. Reporting only strict accuracy would hide the
difference between an extra-field protocol failure, a wrong component, a peak
time error, and a canonical-label mismatch.

## Engineering iterations excluded from the result

Readiness runs were retained locally but excluded from the table:

1. The first real attempt exposed 12–16k-character trace/log results and hit the
   20k sample token cap before submission.
2. Bounded results plus a canary exposed repeated evidence calls; prompt v3
   constrained the turn budget and reduced the canary to 10,246 tokens.
3. The first mixed-task batch exposed an Inspect aggregation crash because
   different task types emitted different score keys. Scorer v2 records
   unrequested fields as `NaN`, and a mixed-task integration test now covers it.

These are harness findings, not failed model samples in the final comparison.

## Next credible experiment

Before expanding systems or claiming an evidence hierarchy:

1. Add onset-oriented metric features such as first sustained threshold crossing
   instead of exposing only the largest deviation time.
2. Separate JSON syntax validity from exact-field validity in the score report.
3. Run at least three declared epochs to estimate model variance.
4. Predeclare a held-out case set before changing the search prompt again; this
   ten-case pilot has now influenced harness design.
5. Only then repeat the evidence ablation and add a second model or baseline.

Raw Inspect logs stay under git-ignored `logs/`; this report contains no raw
telemetry, private targets, prompts, or API credentials.
