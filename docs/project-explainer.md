# Inspect × OpenRCA: the complete project explainer

This document explains the project from first principles. It is written for a
software engineer or data scientist who has not used Inspect, OpenRCA, or an AI
evaluation harness before.

The goal is not merely to describe the code. By the end, you should understand:

- the real-world problem we chose;
- what the benchmark data contains;
- why an evaluation harness is more than a prompt and a score;
- how one incident travels through our system;
- how the model is allowed to inspect evidence without seeing the answer;
- how scoring, limits, retries, and provenance work;
- how we designed and ran the 250-trajectory study;
- what the results do and do not show;
- which findings are most worth emphasizing in an interview; and
- what experiment should come next.

This is intentionally text-first. The diagrams help with structure, but every
important point is also explained in words so the document works well as the
basis for a voice conversation.

## How to use this on a morning walk

Read the document once from beginning to end. On the walk, ask GPT Live to move
through the seven parts in order and pause after each part so you can explain it
back in your own words.

The full document is roughly a 45–55 minute silent read. A discussion with
quizzes and pauses can comfortably fill a longer walk.

The most useful test is not “do I recognize these words?” It is “could I explain
why this design decision exists, what evidence supports the finding, and what I
would do next?”

### Suggested GPT Live opening prompt

> Use this explainer as the source of truth. Teach it to me in the order written,
> using simple language. After each major part, ask me to explain the key idea
> back to you, correct anything I misunderstand, and give me one skeptical
> interviewer question. Spend extra time on the harness architecture, scoring,
> experiment design, Cases 57/21/22/23, stability, caveats, and next experiment.

## If you remember only eight things

1. We built an **evaluation system**, not just a script that sends prompts to a
   model.
2. The task is root-cause analysis: find the real source of a software incident
   from metrics, traces, and logs.
3. The model can query telemetry through five small, read-only tools. It cannot
   browse files, execute code, or see the hidden answer.
4. The scorer follows OpenRCA's official matching rules and reports both partial
   credit and exact success.
5. The paid study used five models, ten fixed Bank incidents, three repeated
   all-evidence epochs, and two evidence ablations: **250 trajectories total**.
6. The primary all-evidence result was **0.178 ± 0.073 partial credit**, with
   **8 exact solves out of 150** repeated trajectories.
7. The most interesting result was not which model “won.” It was that shared
   tools, evidence ordering, strict labels, and recovery behavior strongly
   shaped the apparent model performance.
8. The best next step is a held-out experiment on the shared candidate ranker,
   because two cases produced the same wrong answer in all 25 trajectories.

## The north star

The hiring value of this project is not that it produced a flattering model
score. It shows the ability to turn a vague capability question into a
controlled measurement system, inspect surprising results without overselling
them, and propose the next experiment from evidence.

## Map of the document

- **Part I** explains RCA, telemetry, OpenRCA, Inspect, and evaluation harnesses.
- **Part II** walks through the system we built, one layer at a time.
- **Part III** explains the frozen five-model study and its statistical design.
- **Part IV** presents the results and four revealing incident case studies.
- **Part V** separates supported conclusions from overclaims and proposes the
  next experiment.
- **Part VI** turns the work into an interview-ready narrative.
- **Part VII** provides a glossary, artifact map, and guided walk discussion.

---

# Part I — What problem are we solving?

## 1. Root-cause analysis in plain language

Imagine a banking application slows down or fails. An on-call engineer sees
many things happening at once:

- CPU usage changes;
- memory pressure rises;
- network calls slow down;
- error logs appear;
- garbage collection becomes frequent;
- downstream services begin timing out.

Only one of these may be the original fault. The others may be consequences.
For example, slow disk reads may make an application fall behind, which may
then produce memory pressure and alarming garbage-collection logs.

**Root-cause analysis**, usually shortened to **RCA**, is the job of identifying
the failure that started the incident rather than merely identifying the
loudest symptom.

An RCA answer may need one or more of these fields:

- **time** — when the root cause began;
- **component** — which service, host, database, or process was responsible;
- **reason** — the canonical failure type, such as `network packet loss`.

The benchmark does not ask for every field on every incident. Some questions
ask only for time, some only for component or reason, and some ask for a
combination.

## 2. The three evidence sources

The project exposes three common forms of operational evidence.

| Evidence | A simple mental model | Example question it can answer |
|---|---|---|
| Metrics | Numeric measurements over time | “When did disk-read latency jump?” |
| Traces | The path of individual requests through services | “Which service made this request slow?” |
| Logs | Text events emitted by software | “What error or warning appeared near the incident?” |

These sources complement one another, but more evidence is not automatically
better. Logs can contain vivid downstream errors. Metrics can contain unrelated
spikes. Traces can be incomplete or sampled. The investigator must decide what
is causal, what is merely correlated, and what is noise.

```mermaid
flowchart LR
    F["Underlying fault"] --> M["Metric changes"]
    F --> T["Slow or failed traces"]
    F --> L["Log messages"]
    M --> I["Investigator forms a hypothesis"]
    T --> I
    L --> I
    I --> A["Time + component + reason"]
```

The arrows do not mean that every signal appears at the same moment. In real
incidents, downstream symptoms may be easier to see than the initiating fault.
That tension became central to our results.

## 3. What OpenRCA contributes

OpenRCA is a public benchmark from Microsoft for testing whether language
models can locate software failures. It provides:

- natural-language incident questions;
- telemetry files for the relevant systems and dates;
- official root-cause labels; and
- scoring rules for comparing a prediction with the label.

We did not invent new incident labels. We adapted OpenRCA's existing task into
a controlled evaluation framework.

The project supports the different CSV shapes used by Bank, Market, and Telecom
data. The frozen paid study in this document used only the **Bank** system.

One OpenRCA row becomes one evaluation **sample**, also called a case. A single
model attempt on one sample is a **trajectory**: the full sequence of model
calls, tool calls, observations, errors, corrections, and final answer.

## 4. What Inspect contributes

Inspect is a framework for running AI evaluations. Think of it as the test
runner and experiment recorder around the model.

A useful analogy is a unit-test framework:

| Ordinary software test | This AI evaluation |
|---|---|
| Test input | Incident question and telemetry context |
| Code under test | Model plus investigation instructions |
| Test helpers | Read-only telemetry tools |
| Assertion | Root-cause scorer |
| Test report | Inspect evaluation log |
| Timeout | Message, token, time, and cost limits |

Inspect gives us a standard place to define four things:

1. **Dataset** — which incident samples to run.
2. **Setup** — the private, sample-specific context needed by the tools.
3. **Solver** — the model agent and its investigation loop.
4. **Scorer** — the deterministic comparison with the hidden target.

It also records model usage, events, retries, timing, errors, and scores. This
matters because an AI evaluation is not trustworthy if it reports only a final
average and hides how that average was produced.

## 5. What an “evaluation harness” means

The **harness** is all the machinery around the model:

- loading the correct data;
- keeping labels hidden;
- deciding which tools the model can call;
- validating tool inputs and final outputs;
- enforcing limits;
- computing scores;
- recording what happened; and
- checking that runs are comparable.

The model is only one component inside this system.

