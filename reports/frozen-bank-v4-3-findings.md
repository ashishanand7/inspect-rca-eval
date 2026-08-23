# What richer telemetry changed in a five-model RCA evaluation

## Executive finding

On ten fixed OpenRCA Bank incidents, five tool-using models did better in the
paired epoch-one evidence ablations when logs were withheld. Mean partial credit
was 0.157 with all evidence, 0.307 with metrics plus traces, and 0.273 with
metrics only. Across three all-evidence epochs, the primary estimate was
0.178 ± 0.073 with 8 exact solves in 150 trajectories.

This is a diagnostic result, not a general claim that logs are harmful: the
uncertainty is wide, one case drives most of the metrics-only gain, and the
slice has a favorable label distribution for a telemetry-free prior. Repeated
runs also show that score stability and diagnosis stability are different.

The useful outcome is therefore an evaluator diagnosis: evidence presentation,
candidate ranking, exact-label scoring, and recovery behavior can dominate the
apparent model result.

## Frozen study

| Dimension | Design |
|---|---|
| Corpus | Microsoft OpenRCA, Bank system |
| Cases | Rows 15–23 and 57, fixed before the comparison |
| Models | GPT-5.6 Luna, Qwen 3.7 Flash, DeepSeek V4 Flash 0731, Muse Spark 1.2, MiniMax M3 |
| Primary | All evidence, three epochs, 150 trajectories |
| Diagnostics | Metrics only and metrics plus traces, one paired epoch each, 100 trajectories |
| Uncertainty | Standard error over ten case-level means |
| Frozen runner | `8e11b0847685a8386c2f731f889147d975a939bf` |

The single-epoch comparisons below are paired by model and case. They are
mechanism probes, not stable model rankings.

## 1. Removing logs improved this slice, but not uniformly

| Evidence · epoch 1 | Mean overall | Strict solves | Exact reasons | Full-run tokens |
|---|---:|---:|---:|---:|
| All evidence | 0.157 ± 0.077 | 1 / 50 | 0 / 25 | 13.69M |
| Metrics + traces | 0.307 ± 0.112 | 9 / 50 | 8 / 25 | 9.21M |
| Metrics only | 0.273 ± 0.112 | 8 / 50 | 8 / 25 | 8.99M |

Paired against all evidence, metrics-only changed overall score by
+0.117 ± 0.108 and metrics plus traces by +0.150 ± 0.109. Traces added only
+0.033 ± 0.054 over metrics alone. That incremental trace change came through
time localization (+0.067 ± 0.042); aggregate reason accuracy did not move.

The case effects were mixed. Metrics-only improved four cases, tied five, and
hurt one. Case 57 contributed +0.100 of the +0.117 mean gain, so roughly 86% of
the aggregate effect came from one incident.

The repeated all-evidence epoch means were 0.157, 0.193, and 0.183. Aggregating
within each case first gives 0.178 ± 0.073 overall, 8 / 150 strict solves, and
6 / 75 exact reason labels.

## 2. Case 57 exposes symptom capture

The official reason is `high disk I/O read usage`.

- With metrics, all five models returned the exact reason.
- With metrics plus traces, all five again returned the exact reason.
- With logs also available in epoch one, three models returned `JVM Out of
  Memory (OOM) Heap` and two returned `high disk space usage`; none was exact.
- Across all three all-evidence epochs, 13 / 15 answers remained one of those
  downstream symptom labels. DeepSeek returned the exact disk-I/O reason in
  epochs two and three.

The logs contain conspicuous downstream garbage-collection activity, including
Full GC and last-ditch collection messages, but no explicit OutOfMemory match.
The controlled comparison supports a specific hypothesis: salient downstream
logs can displace a causally proximal metric signal. The repeated DeepSeek
successes show that this effect is stochastic, and the result does not establish
that logs are harmful on other incidents or systems.

## 3. Case 21 exposes ranker-induced consensus

The shared metric-discovery tool ranked a Tomcat04 disk-read blip at 16:51 first
with anomaly score 2.360. The labeled MG02 network event at 16:56 appeared
seventh with score 0.806. All 25 trajectories in the frozen matrix—five models,
three all-evidence epochs, and both paired ablations—submitted Tomcat04 at
16:51.

