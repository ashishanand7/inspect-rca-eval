"""Registered Inspect task for telemetry-grounded root-cause analysis."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from inspect_ai import Task, task
from inspect_ai.agent import AgentSubmit, react

from inspect_rca_eval import __version__
from inspect_rca_eval.dataset import (
    load_fixture_dataset,
    load_openrca_dataset,
    parse_sample_indices,
)
from inspect_rca_eval.provenance import (
    OPENRCA_REPOSITORY,
    OPENRCA_REVISION,
    PROMPT_VERSION,
    SCORER_VERSION,
    git_revision,
    sha256_files,
)
from inspect_rca_eval.scorer import root_cause_scorer
from inspect_rca_eval.state import prepare_case
from inspect_rca_eval.tools import submit_root_cause, telemetry_tools

AGENT_PROMPT = """
You are investigating a production incident from read-only telemetry. Work from
evidence and use the available tools; do not guess identifiers or claim evidence
you did not observe.

Investigation policy:
1. Read the incident window and requested output fields from the user query.
2. Call list_metric_series with the full incident start/end. Compare its
   within-window change candidates, component rankings, and individual KPI page.
   A large anomaly already present at the window boundary has weak timing evidence:
   do not settle on it before inspecting strong multi-sample changes that begin
   later in the window. Use the exact component and KPI identifiers returned. If
   the leading evidence is ambiguous, inspect later pages or filter by a plausible
   component or KPI. Use list_components only if the ranked query is empty.
3. Use summarize_metric to compare plausible candidates against the same
   outside-window reference. When time is requested, infer the onset of a
   sustained, causally relevant material anomaly from its runs; the largest
   deviation is supporting evidence, not automatically the occurrence time.
4. When traces or logs are available, query them adaptively to corroborate or
   challenge the metric hypothesis. Start with targeted component or identifier
   queries and small row limits, then expand only when it could change the answer.
   Do not repeat an identical query. A missing sampled row is not proof of absence.
5. Continue until the evidence converges or further read-only queries are
   unlikely to resolve the remaining uncertainty. Do not invent identifiers or
   evidence. For a requested reason, return a short canonical fault category,
   not a narrative diagnosis.
6. All timestamps and answer times are UTC+8 (Asia/Shanghai).
7. Submit only a numbered JSON object. Keys must be contiguous strings starting
   at "1". Each object must contain exactly the fields requested by the query,
   using these names when applicable: "root cause occurrence datetime",
   "root cause component", and "root cause reason". Format times as
   YYYY-MM-DD HH:MM:SS. Do not include prose or Markdown in the submitted answer.
   One numbered key represents one complete root-cause object; never number the
   individual fields. For one cause, the shape is {"1": {<requested fields>}}.
""".strip()


@task
def openrca_rca(
    dataset: Literal["fixture", "openrca"] = "fixture",
    data_root: str | None = None,
    system: str = "Bank",
    evidence: Literal["metrics", "metrics-traces", "all"] = "all",
    limit: int | None = None,
    sample_indices: str | int | None = None,
    message_limit: int = 60,
    token_limit: int = 250_000,
    time_limit: int = 900,
    cost_limit: float | None = 1.0,
) -> Task:
    """Evaluate a ReAct agent on OpenRCA or deterministic contract fixtures."""

    if dataset == "fixture":
        samples = load_fixture_dataset()
    else:
        if data_root is None:
            raise ValueError("data_root is required when dataset='openrca'")
        samples = load_openrca_dataset(
            Path(data_root),
            system=system,
            limit=limit,
            sample_indices=parse_sample_indices(sample_indices),
        )
    sample_metadata = [sample.metadata or {} for sample in samples]
    fingerprints = sorted({item["dataset_sha256"] for item in sample_metadata})
    project_root = Path(__file__).resolve().parents[2]
    lockfile = project_root / "uv.lock"
    return Task(
        dataset=samples,
        setup=prepare_case(),
        solver=react(
            prompt=AGENT_PROMPT,
            tools=telemetry_tools(evidence),
            attempts=1,
            submit=AgentSubmit(name="submit", tool=submit_root_cause(), answer_only=True),
        ),
        scorer=root_cause_scorer(),
        message_limit=message_limit,
        token_limit=token_limit,
        time_limit=time_limit,
        cost_limit=cost_limit,
        version=__version__,
        metadata={
            "dataset_mode": dataset,
            "evidence": evidence,
            "openrca_repository": OPENRCA_REPOSITORY,
            "openrca_revision": OPENRCA_REVISION,
            "prompt_version": PROMPT_VERSION,
            "scorer_version": SCORER_VERSION,
            "dataset_sha256": fingerprints,
            "implementation_revision": git_revision(project_root),
            "uv_lock_sha256": (
                sha256_files([lockfile], base=project_root) if lockfile.is_file() else "unavailable"
            ),
            "fixture_results_are_scientific_results": False,
        },
    )