```mermaid
flowchart LR
    D["OpenRCA case"] --> H["Inspect harness"]
    H --> Q["Question shown to model"]
    H --> C["Safe case context"]
    C --> U["Bounded telemetry tools"]
    Q --> A["Tool-using model"]
    U <--> A
    A --> J["Numbered JSON answer"]
    H --> P["Private target"]
    J --> S["Deterministic scorer"]
    P --> S
    S --> R["Scores + full run record"]
```

This distinction is one of the most important ideas in the project. A model can
look bad because the tool ranking is poor, the answer parser is brittle, or the
run times out. It can look good because labels leaked into the prompt. Good
evaluation engineering tries to separate those possibilities.

> **Important point to emphasize:** We evaluated a complete model–tool–harness
> system, and then analyzed which layer was causing failures.

---

# Part II — What did we build?

## 6. The complete architecture

The implementation has six main layers.

| Layer | Responsibility | Main file |
|---|---|---|
| Dataset adapter | Turns OpenRCA rows into stable Inspect samples | [`dataset.py`](../src/inspect_rca_eval/dataset.py) |
| Sample context | Gives tools the correct case directory and time window | [`state.py`](../src/inspect_rca_eval/state.py) |
| Telemetry reader | Normalizes and summarizes different CSV layouts | [`telemetry.py`](../src/inspect_rca_eval/telemetry.py) |
| Tool interface | Exposes safe model-callable operations | [`tools.py`](../src/inspect_rca_eval/tools.py) |
| Task and agent | Connects the dataset, ReAct loop, tools, limits, and scorer | [`task.py`](../src/inspect_rca_eval/task.py) |
| Scoring and analysis | Scores answers and analyzes many runs | [`scorer.py`](../src/inspect_rca_eval/scorer.py), [`study.py`](../src/inspect_rca_eval/study.py) |

The package also includes validation, reporting, provenance, a label-prior
baseline, synthetic fixtures, provider configurations, and tests.

## 7. How one sample moves through the system

The following is the lifecycle of one incident.

```mermaid
sequenceDiagram
    participant D as Dataset adapter
    participant H as Inspect harness
    participant A as Model agent
    participant T as Telemetry tools
    participant S as Private scorer

    D->>H: Question, safe metadata, private target
    H->>A: Incident question and tool descriptions
    A->>T: Ask for ranked metric series
    T-->>A: Bounded summaries
    A->>T: Inspect a metric, trace, or log slice
    T-->>A: Bounded evidence
    A->>T: Submit numbered JSON
    alt Contract is malformed
        T-->>A: Reject and explain the format error
        A->>T: Corrected JSON
    else Contract is valid
        T-->>H: Answer only
    end
    H->>S: Model answer and hidden target
    S-->>H: Partial, strict, format, count, and field scores
    H->>H: Record events, usage, retries, route, and timing
```

The model never receives the private target. Inspect stores it on the scorer
side and reveals it only after the trajectory is complete.

## 8. The data adapter and the label boundary

OpenRCA stores questions, labels, timestamps, and telemetry across several
files. The adapter aligns those files and turns them into Inspect samples.

For real OpenRCA data, the adapter:

1. reads the selected row from `query.csv`;
2. parses the official scoring points into a typed private target;
3. reads the matching `record.csv` timestamp only to find the telemetry date;
4. resolves that date's telemetry directory;
5. derives the incident window;
6. gives the model the natural-language question; and
7. gives only the scorer the serialized target.

Safe metadata includes the case ID, system, requested fields, time window,
timezone, and telemetry directory. It does **not** include the correct time,
component, or reason.

This creates a trust boundary:

```mermaid
flowchart TB
    subgraph Visible["Visible to the model"]
        Q["Incident question"]
        TD["Tool descriptions"]
        O["Bounded tool outputs"]
        RC["System-wide reason catalog"]
    end
    subgraph Hidden["Kept inside the harness"]
        GT["Case-specific correct answer"]
        SP["Official scoring points"]
        FP["Benchmark file paths"]
    end
    Visible --> M["Model investigation"]
    M --> AN["Submitted answer"]
    Hidden --> SC["Scorer"]
    AN --> SC
```

The system-wide reason catalog is safe to show because it is the same public
list for every case in that system. It tells the model the allowed vocabulary;
it does not reveal which reason is correct for this incident.

## 9. Why the model cannot read arbitrary files

The upstream RCA-agent approach allows model-written Python over local files.
That is flexible, but it makes comparisons and leakage audits harder. A model
could accidentally inspect label files, read a different case, produce huge
outputs, or use a different analysis method on every run.

We made a deliberate trade-off: less freedom, more control.

The model cannot:

- provide a filesystem path;
- execute Python or shell commands;
- use the network;
- open `query.csv` or `record.csv`;
- request another sample's telemetry; or
- ask a tool to reveal the target.

The harness chooses the telemetry directory before the model starts. Every
tool call operates below that one directory.

This is not only a security feature. It makes tool traces more comparable. If
two models receive the same ranked summary and make the same query, we can more
confidently compare their behavior.

## 10. The five telemetry tools

The full-evidence condition gives the model five read-only evidence tools plus
a separate submission tool.

| Tool | What it does | Why it is bounded |
|---|---|---|
| `list_components` | Lists metric component identifiers and source files | Prevents dumping raw telemetry |
| `list_metric_series` | Lists or ranks component/KPI pairs, including within-window changes | Returns the most useful candidates in pages |
| `summarize_metric` | Compares one metric during the incident with a broader baseline | Returns statistics and anomaly runs, not every point |
| `query_traces` | Returns targeted, normalized trace spans | Requires a component or trace ID; defaults to 5 rows, maximum 50 |
| `search_logs` | Returns targeted log matches | Requires a component or text filter; defaults to 5 rows, maximum 50 |

The submission tool, `submit_root_cause`, checks that the answer follows the
required JSON contract before allowing the trajectory to finish.

Here, KPI means “key performance indicator”: a named metric such as CPU usage,
disk-read time, active connections, or network latency.

Other important bounds include:

- component inventory returns at most 500 identifiers;
- metric series are paginated at 20 by default and at most 100 per call;
- a windowed metric query separately returns the top 10 change candidates and
  top 20 component summaries;
- log messages are truncated to a safe length;
- trace and log results explicitly say when the true match count is only a
  lower bound because the tool stopped at its row limit.

## 11. The metric-ranking idea

Raw monitoring data may contain thousands of component/KPI series. Reading all
of them into a language model would be slow, expensive, and confusing.

`list_metric_series` therefore computes a shared candidate ranking. In simple
terms, it asks:

1. What was normal for this series outside the incident window?
2. Did the series move materially during the incident?
3. Did that change persist across multiple samples?
4. When did the change begin?

The tool returns ranked component/KPI candidates. The model can then inspect a
specific series in more detail.

`summarize_metric` first loads the complete selected series, then uses
observations **outside** the incident window as its reference. It falls back to
the full series only when no outside-window observations exist. This prevents a
subtle bug: if the incident window were used as its own baseline, a sustained
fault could look normal relative to itself.

This ranking made the benchmark tractable, but it also became a source of
correlated error. Cases 21 and 22 show why a shared preprocessing step must be
evaluated as carefully as the model.

## 12. The agent loop

