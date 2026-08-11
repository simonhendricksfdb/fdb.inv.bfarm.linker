from __future__ import annotations

import json

from bfarm_linker.client import BfarmClient


PZN = "19844539"


def main() -> None:
    with BfarmClient(
        headless=False,
        timeout_ms=60_000,
        pause_between_searches_ms=500,
    ) as client:
        lookup = client.search_pzn(PZN)

        if lookup["result_count"] != 1:
            raise RuntimeError(
                f"Expected one record, got "
                f"{lookup['result_count']}."
            )

        record = lookup["records"][0]

        document_url = record.get(
            "document_url"
        )
        global_document_id = record.get(
            "global_document_id"
        )

        if not document_url:
            raise RuntimeError(
                "The search record did not include "
                "a document URL."
            )

        document = client.get_document_output(
            document_url,
            global_document_id=(
                global_document_id
            ),
        )

        output = {
            "search_record": record,
            "product": document["product"],
            "pack_presentations": document[
                "pack_presentations"
            ],
            "regulatory": document[
                "regulatory"
            ],
            "organisations": document.get(
                "organisations"
            ),
            "provenance": document[
                "provenance"
            ],
        }

        print(
            json.dumps(
                output,
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
