import json
from pathlib import Path

from bfarm_linker.shop_apotheke_client import (
    ShopApothekeClient,
)


def main() -> None:
    pzn = "18457326"

    screenshot_path = Path(
        "scripts/shop_apotheke_smoke.png"
    )

    with ShopApothekeClient(
        headless=False,
        pause_between_requests_ms=0,
    ) as client:
        result = client.lookup_pzn(pzn)

        print(json.dumps(
            result,
            indent=2,
            ensure_ascii=False,
        ))

        client.page.screenshot(
            path=str(screenshot_path),
            full_page=True,
        )

        print()
        print(f"Screenshot: {screenshot_path}")

        if result.get("lookup_status") != "FOUND":
            raise RuntimeError(
                "Shop Apotheke smoke test did not "
                "produce a verified pack result."
            )


if __name__ == "__main__":
    main()
