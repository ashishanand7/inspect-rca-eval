# Validation snapshot — 2026-08-14

Environment: macOS, Python 3.13.7, Inspect AI 0.3.258.

| Evidence | Result |
|---|---:|
| `openrca-validate --fixtures` | 3 valid samples |
| Fixture SHA-256 | `2c616f0809523e41ca20aacd3625a607fc9e0e10d85b76526b283413a6f2b289` |
| Pytest | 23 passed |
| Ruff | clean |
| mypy strict | clean |
| Inspect task discovery | `openrca_rca` registered |
| Deterministic Inspect run | 3/3 strict; 0 sample errors |
| Report readback | 1 run; 3 samples; 3 system slices; 0 errors |
| Isolated wheel check | fixture validator passed; namespaced task resolved |

The deterministic run exercised, for every sample, component inventory, metric
series inventory, metric summarization, trace query, log query, submission, and
custom scoring through Inspect's native ReAct loop.

This validates the evaluation plumbing only. It does not establish performance
on OpenRCA, superiority over a baseline, production usefulness, or model
reasoning quality.

Pending evidence:

- validation against the separately distributed real OpenRCA telemetry;
- a tool-capable model pilot with audited logs and measured cost/latency;
- evidence-source ablations on fixed sample IDs;
- a documented interruption/recovery drill;
- comparable baseline and multi-model results.