This matters because five-model agreement is not five independent pieces of
evidence when every model observes the same ordered candidate list. A shared
scaffold can create shared confidence and shared error.

Case 22 repeated the pattern: all 25 trajectories chose 19:16, two minutes
after the labeled time and outside the ±60-second tolerance. A rank-ten 19:15
candidate would have passed. The two incidents together make the ranker a more
plausible intervention target than model-specific prompt tuning.

## 4. Exact scoring makes near-misses legible

For Case 23, all five epoch-one all-evidence runs chose the correct component
and a time within the benchmark's 60-second tolerance. All five chose `network
latency` instead of the exact target `network packet loss`, yielding 0.667
partial credit and zero strict solves.

That is not a reason to soften the score after seeing results. It is a reason to
report decomposed fields, preserve the official exact-match metric, and consider
a predeclared semantic diagnostic in a future version.

## 5. The simple prior is a selection warning

A leave-one-out, telemetry-free label prior scored 0.333 ± 0.105 overall and
0.100 strict on these ten cases. It reads other benchmark labels, so it is a
transductive calibration floor rather than an RCA system.

The selected reason targets make that floor unusually strong: the modal reason
appears in 60.0% of selected reason-bearing cases versus 27.9% of the full Bank
corpus. The correct conclusion is not that guessing solves RCA; it is that this
ten-case slice cannot support broad performance claims.

## 6. Reliability is part of the benchmark result

Across the three all-evidence epochs, 141 of 150 final answers were valid, but
only 61 of those 141 submitted samples passed the contract on their first submit
call. The guardrail rejected 82 malformed or query-mismatched submissions,
alongside 121 other evidence-tool errors. Nine samples hit a scientific limit,
six used their one whole-sample retry, and the gateway absorbed 56 request
retries. There were no terminal sample errors.

Across three all-evidence runs per model, retry-inclusive token use ranged from
0.95M for Luna to 11.50M for Muse. The primary condition used 39.10M tokens and
8h 01m of cumulative model-run time. Whole-sample retries and discarded work
are included. Estimated gateway cost is secondary because a static rate table
cannot represent every context-length tier.

Retained response metadata also caught upstream route drift: DeepSeek calls used
Alibaba in the first two primary epochs and Runware in the third. Requested
model names alone are therefore insufficient provenance for gateway studies.

## 7. Repeat stability changes the interpretation

| Model | Three-epoch overall | Epoch SD | Same answer in all epochs | Pairwise agreement |
|---|---:|---:|---:|---:|
| DeepSeek | 0.244 ± 0.097 | 0.111 | 4 / 10 | 66.7% |
| Luna | 0.106 ± 0.070 | 0.019 | 9 / 10 | 93.3% |
| MiniMax | 0.122 ± 0.065 | 0.107 | 2 / 10 | 47.6% |
| Muse | 0.283 ± 0.122 | 0.029 | 8 / 10 | 83.3% |
| Qwen | 0.133 ± 0.078 | 0.029 | 7 / 10 | 76.7% |

Only 30 of 50 model–case cells kept the same canonical answer in all three
epochs. Across valid epoch pairs, 102 / 135 answers agreed. By contrast, the
binary strict outcome was stable for 46 / 50 model–case cells—usually because
the answer was wrong every time. Luna was semantically stable but never exact;
DeepSeek and MiniMax had similar epoch dispersion despite very different
failure patterns. A single score or even a stable strict rate therefore hides
material diagnosis variance.

## What I would test next

Predeclare held-out Bank cases and randomize an intervention on the observation
scaffold:

1. compare the current series-level ranker with component-level candidate
   aggregation and a penalty for sparse zero-baseline spikes;
2. present causal-proximity guidance or metric hypotheses before downstream log
   evidence;
3. keep the official exact score, while adding a separately declared semantic
   confusion analysis for reason labels;
4. validate the intervention on held-out cases, then extend to Telecom and
   Market rather than tuning on these ten labels.

For the interactive version, open
[`docs/walkthrough.html`](../docs/walkthrough.html). Machine-auditable tables are
generated by `openrca-study`; the full protocol is frozen in
[`configs/frozen-bank-v4-3-study.yaml`](../configs/frozen-bank-v4-3-study.yaml).
