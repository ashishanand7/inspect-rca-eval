# Validation snapshot — 2026-08-17

Environment: macOS, Python 3.13.7, Inspect AI 0.3.258.

## Harness validation

| Evidence | Result |
|---|---:|
| `openrca-validate --fixtures` | 3 valid samples |
| Fixture SHA-256 | `2c616f0809523e41ca20aacd3625a607fc9e0e10d85b76526b283413a6f2b289` |
| Pytest | 40 passed |
| Ruff | clean |
| mypy strict | clean |
| Inspect task discovery | `openrca_rca` registered |
| Deterministic Inspect run | 3/3 strict; 0 sample errors |
| Report readback | 1 run; 3 samples; 3 system slices; 0 errors |
| Isolated wheel check | fixture validator passed; namespaced task resolved |

The deterministic run exercised component inventory, metric-series inventory,
metric summarization, trace query, log query, submission, and custom scoring for
every sample through Inspect's native ReAct loop. These synthetic fixtures
validate plumbing only; their scores are excluded from the real study.

## Frozen real-corpus study

| Evidence | Result |
|---|---:|
| Corpus slice | OpenRCA Bank rows 15–23 and 57 |
| Dataset SHA-256 | `25e1c09cb948b8e54f8e2f880e7f961bdfab11866864cf4223368d752a9b55c6` |
| Scientific revision | `e7cdd8db3d1dfaff1645d373ca07c22f146faa18` |
| Matrix | 5 models; 3 all-evidence epochs; 2 paired epoch-one ablations |
| Completion | 25/25 runs; 250/250 retained samples; 0 terminal sample errors |
| All-evidence primary | 0.178 ± 0.073 overall; 8/150 strict; 141/150 valid format |
| Primary exact reasons | 6/75 requested reason fields |
| Epoch-one evidence means | all 0.157; metrics 0.273; metrics + traces 0.307 |
| Semantic stability | same answer in all epochs for 30/50 model–case cells; 102/135 valid pairs agree |
| Reliability | 12 scientific limits; 8 whole-sample retries; 83 request retries |
| Full resources | 57,296,286 tokens; 42,361s cumulative model-run time |
| Analysis SHA-256 | `10f1f91213c43388f36fb9267f93160007593bb8ad4dd6faced0d581aef9fb49` |

The epoch-one ablations are paired mechanism diagnostics, not stable rankings.
Case 57 supplies 0.100 of the metrics-only condition's +0.117 mean effect.
Across the repeated all-evidence primary, 13/15 Case 57 answers selected a
downstream OOM or disk-space symptom, while DeepSeek found the exact disk-I/O
cause in epochs two and three.

The telemetry-free leave-one-out label prior scored 0.333 ± 0.105. It reads
other benchmark labels and is therefore a transductive selection calibration,
not an RCA system. Its unusually strong result is consistent with the selected
slice's modal reason share: 60.0% versus 27.9% in the full Bank corpus.

See [`frozen-bank-v4-3-findings.md`](frozen-bank-v4-3-findings.md) for the
interpretation and [`frozen-bank-v4-3-analysis.md`](frozen-bank-v4-3-analysis.md)
for machine-generated tables and provenance.

## Still unclaimed

- performance on held-out Bank cases or on Telecom and Market;
- an intervention that improves the shared candidate ranker without tuning on
  these ten labels;
- a non-transductive model baseline or human-on-call reference;
- a documented interruption/recovery drill and human inter-rater checks;
- production usefulness or a general claim that logs are harmful.