The task uses Inspect's built-in ReAct-style agent. ReAct is shorthand for a
loop in which the model reasons about what it needs, calls a tool, observes the
result, and chooses the next action.

At a high level:

```text
read the question
    ↓
inspect ranked metrics
    ↓
form a hypothesis
    ↓
inspect a metric in detail
    ↓
use traces or logs to challenge or support the hypothesis
    ↓
submit the required JSON
```

The agent prompt tells the model to:

- use evidence rather than guess identifiers;
- start with within-window metric changes;
- treat an anomaly already present at the window boundary as weak timing
  evidence;
- look for sustained, causally relevant onset rather than the single largest
  deviation;
- query traces and logs selectively;
- avoid repeating an identical query;
- choose reasons from the exact official vocabulary; and
- return only the fields requested by the incident question.

The prompt is versioned as `rca-agent-v4.3-official-catalog`.

## 13. A harness bug we found and fixed

During synthetic testing, a model could call the submit tool with valid JSON
and then have explanatory text concatenated to that JSON as the final model
completion. The scorer correctly rejected the resulting string as invalid.

That was not an RCA failure. It was an answer-plumbing failure.

We fixed it by configuring Inspect's submission behavior with
`AgentSubmit(answer_only=True)`. The final completion is now exactly the answer
accepted by the submit tool.

This small fix illustrates a large lesson:

> If a harness transforms a correct answer into an invalid one, the resulting
> score says more about the harness than the model.

## 14. The answer contract

The final answer must be a non-empty numbered JSON object. Keys begin at `"1"`
and remain contiguous.

For a question asking for one time, component, and reason, a valid answer looks
like this:

```json
{
  "1": {
    "root cause occurrence datetime": "2021-03-09 20:25:00",
    "root cause component": "apache01",
    "root cause reason": "network packet loss"
  }
}
```

If a question asks only for time, including a component is invalid. If it asks
for two causes, the model must provide exactly two numbered objects. Prose
outside the JSON is invalid.

The submission tool rejects malformed answers during the trajectory and lets
the model correct them. This gives us two distinct signals:

- **first-submit compliance** — did the model understand the contract on its
  first attempt?
- **final format validity** — did it eventually produce a scoreable answer?

That distinction exposed large differences between models.

## 15. How scoring works

The scorer mirrors OpenRCA's official semantics for valid answers.

- **Time** is correct if it is within 60 seconds of the target.
- **Component** must be an exact string match.
- **Reason** must be an exact string match.
- **Cause count** must be exactly correct; otherwise the overall score is zero.
- For multiple causes, the scorer tries every ordering and keeps the pairing
  with the most matching fields.

The main reported values are:

| Score | Meaning |
|---|---|
| `overall` | Fraction of requested fields that matched |
| `strict` | 1 only when every requested field for every cause matched |
| `format_valid` | Whether the answer followed the JSON contract |
| `count_match` | Whether it predicted the correct number of causes |
| `time`, `component`, `reason` | Accuracy for each field when that field was requested |

Suppose a case asks for three fields. The model gets the time and component
right but chooses the wrong reason.

```text
time       ✓
component  ✓
reason     ✗
-----------
overall    2/3 = 0.667
strict     0
```

This is why the primary score of 0.178 should not be read as “17.8% of incidents
were solved.” It means that 17.8% of the requested scoring fields matched on
average. Exact incident-level success is the strict score: 8 of 150 primary
trajectories, or 5.3%.

The scorer is deterministic. The same answer and target always produce the
same score. Tests compare valid answers with an independent transcription of
OpenRCA's scorer, including the exact 60-second boundary and order-independent
multi-cause matching.

## 16. Limits are part of the scientific design

An unconstrained agent can keep querying until it gets lucky or spends an
unbounded amount. We froze these per-sample limits for the paid study:

| Limit | Value |
|---|---:|
| Maximum messages | 120 |
| Maximum total tokens | 1,000,000 |
| Maximum time | 900 seconds |
| Maximum estimated cost | $1.00 |
| Concurrent samples per model | 2 |
| Request retries | 3 |
| Request and attempt timeout | 300 seconds |
| Whole-sample retries | 1 |

The response configurations allowed up to 65,536 generated tokens. That is a
per-response ceiling, while the one-million-token limit covers the entire
multi-call trajectory.

A sample that hits one of these limits is not quietly erased. The analysis
counts the limit and includes discarded retry work in the resource totals.

## 17. Reproducibility and provenance

**Provenance** means knowing exactly what produced a result.

A **fingerprint** is a short checksum derived from inputs. If the selected rows
or recorded file manifest changes, the fingerprint should change too, making an
accidental data mismatch visible.

Each run records or freezes:

- the OpenRCA source revision;
- the ten selected source rows;
- a dataset and selection fingerprint;
- the implementation Git revision;
- the dependency lockfile fingerprint;
- the prompt and scorer versions;
- the model identifier and generation configuration;
- the evidence condition;
- the run limits and retry policy; and
- the gateway's recorded final provider when available.

For the large real corpus, the telemetry fingerprint uses the stable file
manifest—relative names and sizes—together with hashes of the index files and
the selected-row fingerprint. It is a practical change detector without
rereading every byte of a multi-gigabyte corpus.

The frozen scientific runner revision was:

```text
8e11b0847685a8386c2f731f889147d975a939bf
```

The study analyzer refuses to combine completed logs when key provenance fields
do not match. This “fail closed” behavior prevents an accidental mixture of
different datasets, prompts, scorers, or implementations from becoming one
apparently clean result.

## 18. Synthetic fixtures versus real evidence

We created three tiny synthetic cases shaped like Bank, Market, and Telecom
data. A scripted mock model calls every tool in a known order and submits the
known correct answer.

Those fixtures prove that:

- datasets load;
- tool schemas work;
- the ReAct loop can call every tool;
- answer submission reaches the scorer;
- the scorer produces the expected result; and
- reports can read the resulting Inspect logs.

They do **not** prove that a real model can solve OpenRCA. The fixture labels and
telemetry are visible in the repository and deliberately simple.

This separation is explicit throughout the project:

```mermaid
flowchart LR
    SF["Synthetic fixtures"] --> P["Plumbing evidence"]
    RC["Real OpenRCA cases"] --> S["Scientific evidence"]
    P -. "never mixed into" .-> X["Published study score"]
    S --> X
```

The release gate passed 40 tests, strict type checking, linting, task discovery,
an isolated package installation, and the deterministic three-sample Inspect
run.

## A short project timeline

The project was built in layers rather than as one large experiment.

```mermaid
flowchart LR
    A["Build the Inspect task and synthetic fixtures"] --> B["Bound telemetry access and match OpenRCA scoring"]
    B --> C["Add gateway model support and strict submission validation"]
    C --> D["Use canaries to refine prompts, limits, and reason catalogs"]
    D --> E["Freeze cases, code, models, limits, and analysis plan"]
    E --> F["Run 25 paid evaluations and retain 250 trajectories"]
    F --> G["Analyze effects, stability, reliability, routes, and case failures"]
    G --> H["Publish findings and the interactive walkthrough"]
```

Early canaries were engineering checks. They helped uncover tool-output bounds,
mixed-field scoring needs, output-contract failures, provider configuration
issues, and limits that were too small for long investigations. Once those
issues were addressed, the scientific runner was frozen. The later model runs
used that frozen revision rather than a moving codebase.

