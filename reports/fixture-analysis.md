# Fixture analysis — 2026-08-14

## Scope

This analysis describes the three bundled **synthetic contract fixtures**. It
helps explain the benchmark mechanics and confirms that each case contains a
coherent multi-modal evidence trail. It is not an OpenRCA model result, a
production incident study, or evidence that the agent discovered these causes
without scripted smoke-test outputs.

For each primary metric:

- the pre-window baseline is the arithmetic mean of observations strictly
  before the declared incident window;
- the incident mean includes both endpoints of the declared window;
- the peak multiplier is `incident peak / pre-window baseline mean`;
- downstream ratios compare the last representative healthy reading with the
  first reading at the injected fault onset.

These are descriptive ratios over tiny fixtures, not inferential statistics.

## Cross-case results

| Fixture | Primary signal | Baseline mean | Incident peak | Peak / baseline | Downstream latency at onset | Trace duration at onset |
|---|---|---:|---:|---:|---:|---:|
| Bank | Redis02 memory used | 45.33% | 98% | 2.16× | app MRT: 38 → 940 ms (24.74×) | Redis span: 18 → 941 ms (52.28×) |
| Market | adservice-1 receive latency | 8.67 ms | 522 ms | 60.23× | service MRT: 31 → 574 ms (18.52×) | adservice span: 21 → 664 ms (31.62×) |
| Telecom | db_003 active connections | 29.50 | 100 | 3.39× | service latency: 42 → 1,208 ms (28.76×) | DB span: 23 → 1,200 ms (52.17×) |

Additional impact signals:

- Bank request error rate rises from `0.01` to `0.29` at the injected onset.
- Market request error rate rises from `0.01` to `0.24`, while frontend spans
  expand from 44 ms to 713 ms after the adservice slowdown.
- Telecom success rate falls from `0.994` to `0.539`, a 45.5 percentage-point
  drop, alongside failed database traces.

## Useful insights

### 1. The fixtures test localization, not just anomaly detection

Every case contains a large visible symptom, but the downstream service is not
always the root component. In Market, frontend latency grows to 713 ms while the
earlier and more specific anomaly is on `adservice-1`. In Telecom,
`service_007` becomes slow while `db_003` saturates. A useful agent must connect
propagation evidence back to the originating component.

### 2. Independent modalities make the diagnosis auditable

Each injected cause has at least two corroborating sources. Metrics identify the
component and onset; traces show downstream propagation; logs provide semantic
support where that source exists. Telecom intentionally has no log directory,
so the full tool path also proves that a missing evidence modality is handled
without crashing.

### 3. Raw anomaly magnitude is not a comparable difficulty measure

The primary peak ranges from 2.16× baseline in Bank to 60.23× in Market, yet all
three cases require the same structured output fields. Benchmark reporting
should therefore slice by system and task rather than treating one aggregate
score as a complete explanation.

### 4. The downstream symptom can amplify a moderate root signal

Bank memory reaches 2.16× its pre-window baseline, while the associated Redis
span grows 52.28×. Telecom connections reach 3.39× baseline while its DB span
grows 52.17×. This is why a metrics-only ablation is useful but insufficient as
the sole benchmark condition.

### 5. Evaluation failures are separable from RCA failures

The scorer records JSON format validity, predicted-cause count, per-field
correctness, partial overall score, and strict correctness. A malformed answer
can therefore be distinguished from a well-formed but semantically wrong root
cause—an important distinction when debugging models or provider integrations.

## Safe claims to share

- “I built a packaged Inspect evaluation that adapts OpenRCA into a bounded,
  auditable ReAct workflow across three telemetry schemas.”
- “The harness keeps private targets on the scorer path and exposes only
  benchmark-selected telemetry through five typed, read-only tools.”
- “The deterministic smoke test exercises every tool and the scorer for all
  three fixtures; 23 tests, strict typing, lint, and isolated wheel installation
  pass.”
- “The scorer preserves exact component/reason matching, a ±60-second time
  tolerance, cause-count equality, and best-permutation matching.”
- “I deliberately report synthetic fixture analysis as contract evidence, not
  as model performance.”

## Claims that remain premature

- Any accuracy claim on the real OpenRCA corpus.
- Superiority over RCA-agent, direct prompting, or another model.
- Production incident-response effectiveness.
- Full-corpus cost, latency, or recovery reliability.

Those require the predeclared real-data pilot in the benchmark card.
