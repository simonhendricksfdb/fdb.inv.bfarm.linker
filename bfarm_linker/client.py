from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    TimeoutError as PlaywrightTimeoutError,
    expect,
    sync_playwright,
)


BFARM_URL = "https://portal.bfarm.de/amguifree/am/search.xhtml"

ACCEPT_LINK_TEXT = "Akzeptieren und weiter zur Recherche"

PZN_INPUT_SELECTOR = (
    '[id="searchForm:searchInputsComponent:searchRows:0:searchTerm"]'
)

SEARCH_FIELD_SELECTOR = (
    '[id="searchForm:searchInputsComponent:searchRows:0:searchField"]'
)

SEARCH_BUTTON_SELECTOR = (
    '[id="searchForm:searchInputsComponent:suchestarten"]'
)


@dataclass(frozen=True)
class BfarmRecord:
    drug_name: str
    drug_form: str
    licence_holder: str
    entry_number: str
    approval_number: str
    version: str


class BfarmClient:
    """Deterministic browser client for exact-PZN BfArM searches."""

    def __init__(
        self,
        *,
        headless: bool = True,
        timeout_ms: int = 60_000,
        pause_between_searches_ms: int = 300,
    ) -> None:
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.pause_between_searches_ms = pause_between_searches_ms

        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None

    def __enter__(self) -> "BfarmClient":
        self._playwright = sync_playwright().start()

        self._browser = self._playwright.chromium.launch(
            headless=self.headless,
        )

        self._context = self._browser.new_context(
            locale="de-DE",
        )

        self._page = self._context.new_page()
        self._page.set_default_timeout(self.timeout_ms)

        self.open_search_page()

        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        if self._context is not None:
            self._context.close()

        if self._browser is not None:
            self._browser.close()

        if self._playwright is not None:
            self._playwright.stop()

    @property
    def page(self) -> Page:
        if self._page is None:
            raise RuntimeError(
                "The BfArM browser session has not been started."
            )

        return self._page

    def open_search_page(self) -> None:
        """Open BfArM and accept the terms page when displayed."""

        self.page.goto(
            BFARM_URL,
            wait_until="load",
            timeout=self.timeout_ms,
        )

        accept_link = self.page.get_by_role(
            "link",
            name=ACCEPT_LINK_TEXT,
            exact=True,
        )

        pzn_input = self.page.locator(PZN_INPUT_SELECTOR)

        # BfArM can display either the terms page or the search page.
        entry_control = accept_link.or_(pzn_input).first

        expect(entry_control).to_be_visible(
            timeout=self.timeout_ms,
        )

        if accept_link.is_visible():
            accept_link.click()

            self.page.wait_for_url(
                "**/search.xhtml",
                wait_until="domcontentloaded",
                timeout=self.timeout_ms,
            )

        expect(pzn_input).to_be_visible(
            timeout=self.timeout_ms,
        )

    def search_pzn(self, pzn: str) -> dict[str, Any]:
        """Search one exact PZN and return compact structured data."""

        if not re.fullmatch(r"\d{8}", pzn):
            raise ValueError(
                f"PZN must contain exactly eight digits: {pzn!r}"
            )

        self.open_search_page()

        pzn_input = self.page.locator(PZN_INPUT_SELECTOR)
        search_field = self.page.locator(SEARCH_FIELD_SELECTOR)
        search_button = self.page.locator(SEARCH_BUTTON_SELECTOR)

        pzn_input.fill(pzn)
        search_field.select_option(value="PZN")
        search_button.click()

        self.page.wait_for_load_state(
            "domcontentloaded",
            timeout=self.timeout_ms,
        )

        self._wait_for_results(pzn)

        body_text = self.page.locator("body").inner_text()

        search_verified = (
            "Pharmazentralnummer" in body_text
            and pzn in body_text
        )

        result_count = self._extract_result_count(body_text)

        records = (
            self._extract_records()
            if result_count > 0
            else []
        )

        if self.pause_between_searches_ms > 0:
            self.page.wait_for_timeout(
                self.pause_between_searches_ms
            )

        return {
            "pzn": pzn,
            "search_verified": search_verified,
            "result_count": result_count,
            "records": records,
        }

    def _wait_for_results(self, pzn: str) -> None:
        """Wait until BfArM has rendered the current PZN result."""

        try:
            self.page.wait_for_function(
                """
                (pzn) => {
                    // During navigation, document.body can briefly be null.
                    const body = document.body;

                    if (!body) {
                        return false;
                    }

                    const text = body.innerText || "";

                    const correctSearch =
                        text.includes(`Pharmazentralnummer=${pzn}`) ||
                        (
                            text.includes("Pharmazentralnummer") &&
                            text.includes(pzn)
                        );

                    const hasResults =
                        text.includes("Gefundene Dokumente:");

                    const hasNoResults =
                        text.includes(
                            "Es wurden keine mit Ihrer Suchanfrage " +
                            "übereinstimmenden Dokumente gefunden."
                        );

                    return correctSearch && (hasResults || hasNoResults);
                }
                """,
                arg=pzn,
                timeout=self.timeout_ms,
            )

        except PlaywrightTimeoutError as error:
            raise RuntimeError(
                f"Timed out waiting for BfArM result for PZN {pzn}."
            ) from error

    @staticmethod
    def _extract_result_count(body_text: str) -> int:
        match = re.search(
            r"Gefundene Dokumente:\s*(\d+)",
            body_text,
            flags=re.IGNORECASE,
        )

        if match:
            return int(match.group(1))

        no_result_text = (
            "Es wurden keine mit Ihrer Suchanfrage "
            "übereinstimmenden Dokumente gefunden."
        )

        if no_result_text in body_text:
            return 0

        raise RuntimeError(
            "Could not determine the BfArM result count."
        )

    def _extract_records(self) -> list[dict[str, str]]:
        """Locate the BfArM results table and extract its records."""

        tables = self.page.locator("table")

        required_headers = (
            "Arzneimittelbezeichnung",
            "Darreichungsform",
            "Zulassungsinhaber",
            "Eingangsnummer",
            "Zul.-Nr./Reg.-Nr.",
            "Version",
        )

        for table_index in range(tables.count()):
            table = tables.nth(table_index)
            table_text = table.inner_text()

            if not all(
                header in table_text
                for header in required_headers
            ):
                continue

            records: list[dict[str, str]] = []
            rows = table.locator("tr")

            for row_index in range(rows.count()):
                cells = (
                    rows.nth(row_index)
                    .locator("td")
                    .all_inner_texts()
                )

                cells = [
                    cell.strip()
                    for cell in cells
                ]

                if len(cells) < 7:
                    continue

                record = BfarmRecord(
                    drug_name=cells[1],
                    drug_form=cells[2],
                    licence_holder=cells[3],
                    entry_number=cells[4],
                    approval_number=cells[5],
                    version=cells[6],
                )

                records.append(asdict(record))

            return records

        raise RuntimeError(
            "BfArM returned records, but the results table "
            "could not be located."
        )
