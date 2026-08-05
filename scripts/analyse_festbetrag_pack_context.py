from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path


REPOSITORY_ROOT = Path(
    __file__
).resolve().parents[1]

if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(
        0,
        str(REPOSITORY_ROOT),
    )


from bfarm_linker.festbetrag_pack_context import (  # noqa: E402
    classify_festbetrag_pack,
)
from bfarm_linker.reference_data import (  # noqa: E402
    load_dosage_forms,
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--dsv-jsonl",
        required=True,
        type=Path,
    )

    parser.add_argument(
        "--festbetraege-jsonl",
        required=True,
        type=Path,
    )

    parser.add_argument(
        "--output",
        required=True,
        type=Path,
    )

    return parser.parse_args()


def read_jsonl(path: Path):
    with path.open(
        "r",
        encoding="utf-8",
    ) as input_file:
        for line_number, line in enumerate(
            input_file,
            start=1,
        ):
            if not line.strip():
                continue

            try:
                yield json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Invalid JSON in {path} "
                    f"line {line_number}: {error}"
                ) from error


def main() -> int:
    args = parse_arguments()

    dosage_forms = load_dosage_forms()

    dsv_pzns = {
        record["pzn"]
        for record in read_jsonl(
            args.dsv_jsonl
        )
    }

    classification_counts: Counter[str] = (
        Counter()
    )

    matched_classification_counts: Counter[
        str
    ] = Counter()

    deterministic_form_counts: Counter[str] = (
        Counter()
    )

    contextual_form_counts: Counter[str] = (
        Counter()
    )

    fest_count = 0
    matched_count = 0

    for record in read_jsonl(
        args.festbetraege_jsonl
    ):
        fest_count += 1

        context = classify_festbetrag_pack(
            record,
            dosage_forms=dosage_forms,
        )

        classification = context[
            "classification"
        ]

        classification_counts[
            classification
        ] += 1

        form_code = record[
            "dosage_form_code"
        ]

        if classification == "DETERMINISTIC":
            deterministic_form_counts[
                form_code
            ] += 1
        else:
            contextual_form_counts[
                form_code
            ] += 1

        if record["pzn"] in dsv_pzns:
            matched_count += 1
            matched_classification_counts[
                classification
            ] += 1

    deterministic_matched = (
        matched_classification_counts[
            "DETERMINISTIC"
        ]
    )

    contextual_matched = (
        matched_classification_counts[
            "CONTEXT_ONLY"
        ]
    )

    report = {
        "dsv_pzn_count": len(dsv_pzns),
        "festbetraege_record_count": fest_count,
        "matched_pzn_count": matched_count,
        "dsv_without_festbetraege_count": (
            len(dsv_pzns) - matched_count
        ),
        "classification_counts": dict(
            classification_counts
        ),
        "matched_classification_counts": dict(
            matched_classification_counts
        ),
        "deterministic_dsv_coverage_count": (
            deterministic_matched
        ),
        "deterministic_dsv_coverage_percent": (
            deterministic_matched
            / len(dsv_pzns)
        ),
        "contextual_dsv_coverage_count": (
            contextual_matched
        ),
        "top_deterministic_form_codes": (
            deterministic_form_counts.most_common(
                30
            )
        ),
        "top_contextual_form_codes": (
            contextual_form_counts.most_common(
                30
            )
        ),
    }

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    args.output.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        f"DSV PZNs:                 "
        f"{len(dsv_pzns):,}"
    )
    print(
        f"Festbeträge matches:      "
        f"{matched_count:,}"
    )
    print(
        f"Deterministic pack data:  "
        f"{deterministic_matched:,}"
    )
    print(
        f"Context-only pack data:   "
        f"{contextual_matched:,}"
    )
    print(
        f"Deterministic DSV coverage: "
        f"{deterministic_matched / len(dsv_pzns):.1%}"
    )
    print(
        f"Report: {args.output}"
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