## Two reporting layers

The project has two complementary report paths.

- `openrca-report` produces a compact operational summary without publishing
  prompts, targets, or raw telemetry. It is useful for checking completion,
  scores, errors, tool behavior, routes, and resource use.
- `openrca-study` combines the declared run matrix, checks compatible
  provenance, performs paired and repeated analyses, identifies shared wrong
  answers, and emits both JSON and Markdown tables.

The second tool includes full-run resources, including work discarded by a
whole-sample retry. This prevents a recovered run from appearing cheaper or
more reliable than it really was.

---

# Part III — How did we design the paid study?

## 19. Why we froze the study before running it

If we change the prompt, selected cases, limits, or scoring after seeing a bad
result, we risk tuning the experiment to the answer. A credible evaluation
therefore predeclares the important choices.

The frozen protocol records:

- the exact ten Bank rows: 15–23 and 57;
- the five models;
- the three evidence conditions;
- which conditions repeat;
- the limits and retry policy;
- the primary quantity to report;
- how uncertainty is calculated;
- what is excluded; and
- which result is primary versus diagnostic.

The protocol lives in
[`configs/frozen-bank-v4-3-study.yaml`](../configs/frozen-bank-v4-3-study.yaml).

The ten cases were fixed before the five-model comparison, but they were not a
random representative sample of all Bank incidents. That distinction becomes
important when we inspect the label-prior baseline.

## 20. The five models

We ran the five models that were available in the paid Vercel AI Gateway tier:

- OpenAI GPT-5.6 Luna;
- Qwen 3.7 Flash;
- DeepSeek V4 Flash 0731;
- Meta Muse Spark 1.2; and
- MiniMax M3.

These names identify the requested models. The actual upstream provider can be
a separate piece of metadata when a gateway routes the request.

The gateway credential was kept in a local, Git-ignored `.env` file with
owner-only permissions. It was injected only into the evaluation process and
was leak-checked before release. Model configuration files contain model names,
URLs, and settings—not the secret.

## 21. The experiment matrix

The all-evidence condition is the primary evaluation because it most closely
resembles an investigator with access to all three telemetry sources. We ran it
three times to measure randomness.

The other two conditions are single-epoch **ablations**. An ablation removes a
piece of the system to help us understand what that piece changes.

```mermaid
flowchart TB
    C["10 fixed Bank incidents"] --> M["5 models"]
    M --> A["All evidence × 3 epochs = 150 trajectories"]
    M --> MT["Metrics + traces × 1 epoch = 50 trajectories"]
    M --> MO["Metrics only × 1 epoch = 50 trajectories"]
    A --> TOT["250 retained trajectories"]
    MT --> TOT
    MO --> TOT
```

An **epoch** here means one complete pass of every model over all ten cases.
It does not mean model training. The models were not trained or fine-tuned in
this project.

The arithmetic is:

```text
all evidence:       5 models × 10 cases × 3 epochs = 150
metrics + traces:   5 models × 10 cases × 1 epoch  =  50
metrics only:       5 models × 10 cases × 1 epoch  =  50
                                                       ---
total                                                  250
```

All 25 model-level runs completed and all 250 sample records were retained.
No real-corpus run failed because of account credits or preauthorization.

## 22. Primary result versus diagnostic results

We deliberately give the results different status.

### Primary result

All evidence across three epochs: 150 trajectories. This is the main estimate
because it includes repeats and measures the intended full tool system.

### Diagnostic results

Metrics only and metrics plus traces in epoch one: 50 trajectories each. These
are useful paired mechanism probes, but one run per condition is not enough to
claim a stable evidence ranking.

This wording matters. It prevents the attractive “less evidence was better”
headline from becoming stronger than the experiment supports.

## 23. Why comparisons are paired

For an evidence comparison, we match the same:

- model;
- case; and
- epoch.

For example, Luna on Bank case 57 with metrics only is compared with Luna on
Bank case 57 with all evidence in epoch one.

This is better than comparing two unrelated averages because case difficulty
and model identity are held fixed. The difference is more directly connected
to the changed evidence condition.

## 24. Why uncertainty is clustered by case

The 150 primary trajectories are not 150 independent benchmark problems. The
same ten cases appear for five models and three epochs.

Treating all 150 rows as independent would make the result look more precise
than it is. Instead, the analyzer first gathers repeated results for each case
and estimates uncertainty from the spread across the ten case-level means.

The reported `±` value is one **standard error**, not a 95% confidence interval.
With only ten cases, the uncertainty remains wide—as it should.

```mermaid
flowchart LR
    R["150 repeated trajectories"] --> G["Group by 10 underlying cases"]
    G --> CM["Compute one mean per case"]
    CM --> SE["Estimate standard error across cases"]
```

## 25. Why we added repeat stability

A model can receive the same low score in every epoch while giving a different
wrong diagnosis each time. Its score looks stable, but its behavior is not.

We therefore report three separate ideas:

- **epoch score spread** — how much the aggregate score moves;
- **all-epochs answer consistency** — whether a model gave the same canonical
  answer for a case in all three epochs; and
- **pairwise semantic agreement** — how often valid epoch pairs gave the same
  canonical answer.

“Semantic” here is modest: answers are parsed and serialized into a canonical
JSON shape before comparison. It does not ask another model whether two
different phrases mean roughly the same thing.

## 26. The telemetry-free prior

We also constructed a deliberately simple calibration baseline. It does not
read telemetry. For each selected row, it:

- looks at labels from the other Bank benchmark rows;
- predicts the most common component and reason;
- predicts the midpoint of the query window for time; and
- follows the number of failures stated in the question.

Because it reads other benchmark labels, this is **transductive**. It is not a
deployable RCA system and should not be presented as one. Its purpose is to
reveal whether the selected slice has an unusually easy label distribution.

---

# Part IV — What did we find?

## 27. The primary result

Across the three all-evidence epochs:

| Result | Value | Plain-language meaning |
|---|---:|---|
| Mean overall | **0.178 ± 0.073** | About 17.8% of requested fields matched on average; uncertainty is wide across cases |
| Strict solves | **8 / 150** | Every requested field was correct in 5.3% of trajectories |
| Valid format | **141 / 150** | Nine trajectories did not finish with a valid scoreable answer |
| Correct time fields | **25 / 90** | Time was requested in six cases per model/epoch |
| Correct component fields | **30 / 90** | Component was requested in six cases per model/epoch |
| Correct reason fields | **6 / 75** | Reason was requested in five cases per model/epoch |

The three epoch means were 0.157, 0.193, and 0.183. Repetition changed the
point estimate and, more importantly, exposed answer instability that a single
run would have hidden.

> **Important point to emphasize:** The project does not claim that 0.178 is a
> universal measure of these models' RCA ability. It is a result for this exact
> model–tool–prompt–scorer system on ten selected Bank cases.

## 28. What happened when evidence was removed?

The paired epoch-one results were:

```mermaid
xychart-beta
    title "Epoch-one mean partial credit"
    x-axis ["All", "Metrics", "Metrics + traces"]
    y-axis "Mean overall score" 0 --> 0.35
    bar [0.157, 0.273, 0.307]
```

