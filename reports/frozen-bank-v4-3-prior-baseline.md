# Telemetry-free label-prior baseline

No telemetry. Component and reason are leave-one-out modal labels from other rows in the same system; time is the query-window midpoint; the cause count comes from the query text.

System: `Bank`  
Samples: 10  
Overall: 0.333 ± 0.105 SE  
Strict: 0.100 ± 0.100 SE  
Time: 0.167  
Component: 0.333  
Reason: 0.600  
Dataset SHA-256: `25e1c09cb948b8e54f8e2f880e7f961bdfab11866864cf4223368d752a9b55c6`  
Selection SHA-256: `ced4a9409f2a1c55e41f9c84a1e27c767d130904a7e7c1a79e9f806fc47d7439`

## Prior concentration

| Field | Modal label | Full corpus | Selected requested labels |
|---|---|---:|---:|
| component | Tomcat01 | 14/83 (16.9%) | 2/6 (33.3%) |
| reason | network packet loss | 24/86 (27.9%) | 3/5 (60.0%) |

> A selected share above the corpus share makes this calibration floor easier
> to beat by label guessing and exposes selection sensitivity.

## Per-case scores

| Sample | Task | Fields | Overall | Strict | Time | Component | Reason |
|---|---|---|---:|---:|---:|---:|---:|
| Bank:0015 | task_4 | time, reason | 0.500 | 0.000 | 0.000 | — | 1.000 |
| Bank:0016 | task_1 | time | 0.000 | 0.000 | 0.000 | — | — |
| Bank:0017 | task_6 | component, reason | 0.500 | 0.000 | — | 1.000 | 0.000 |
| Bank:0018 | task_6 | component, reason | 0.500 | 0.000 | — | 0.000 | 1.000 |
| Bank:0019 | task_3 | component | 0.000 | 0.000 | — | 0.000 | — |
| Bank:0020 | task_5 | time, component | 0.500 | 0.000 | 0.000 | 1.000 | — |
| Bank:0021 | task_5 | time, component | 0.000 | 0.000 | 0.000 | 0.000 | — |
| Bank:0022 | task_1 | time | 1.000 | 1.000 | 1.000 | — | — |
| Bank:0023 | task_7 | time, component, reason | 0.333 | 0.000 | 0.000 | 0.000 | 1.000 |
| Bank:0057 | task_2 | reason | 0.000 | 0.000 | — | — | 0.000 |

> This is a transductive calibration baseline: it reads labels from other
> benchmark rows to estimate priors, but reads no telemetry. It is not an RCA
> system and must not be described as one.
