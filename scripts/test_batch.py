from __future__ import annotations

import json

from bfarm_linker.client import BfarmClient


TEST_PZNS = [
    "19844539",  # Expected result: Zonisamid Desitin
    "11853384",  # Expected result: Zonisamid Aristo
    "14016393",  # Previously returned no exact-PZN result
]


def main() -> None:
    results = []

    print(f"Processing {len(TEST_PZNS)} PZNs in one browser session...")

    with BfarmClient(
        headless=False,
        pause_between_searches_ms=500,
    ) as client:
        for position, pzn in enumerate(TEST_PZNS, start=1):
            print(f"[{position}/{len(TEST_PZNS)}] Searching PZN {pzn}...")

            try:
                result = client.search_pzn(pzn)

            except Exception as error:
                result = {
                    "pzn": pzn,
                    "search_verified": False,
                    "result_count": None,
                    "records": [],
                    "error": str(error),
                }

            results.append(result)

            print(
                f"  result_count={result.get('result_count')} "
                f"verified={result.get('search_verified')}"
            )

        client.page.wait_for_timeout(3000)

    print("\nCompact batch result:")
    print(
        json.dumps(
            results,
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