| Evidence condition | Mean overall | Strict solves | Exact reasons | Full-run tokens |
|---|---:|---:|---:|---:|
| All evidence | 0.157 ± 0.077 | 1 / 50 | 0 / 25 | 13.69M |
| Metrics only | 0.273 ± 0.112 | 8 / 50 | 8 / 25 | 8.99M |
| Metrics + traces | 0.307 ± 0.112 | 9 / 50 | 8 / 25 | 9.21M |

The paired changes were:

| Comparison | Change in overall score | Better / tied / worse cases |
|---|---:|---:|
| Metrics only minus all | +0.117 ± 0.108 | 4 / 5 / 1 |
| Metrics + traces minus all | +0.150 ± 0.109 | 3 / 6 / 1 |
| Metrics + traces minus metrics | +0.033 ± 0.054 | 3 / 5 / 2 |

Traces added a small +0.033 over metrics alone in aggregate. The measurable
field-level change was in time localization, +0.067; component and reason
accuracy did not move in aggregate.

The uncertainty is almost as large as the observed evidence effects. We did not
turn this small diagnostic comparison into a formal significance claim.

The tempting interpretation is “logs hurt.” The defensible interpretation is
narrower:

> On this selected ten-case slice, in this one paired epoch, all-evidence runs
> scored lower. One incident generated most of the difference, and the effect
> was not uniform across cases.

## 29. Case 57: a root cause hidden by vivid symptoms

The official reason for Case 57 is:

```text
high disk I/O read usage
```

In epoch one:

- all five metrics-only runs returned the exact reason;
- all five metrics-plus-traces runs returned the exact reason;
- none of the five all-evidence runs returned it;
- three all-evidence runs chose `JVM Out of Memory (OOM) Heap`; and
- two chose `high disk space usage`.

Across all three all-evidence epochs, 13 of 15 answers remained one of those
two downstream-looking symptom labels. DeepSeek found the exact disk-I/O reason
in epochs two and three.

```mermaid
flowchart LR
    R["Official root cause: high disk I/O read usage"] --> D["Disk-read metric anomaly"]
    R --> DS["Application distress"]
    DS --> GC["Salient garbage-collection logs"]
    GC --> O["Model chooses OOM label"]
    DS --> SP["Model chooses disk-space label"]
```

The logs contained conspicuous Full GC and last-ditch collection messages, but
no explicit OutOfMemory match. This supports a specific hypothesis: salient
downstream log activity sometimes displaced a more causally direct metric
signal.

It does not prove that logs are generally harmful. DeepSeek's later successes
show the behavior was stochastic, and the comparison covers one slice of one
system.

Case 57 contributed +0.100 of the metrics-only condition's +0.117 mean gain.
In other words, roughly **86% of the aggregate metrics-only improvement came
from one incident**.

That concentration is why the caveat belongs in the headline, not in a
footnote.

## 30. Case 21: shared tools can create shared mistakes

For Case 21, the correct target was:

- component: `MG02`;
- time: `2021-03-09 16:56:00`.

The shared metric-ranking tool placed a Tomcat04 disk-read event at 16:51 first,
with anomaly score 2.360. The labeled MG02 network event at 16:56 appeared
seventh, with score 0.806.

Within this ranker, a higher anomaly score means the series looked more unusual
relative to its outside-window reference. It does not prove that the series was
the cause.

All 25 trajectories—five models, three all-evidence epochs, metrics only, and
metrics plus traces—submitted the same wrong Tomcat04 answer at 16:51.

```mermaid
flowchart TB
    RK["Shared metric ranker"] --> TOP["Rank 1: Tomcat04 disk read at 16:51"]
    RK --> GT["Rank 7: labeled MG02 network event at 16:56"]
    TOP --> A["Luna: same wrong answer"]
    TOP --> B["Qwen: same wrong answer"]
    TOP --> C["DeepSeek: same wrong answer"]
    TOP --> D["Muse: same wrong answer"]
    TOP --> E["MiniMax: same wrong answer"]
```

Five-model agreement sounds persuasive until we notice that all five models saw
the same ordered candidate list. Their errors were not independent.

> **Important point to emphasize:** Consensus among models can be manufactured
> by a shared scaffold. Evaluate the shared preprocessing and tool ordering,
> not only the models.

## 31. Case 22: the right neighborhood, the wrong minute

Case 22 asked only for time. The target was 19:14. All 25 trajectories chose
19:16, which is two minutes late and outside the scorer's ±60-second tolerance.

A candidate at rank ten was 19:15 and would have passed.

This is another shared ranker/timing failure. It suggests that improving onset
selection may produce more value than adding model-specific prompt tricks.

## 32. Case 23: an exact-label near miss

In every epoch-one all-evidence run, all five models:

- chose the correct component, `apache01`;
- chose a time within 60 seconds; and
- chose `network latency` instead of `network packet loss`.

Each answer earned 2/3 partial credit and zero strict credit.

This exposes the difference between operational usefulness and benchmark exact
matching. The answer may look close to a human, but it is not the official
label.

We should not soften the official score after seeing the result. A better future
design would keep exact scoring and add a separately predeclared semantic error
analysis.

## 33. The simple prior beat the primary model system

The telemetry-free leave-one-out label prior scored:

```text
overall: 0.333 ± 0.105
strict:  0.100
```

The repeated all-evidence system scored 0.178 ± 0.073. The paired difference
was -0.156 ± 0.117, with the model system better on two cases, tied on three,
and worse on five.

This does not mean a constant guess is a better RCA system. The prior reads
labels from other benchmark rows, which a real incident responder cannot do.

It reveals a selection issue: the most common reason label appears in 60.0% of
the selected reason-bearing cases, compared with 27.9% of the full Bank corpus.
The ten-case slice is therefore unusually friendly to a label-frequency guess.

The lesson is about benchmark design, not model embarrassment:

> A small selected slice can have a label distribution that makes a naive
> baseline unexpectedly strong. Always inspect the baseline and the slice.

## 34. Model results and why this is not a leaderboard

Across the three all-evidence epochs:

| Model | Overall | Strict | Valid format | Same answer in all epochs | Pairwise agreement |
|---|---:|---:|---:|---:|---:|
| Luna | 0.106 ± 0.070 | 0 / 30 | 30 / 30 | 9 / 10 | 93.3% |
| Qwen | 0.133 ± 0.078 | 0 / 30 | 30 / 30 | 7 / 10 | 76.7% |
| DeepSeek | 0.244 ± 0.097 | 3 / 30 | 26 / 30 | 4 / 10 | 66.7% |
| Muse | 0.283 ± 0.122 | 4 / 30 | 30 / 30 | 8 / 10 | 83.3% |
| MiniMax | 0.122 ± 0.065 | 1 / 30 | 25 / 30 | 2 / 10 | 47.6% |

Muse had the highest mean partial-credit score on this slice. Luna had the
lowest score but the highest answer consistency and much lower token use.
MiniMax had the lowest semantic consistency. DeepSeek had four limit-affected
samples but also found the exact Case 57 reason in later epochs.

The standard errors are wide and the benchmark has only ten underlying cases.
The table is useful for behavior analysis, not for announcing a universal
winner.

## 35. Score stability hid diagnosis instability

