from __future__ import annotations

import json
from types import SimpleNamespace

from orchestration.handlers.bfarm_lookup_batch import bfarmLookupBatch


TEST_INPUT = {
    "records": [
        {
            "source_row": 1,
            "pzn": "19844539",
            "source_name": "ZONISAMID DESITIN 20MG/ML",
            "source_form": "SUSP",
            "source_pack_size": 250,
        },
        {
            "source_row": 2,
            "pzn": "11853384",
            "source_name": "ZONISAMID ARISTO 25MG",
            "source_form": "KAPS",
            "source_pack_size": 28,
        },
        {
            "source_row": 20,
            "pzn": "14016393",
            "source_name": "ZONEGRAN 50MG B",
            "source_form": "KAPS",
            "source_pack_size": 28,
        },
    ],
    "headless": False,
    "timeout_ms": 60_000,
    "pause_between_searches_ms": 500,
}


def main() -> None:
    fake_task = SimpleNamespace(
        input_data=TEST_INPUT,
    )

    result = bfarmLookupBatch(fake_task)

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
