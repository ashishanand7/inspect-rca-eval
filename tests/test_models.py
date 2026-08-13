from __future__ import annotations

import json

from inspect_rca_eval.models import parse_prediction


def test_prediction_parser_accepts_exact_json_and_fences() -> None:
    answer = {
        "1": {
            "root cause component": "api-1",
            "root cause reason": "cpu contention",
        }
    }
    parsed = parse_prediction(f"```json\n{json.dumps(answer)}\n```", ["component", "reason"])
    assert parsed.format_valid
    assert parsed.root_causes[0].component == "api-1"


def test_prediction_parser_rejects_prose_noncontiguous_keys_and_extra_fields() -> None:
    assert not parse_prediction('Result: {"1": {}}').format_valid
    assert not parse_prediction('{"2": {}}').format_valid
    assert not parse_prediction(
        '{"1":{"root cause component":"api-1","root cause reason":"extra"}}',
        ["component"],
    ).format_valid