Only 30 of the 50 model–case combinations kept the same canonical answer in all
three epochs: **60%**.

Across valid epoch pairs, 102 of 135 pairs agreed: **75.6%**.

By contrast, the binary strict outcome was stable for 46 of 50 model–case
combinations: **92%**.

Why can strict stability be high while semantic stability is much lower?

Because many trajectories were wrong in every epoch. Different wrong answers
all map to the same strict score of zero.

```text
Epoch 1: wrong diagnosis A  → strict 0
Epoch 2: wrong diagnosis B  → strict 0
Epoch 3: wrong diagnosis C  → strict 0

Strict score appears perfectly stable.
The diagnosis is completely unstable.
```

This is one of the strongest general evaluation insights from the project:

> Stable aggregate scores do not guarantee stable model behavior.

## 36. Reliability was part of the result

A tool-using model must do more than identify a cause. It must issue valid tool
calls, stay within limits, recover from errors, and obey the final answer
contract.

For the 150 primary all-evidence trajectories:

- 141 ended with valid answers;
- only 61 of those 141 passed the answer contract on the first submit call;
- 82 submit calls were rejected as malformed or query-mismatched;
- 121 additional telemetry-tool errors occurred;
- 9 samples hit a scientific limit;
- 6 used their one whole-sample retry;
- 56 request-level retries were recorded; and
- 0 samples ended as terminal errors.

A “scientific limit” is one of the predeclared message, token, time, or cost
ceilings—not a gateway credit failure.

Across the full 250-trajectory study:

- 12 samples hit a scientific limit;
- 8 used a whole-sample retry;
- 83 request-level retries occurred;
- 134 submissions were rejected before correction;
- 289 total tool errors were recorded; and
- there were still zero terminal sample errors.

“Zero terminal errors” is good operationally, but it should not erase the
recovery work. A model that eventually succeeds after several malformed calls
is less reliable and more expensive than one that gets the contract right
immediately.

## 37. Resource use

The full study consumed:

- **57,296,286 retry-inclusive tokens**;
- **42,361 seconds**, or 11 hours 46 minutes, of cumulative model-run time; and
- approximately **$13.21** using the checked-in static rate table.

The primary all-evidence condition used:

- **39.10 million tokens**; and
- **8 hours 1 minute** of cumulative model-run time.

“Cumulative model-run time” sums time across model runs. Because two samples
could run concurrently, it is not the same as elapsed clock time from study
start to finish.

Token counts are the strongest cross-run resource measure. The gateway can use
context-dependent price tiers that a single static rate table cannot fully
represent, so estimated cost is secondary.

Primary all-evidence token use varied sharply by model:

| Model | Retry-inclusive tokens | Scientific limits | First-submit pass |
|---|---:|---:|---:|
| Luna | 0.95M | 0 | 27 / 30 |
| Qwen | 6.47M | 0 | 3 / 30 |
| MiniMax | 8.98M | 5 | 4 / 25 valid submissions |
| DeepSeek | 11.19M | 4 | 5 / 26 valid submissions |
| Muse | 11.50M | 0 | 22 / 30 |

This table shows why “model quality” is multidimensional. Score, consistency,
format compliance, latency, and token use can point in different directions.

## 38. Gateway routing drift

We used Vercel AI Gateway to access the five models. A gateway is a routing
layer between the evaluation and upstream model providers.

The configurations requested specific providers, but Inspect AI 0.3.258's
Responses adapter did not forward Vercel's `providerOptions`. We therefore did
not pretend the requested policy was enforced. Instead, the reports read the
gateway's retained `finalProvider` metadata.

Observed routes included:

- Luna through OpenAI, despite an Azure-only routing intention;
- Qwen through Alibaba;
- Muse through Meta;
- MiniMax through MiniMax; and
- DeepSeek through Alibaba in primary epochs one and two, then Runware in epoch
  three.

This route drift is scientifically relevant. Two calls to the same gateway
model name may not use the same upstream serving path.

> **Important point to emphasize:** Requested model ID is not always complete
> provenance. Record the actual provider returned by the gateway.

---

# Part V — How should we interpret the project?

## 39. What the evidence supports

The study supports these claims:

1. The harness can run real OpenRCA cases end to end with hidden labels,
   bounded telemetry tools, deterministic scoring, and inspectable logs.
2. On this ten-case Bank slice, epoch-one runs scored higher when logs were
   withheld.
3. Most of the metrics-only improvement came from Case 57.
4. Shared candidate ranking produced striking cross-model consensus errors on
   Cases 21 and 22.
5. Exact reason labels turned operationally close answers into benchmark misses
   on Case 23.
6. Repeat diagnosis stability was materially lower than strict-score stability.
7. Tool compliance, retry behavior, limits, token use, and provider routing are
   important parts of a model-agent evaluation.
8. The selected slice is not representative enough for broad claims, as shown
   by the unusually strong transductive label prior.

## 40. What the evidence does not support

The study does **not** establish:

- that logs are generally harmful;
- that Muse is universally the best RCA model;
- that the five models are ordered reliably by ability;
- performance on unseen Bank cases;
- performance on Market or Telecom;
- production on-call usefulness;
- superiority to a fair, non-transductive baseline;
- superiority to human incident responders;
- that the model's verbal reasoning faithfully caused its answer; or
- that the current ranker intervention will improve held-out results.

These are not embarrassing omissions. Naming them clearly is part of credible
evaluation work.

## 41. The central technical conclusion

The apparent outcome of an agent evaluation is shaped by several layers:

```mermaid
flowchart LR
    DATA["Case selection"] --> PRE["Telemetry preprocessing and ranking"]
    PRE --> TOOLS["Tool contract and evidence order"]
    TOOLS --> MODEL["Model behavior"]
    MODEL --> OUT["Answer formatting and recovery"]
    OUT --> SCORE["Scoring semantics"]
    SCORE --> RESULT["Reported benchmark result"]
```

The project found evidence of problems at several layers:

- **case selection:** the label distribution favored a naive prior;
- **preprocessing:** the ranker led every model toward the same errors;
- **evidence presentation:** salient logs distracted models on Case 57;
- **output contract:** many first submissions were rejected;
- **scoring:** exact reason labels made near misses visible; and
- **serving provenance:** the upstream provider changed for the same requested
  model.

That is a richer and more useful result than a simple leaderboard.

## 42. Why this is relevant to evaluator engineering

A strong evaluator engineer does not only ask, “What score did the model get?”
They ask:

- Was the task valid?
- Could the answer leak?
- Did the model receive comparable evidence?
- Does the scorer reflect the intended behavior?
- Are failures caused by the model or the harness?
- Does the result repeat?
- Are cases, retries, and provider routes recorded?
- Which conclusion is justified by the design?
- What controlled experiment should happen next?

This project exercises each of those questions in running code and real model
traces.

## 43. The best next experiment

The next experiment should target the shared observation scaffold rather than
another round of broad prompt tuning.

### Proposed intervention

Predeclare held-out Bank cases and randomly assign each model–case run to one of
two ranker conditions:

- **Control:** the current series-level ranking.
- **Treatment:** component-level candidate aggregation, with a penalty for
  sparse zero-baseline spikes and clearer causal-onset ordering.

Keep everything else fixed:

