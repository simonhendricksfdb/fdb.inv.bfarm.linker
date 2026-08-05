from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Build the consolidated 1,400-record MedKnowledge "
            "development corpus from the pilot and challenge runs."
        )
    )

    parser.add_argument(
        "--pilot-manifest",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--challenge-manifest",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--retry-manifest",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--orkes-output-dir",
        type=Path,
        default=Path("output/orkes"),
    )

    parser.add_argument(
        "--output",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--summary",
        type=Path,
        required=True,
    )

    return parser.parse_args()


def load_manifest(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]


def workflow_id(entry: dict[str, Any]) -> str:
    value = (
        entry.get("workflow_id")
        or entry.get("workflow_instance_id")
    )

    if not value:
        raise ValueError(
            f"Manifest entry has no workflow ID: {entry}"
        )

    return str(value)


def load_results(
    manifest_path: Path,
    output_dir: Path,
    cohort: str,
) -> list[dict[str, Any]]:
    results = []

    for entry in load_manifest(manifest_path):
        current_workflow_id = workflow_id(entry)

        path = (
            output_dir
            / f"bfarm_enriched_{current_workflow_id}.json"
        )

        if not path.exists():
            raise FileNotFoundError(
                f"Missing workflow output: {path}"
            )

        payload = json.loads(
            path.read_text(encoding="utf-8")
        )

        for result in payload.get("results", []):
            if not isinstance(result, dict):
                continue

            result_copy = dict(result)
            result_copy["_development_cohort"] = cohort
            result_copy["_workflow_id"] = current_workflow_id
            result_copy["_workflow_output"] = str(path)

            results.append(result_copy)

    return results


def main() -> int:
    args = parse_args()

    pilot_results = load_results(
        args.pilot_manifest,
        args.orkes_output_dir,
        "EXISTING_DEVELOPMENT_1000",
    )

    challenge_results = load_results(
        args.challenge_manifest,
        args.orkes_output_dir,
        "CHALLENGE_400",
    )

    retry_results = load_results(
        args.retry_manifest,
        args.orkes_output_dir,
        "CHALLENGE_RETRY",
    )

    retry_by_pzn = {
        str(result.get("pzn", "")).strip(): result
        for result in retry_results
        if str(result.get("pzn", "")).strip()
    }

    replacement_pzns = {
        "01880606",
    }

    records_by_pzn: dict[str, dict[str, Any]] = {}

    for result in pilot_results + challenge_results:
        pzn = str(result.get("pzn", "")).strip()

        if not pzn:
            raise ValueError(
                f"Result has no PZN: {result}"
            )

        if pzn in records_by_pzn:
            raise ValueError(
                f"Duplicate development PZN: {pzn}"
            )

        records_by_pzn[pzn] = result

    replaced = []

    for pzn in replacement_pzns:
        retry_result = retry_by_pzn.get(pzn)

        if retry_result is None:
            raise ValueError(
                f"Retry result not found for PZN {pzn}"
            )

        if pzn not in records_by_pzn:
            raise ValueError(
                f"Original result not found for PZN {pzn}"
            )

        original = records_by_pzn[pzn]

        replacement = dict(retry_result)
        replacement["_development_cohort"] = (
            original["_development_cohort"]
        )
        replacement["_replaced_original_workflow_id"] = (
            original["_workflow_id"]
        )
        replacement["_replacement_reason"] = (
            "Successful retry after transient BfArM "
            "document-output timeout."
        )

        records_by_pzn[pzn] = replacement
        replaced.append(pzn)

    records = sorted(
        records_by_pzn.values(),
        key=lambda item: (
            item["_development_cohort"],
            int(item.get("source_row", 0) or 0),
            str(item.get("pzn", "")),
        ),
    )

    status_counts = Counter(
        result.get("status", "MISSING_STATUS")
        for result in records
    )

    enrichment_counts = Counter(
        result.get(
            "enrichment_status",
            "MISSING_ENRICHMENT_STATUS",
        )
        for result in records
    )

    mapping_readiness_counts = Counter(
        result.get(
            "mapping_readiness",
            "MISSING_MAPPING_READINESS",
        )
        for result in records
    )

    eligible_count = sum(
        1
        for result in records
        if (
            result.get("status")
            == "VERIFIED_PZN_MATCH"
            and result.get("product_mapping_ready")
            is True
        )
    )

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with args.output.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for result in records:
            handle.write(
                json.dumps(
                    result,
                    ensure_ascii=False,
                )
                + "\n"
            )

    summary = {
        "pilot_results_loaded": len(
            pilot_results
        ),
        "challenge_results_loaded": len(
            challenge_results
        ),
        "retry_results_loaded": len(
            retry_results
        ),
        "development_records": len(records),
        "unique_pzns": len(records_by_pzn),
        "replaced_pzns": replaced,
        "verified_product_mapping_eligible": (
            eligible_count
        ),
        "status_counts": dict(
            sorted(status_counts.items())
        ),
        "enrichment_status_counts": dict(
            sorted(enrichment_counts.items())
        ),
        "mapping_readiness_counts": dict(
            sorted(mapping_readiness_counts.items())
        ),
    }

    args.summary.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        f"Pilot results loaded:          "
        f"{len(pilot_results):,}"
    )
    print(
        f"Challenge results loaded:      "
        f"{len(challenge_results):,}"
    )
    print(
        f"Retry results loaded:          "
        f"{len(retry_results):,}"
    )
    print(
        f"Development records:           "
        f"{len(records):,}"
    )
    print(
        f"Unique PZNs:                   "
        f"{len(records_by_pzn):,}"
    )
    print(
        f"Retry replacements:            "
        f"{len(replaced):,}"
    )
    print(
        f"Product-mapping eligible:      "
        f"{eligible_count:,}"
    )
    print(f"Output:                        {args.output}")
    print(f"Summary:                       {args.summary}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
