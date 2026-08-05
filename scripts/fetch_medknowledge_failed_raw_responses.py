#!/usr/bin/env python3
"""Fetch raw completed Orkes responses that failed local export validation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from export_medknowledge_llm_rerank_results import (
    create_workflow_client,
    parse_model_result,
)


WORKFLOWS = {
    "MEDK-000568": "85172191-8ba7-11f1-906b-365f3f647621",
    "MEDK-000887": "53cfe17a-8ba8-11f1-8eb0-ca8a57af6552",
    "MEDK-000895": "58fccd36-8ba8-11f1-8eb0-ca8a57af6552",
    "MEDK-001293": "5bec7ebc-8ba9-11f1-8eb0-ca8a57af6552",
    "MEDK-001300": "606fcdf0-8ba9-11f1-8438-72aa0368e568",
}

OUTPUT = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "representative_2360/recovery_completed_5/"
    "medk_completed_5_raw_responses.jsonl"
)


def json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value

    if isinstance(value, dict):
        return {
            str(key): json_safe(child)
            for key, child in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [json_safe(child) for child in value]

    if hasattr(value, "to_dict"):
        return json_safe(value.to_dict())

    return str(value)


def main() -> int:
    client = create_workflow_client()
    rows = []

    for review_id, workflow_id in WORKFLOWS.items():
        workflow = client.get_workflow(
            workflow_id=workflow_id,
            include_tasks=True,
        )

        status = str(getattr(workflow, "status", "") or "")
        output = getattr(workflow, "output", None) or {}

        response = parse_model_result(
            output.get("review_result")
        )

        rows.append({
            "review_id": review_id,
            "workflow_id": workflow_id,
            "workflow_status": status,
            "finish_reason": output.get("finish_reason"),
            "token_used": output.get("token_used"),
            "prompt_tokens": output.get("prompt_tokens"),
            "completion_tokens": output.get("completion_tokens"),
            "response": json_safe(response),
            "raw_review_result": json_safe(
                output.get("review_result")
            ),
        })

        print(
            f"{review_id}: {status} "
            f"{response.get('judgement')} "
            f"{response.get('selected_candidate_id')}"
        )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                + "\n"
            )

    print(f"\nWrote: {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