- the official exact scorer;
- model configurations;
- tool bounds;
- evidence sources;
- limits and retries; and
- the number of repeated epochs.

Measure:

- overall and strict score;
- time, component, and reason accuracy;
- whether Cases like 21 and 22 stop producing shared wrong answers;
- first-submit compliance and tool errors;
- token and time costs; and
- answer stability across epochs.

```mermaid
flowchart LR
    H["Held-out Bank cases"] --> R["Random assignment"]
    R --> C["Current ranker"]
    R --> N["Revised ranker"]
    C --> E["Same models, tools, scorer, and limits"]
    N --> E
    E --> P["Paired outcome and reliability analysis"]
```

Only after a held-out Bank result should we extend the design to Market and
Telecom. A small human-on-call reference and a fair non-transductive baseline
would make the comparison much more informative.

## 44. Development detours that are not part of the result

Before the frozen study, we used synthetic contract checks and small provider
canaries to validate API compatibility, tool calling, output parsing, and
limits. An early OpenRouter smoke run used a small output cap because of its
preauthorization rules. It exercised the tools but was not a real-corpus study
result.

We then moved the paid experiment to Vercel AI Gateway, used the full frozen
limits, and ran the complete five-model matrix. No frozen real-corpus result was
credit-limited.

The excluded development runs remain useful engineering evidence, but mixing
them into the frozen result would invalidate the comparison. The protocol
explicitly excludes synthetic fixture scores and the superseded small-output
pilot.

## 45. Work that remains open

The current project deliberately leaves these items for future work:

- a completed interruption-and-resume drill with archived evidence;
- a held-out ranker intervention;
- cross-system runs on Market and Telecom;
- a non-transductive telemetry-aware baseline;
- a small human responder comparison;
- inter-rater checks for any future semantic scoring layer; and
- stronger control of gateway provider routing.

The repository contains a recovery-drill procedure, but the drill itself is
still listed as unclaimed evidence.

---

# Part VI — How to explain this in an interview

## 46. A 90-second version

> I built an Inspect evaluation for root-cause analysis using Microsoft's
> OpenRCA benchmark. The model investigates incident metrics, traces, and logs
> through bounded read-only tools, while case labels remain private to a
> deterministic scorer. I added strict answer validation, OpenRCA-compatible
> field scoring, dataset and code provenance, retry-inclusive resource
> accounting, and repeat-stability analysis.
>
> I then froze a study over ten Bank incidents and ran five models through 250
> trajectories. The repeated all-evidence score was 0.178 ± 0.073, with 8 exact
> solves in 150 primary trajectories. The interesting finding was not a model
> leaderboard. In two cases, all 25 trajectories converged on the same wrong
> answer because they shared the same candidate ranker. In another case, logs
> appeared to pull models from a disk-I/O root cause toward downstream OOM or
> disk-space symptoms. Only 60% of model–case cells kept the same answer across
> three epochs, even though strict success looked 92% stable.
>
> My conclusion is that model scores cannot be interpreted separately from the
> scaffold, evidence presentation, scoring contract, and serving route. The
> next experiment I would run is a randomized held-out comparison of the
> candidate ranker.

## 47. What to emphasize

Emphasize these points in roughly this order:

1. **Problem choice:** realistic, multi-step RCA rather than a toy question set.
2. **Evaluation integrity:** hidden labels, bounded tools, deterministic scorer,
   fixed limits, and frozen provenance.
3. **Real experimental work:** five models, 25 runs, 250 trajectories, paired
   ablations, and repeated epochs.
4. **Diagnostic insight:** the shared scaffold produced shared wrong answers.
5. **Statistical judgment:** case-clustered uncertainty and no claim that 150
   repeated rows are independent cases.
6. **Behavioral measurement:** semantic answer stability, not only average
   scores.
7. **Operational measurement:** retries, tool errors, format recovery, tokens,
   latency, and provider route.
8. **Scientific restraint:** clear separation between what was observed and what
   remains unproven.
9. **Next-step clarity:** a specific held-out ranker intervention rather than a
   vague request for more data.

## 48. What not to lead with

Do not lead with:

- a list of libraries;
- the cost plumbing detour;
- “Muse won”;
- “logs are harmful”;
- all 40 tests;
- raw token totals without explaining why they matter; or
- a long description of every telemetry field.

Those details are supporting evidence. The central story is that you built a
controlled evaluator, used it to uncover scaffold-level failure modes, and
designed the next causal test.

## 49. Likely questions and concise answers

### Why use Inspect?

It provides a standard task/solver/scorer structure, native agent loops, limits,
logs, retries, usage accounting, and reproducible evaluation records. That let
the project focus on the RCA-specific data, tools, scoring, and analysis.

### Why not give the model Python over the raw data?

That would offer more flexibility but increase label-leakage risk, make outputs
harder to bound, and reduce comparability across models. Typed tools create a
smaller, auditable interface.

### Why is the score so low?

The task is difficult, labels are exact, several cases require precise onset
localization, the candidate ranker can mislead every model, and some trajectories
hit limits. The decomposed results show where failures occur instead of hiding
them behind one number.

### Did removing logs improve performance?

In epoch one on this ten-case slice, yes. But Case 57 produced about 86% of the
metrics-only gain, the uncertainty was wide, and later all-evidence behavior was
stochastic. It is a hypothesis about evidence distraction, not a general law.

### Why did you repeat only the all-evidence condition?

It was the predeclared primary system and repetition was needed to measure its
stability. The two ablations were cheaper, paired diagnostic probes. A larger
follow-up should repeat the intervention conditions too.

### Why cluster uncertainty by case?

The same ten incidents were repeated across models and epochs. Treating 150
trajectories as 150 independent incidents would create false precision.

### Why did a label prior beat the models?

The selected slice overrepresented the most common reason. The prior also reads
other benchmark labels, so it is a transductive selection diagnostic, not a
fair deployable competitor.

### What was the most surprising finding?

All five models gave the same wrong answer across every condition and epoch on
Cases 21 and 22. The common candidate ranker, not independent model reasoning,
was the obvious shared cause.

### What would you change first?

Test a revised candidate ranker on held-out cases while keeping the scorer,
models, tools, and limits fixed. Measure both accuracy and reliability.

### How do you know labels did not leak?

The adapter keeps targets in Inspect's scorer field, sample metadata contains
only non-label context, tools accept semantic query arguments rather than file
paths, and the model cannot access `query.csv` or `record.csv`. Tests and manual
trace audits check the boundary.

### Why record final provider metadata?

The gateway can route the same requested model through different upstream
providers. DeepSeek changed from Alibaba to Runware in epoch three, so model ID
alone was incomplete provenance.

### Is this production ready?

No. It is a research evaluation harness and a ten-case study. Held-out,
cross-system, human-reference, recovery, and production-validity work remains.

---

# Part VII — Reference material

## 50. Glossary

