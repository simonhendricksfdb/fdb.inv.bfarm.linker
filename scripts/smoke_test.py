from pathlib import Path

from playwright.sync_api import (
    TimeoutError as PlaywrightTimeoutError,
    expect,
    sync_playwright,
)


BFARM_URL = "https://portal.bfarm.de/amguifree/am/search.xhtml"

PZN_INPUT_SELECTOR = (
    '[id="searchForm:searchInputsComponent:searchRows:0:searchTerm"]'
)

ACCEPT_LINK_TEXT = "Akzeptieren und weiter zur Recherche"


def main() -> None:
    screenshot_path = Path("scripts/bfarm_smoke_failure.png")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=False,
            slow_mo=100,
        )

        context = browser.new_context(locale="de-DE")
        page = context.new_page()
        page.set_default_timeout(60_000)

        try:
            print("Opening BfArM...")

            page.goto(
                BFARM_URL,
                wait_until="load",
                timeout=60_000,
            )

            accept_link = page.get_by_role(
                "link",
                name=ACCEPT_LINK_TEXT,
                exact=True,
            )

            pzn_input = page.locator(PZN_INPUT_SELECTOR)

            # BfArM may show either:
            # 1. the terms page; or
            # 2. the search page if terms were already accepted.
            entry_control = accept_link.or_(pzn_input).first

            expect(entry_control).to_be_visible(
                timeout=60_000,
            )

            if accept_link.is_visible():
                print("Accepting BfArM terms...")

                accept_link.click()

                # The terms link navigates to the search page.
                page.wait_for_url(
                    "**/search.xhtml",
                    wait_until="domcontentloaded",
                    timeout=60_000,
                )

            expect(pzn_input).to_be_visible(
                timeout=60_000,
            )

            print("SUCCESS: BfArM search page loaded.")
            print(f"Page title: {page.title()}")
            print(f"Current URL: {page.url}")

            page.wait_for_timeout(3000)

        except PlaywrightTimeoutError:
            print("ERROR: BfArM page did not reach the expected state.")
            print(f"Current URL: {page.url}")
            print(f"Page title: {page.title()}")

            page.screenshot(
                path=str(screenshot_path),
                full_page=True,
            )

            print(f"Failure screenshot: {screenshot_path}")
            raise

        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    main()
