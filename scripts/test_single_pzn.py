import json

from bfarm_linker.client import BfarmClient


TEST_PZN = "19844539"


def main() -> None:
    print(f"Searching BfArM for exact PZN {TEST_PZN}...")

    with BfarmClient(
        headless=False,
        pause_between_searches_ms=0,
    ) as client:
        result = client.search_pzn(TEST_PZN)

        print(
            json.dumps(
                result,
                ensure_ascii=False,
                indent=2,
            )
        )

        client.page.wait_for_timeout(3000)


if __name__ == "__main__":
    main()