| Term | Plain-language meaning |
|---|---|
| Ablation | A comparison where one source or component is removed to learn what it changes |
| Agent | A model operating in a loop that can choose and call tools |
| Baseline | A simple reference method used to interpret a more complex system |
| Benchmark | A fixed set of tasks and scoring rules used for comparison |
| Candidate ranker | Code that orders likely anomalous metric series before the model inspects them |
| Case / sample | One incident question with its telemetry and private target |
| Case-clustered standard error | Uncertainty estimated across underlying cases rather than repeated trajectories |
| Corpus | The complete benchmark dataset |
| Evidence condition | Which telemetry sources the model is allowed to query |
| Epoch | One full repeated pass over the selected cases; not model training here |
| Evaluation / eval | A controlled measurement of model-system behavior |
| Gateway | A service that routes API requests to model providers |
| Harness | The data, tools, limits, scorer, logging, and orchestration around the model |
| Held-out case | A case not used while designing or tuning an intervention |
| Inspect | The evaluation framework used to run and record this project |
| Label leakage | Accidentally exposing the correct answer to the model |
| Log | A text event emitted by software |
| Metric | A numeric measurement recorded over time |
| Model provider | The upstream service that actually serves a model request |
| OpenRCA | Microsoft's benchmark for locating software failure root causes |
| Overall score | Fraction of requested answer fields that matched |
| Paired comparison | Comparison of two conditions on the same model, case, and epoch |
| Provenance | The exact data, code, settings, model, and route that produced a result |
| RCA | Root-cause analysis: locating the initiating fault behind an incident |
| ReAct | A repeated model loop of deciding, using a tool, observing, and continuing |
| Retry | Repeating a failed request or entire sample under a declared policy |
| Scaffold | Shared machinery that shapes what a model sees and how it acts |
| Semantic stability | Whether repeated runs produce the same parsed diagnosis |
| Strict score | Success only when every requested field and cause is correct |
| Telemetry | Operational evidence such as metrics, traces, and logs |
| Terminal error | A sample that still fails after the allowed recovery policy |
| Tool call | A structured request from the model to a harness function |
| Trace | A record of how one request moves through services |
| Trajectory | The complete interaction history for one model on one sample |
| Transductive baseline | A baseline that reads labels from other items in the same benchmark |

## 51. The ten selected cases

The following labels were private to the model during evaluation. They are
shown here only so the reader can understand why field denominators differ.

| Case | Requested fields | Private target |
|---|---|---|
| Bank:0015 | time + reason | 08:13; network packet loss |
| Bank:0016 | time | 09:18 |
| Bank:0017 | component + reason | Tomcat01; network latency |
| Bank:0018 | component + reason | MG02; network packet loss |
| Bank:0019 | component | MG02 |
| Bank:0020 | time + component | 15:25; Tomcat01 |
| Bank:0021 | time + component | 16:56; MG02 |
| Bank:0022 | time | 19:14 |
| Bank:0023 | time + component + reason | 20:25; apache01; network packet loss |
| Bank:0057 | reason | high disk I/O read usage |

All cases are dated 2021-03-09 except where the target table omits the repeated
date for readability. Times use UTC+8, matching OpenRCA.

The field counts across ten cases are:

- time requested in 6 cases;
- component requested in 6 cases; and
- reason requested in 5 cases.

Across 5 models and 3 primary epochs, these become 90 time observations, 90
component observations, and 75 reason observations.

## 52. Artifact map

Use these files when you want to go deeper:

| Artifact | Purpose |
|---|---|
| [`README.md`](../README.md) | Repository overview and commands |
| [`walkthrough.html`](walkthrough.html) | Six-minute interactive overview |
| [`benchmark-card.md`](benchmark-card.md) | Formal task definition, risks, and protocol |
| [`frozen-bank-v4-3-study.yaml`](../configs/frozen-bank-v4-3-study.yaml) | Frozen experimental design |
| [`frozen-bank-v4-3-findings.md`](../reports/frozen-bank-v4-3-findings.md) | Concise candidate-facing findings memo |
| [`frozen-bank-v4-3-analysis.md`](../reports/frozen-bank-v4-3-analysis.md) | Machine-generated full tables |
| [`validation-summary.md`](../reports/validation-summary.md) | Release and evidence checklist |
| [`recovery-drill.md`](recovery-drill.md) | Planned interruption/resume procedure |
| [`task.py`](../src/inspect_rca_eval/task.py) | Inspect task and agent policy |
| [`tools.py`](../src/inspect_rca_eval/tools.py) | Model-callable tool contract |
| [`telemetry.py`](../src/inspect_rca_eval/telemetry.py) | CSV normalization and metric analysis |
| [`scorer.py`](../src/inspect_rca_eval/scorer.py) | Deterministic scoring implementation |
| [`study.py`](../src/inspect_rca_eval/study.py) | Multi-run statistics and provenance checks |

## 53. Morning-walk discussion route

Use these prompts in order. Do not move on until you can answer each one in your
own words.

### Stop 1 — The problem

Ask GPT Live:

> Explain the difference between a root cause and a downstream symptom using a
> simple software incident.

Then explain why more telemetry can sometimes make diagnosis harder.

### Stop 2 — The harness

Ask:

> Walk me through one incident from OpenRCA row to final score. Stop after each
> stage and ask me what could go wrong there.

Try to name the dataset, context, tools, agent, submit contract, scorer, and log.

### Stop 3 — The trust boundary

Ask:

> Quiz me on which information the model can see and which information stays
> private.

Be able to explain why the model cannot choose a file path.

### Stop 4 — Scoring

Ask:

> Give me three sample predictions and make me calculate overall, strict,
> format-valid, and count-match scores.

Remember that ±60 seconds passes and 61 seconds fails.

### Stop 5 — Experimental design

Ask:

> Make me reconstruct why 5 models, 10 cases, 3 primary epochs, and 2 single
> ablations produce 250 trajectories.

Then explain why the ablations are diagnostic rather than definitive.

### Stop 6 — Headline results

Ask:

> Test whether I can explain 0.178 ± 0.073, 8/150 strict, and 141/150 valid
> without confusing partial credit with solved incidents.

### Stop 7 — The four case studies

Explain Cases 57, 21, 22, and 23 without looking back at the document. For each,
state what happened and what broader lesson it suggests.

### Stop 8 — Stability and reliability

Ask:

> Why can a system be 92% stable on strict outcome but only 60% stable on its
> actual diagnosis?

Then explain why retries and first-submit compliance belong in the result.

### Stop 9 — Scientific restraint

Ask GPT Live to challenge these claims:

- “Logs are harmful.”
- “Muse is the best model.”
- “The prior proves models are useless.”
- “Zero terminal errors means the system was reliable.”

Respond with the correct caveat for each claim.

### Stop 10 — The hiring story

Deliver the 90-second explanation from memory. Then ask:

> Act as an Epoch AI interviewer. Ask me five skeptical follow-up questions
> about validity, statistics, model behavior, and the next experiment.

## 54. Final mental model

The project can be remembered as one chain:

```text
real incident data
    → safe and comparable evidence access
    → a tool-using model investigation
    → a strict machine-checkable answer
    → deterministic field-level scoring
    → complete reliability and resource records
    → repeated and paired analysis
    → diagnosis of the evaluator itself
    → a concrete held-out follow-up experiment
```

The deepest lesson is simple:

> An AI evaluation result belongs to the whole system that produced it. If the
> data selection, tool ranking, evidence order, output contract, scorer, retry
> policy, or serving route changes, the meaning of the score can change too.

That is the essence of this project and the point most worth carrying into an
interview.
