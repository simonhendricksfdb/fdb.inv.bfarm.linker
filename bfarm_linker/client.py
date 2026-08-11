from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Locator,
    Page,
    Playwright,
    TimeoutError as PlaywrightTimeoutError,
    expect,
    sync_playwright,
)

from bfarm_linker.document_parser import (
    parse_document_tables,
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

DOCUMENT_LINK_SELECTOR = (
    'a[href*="/amguifree/am/docoutput/jpadocdisplay.xhtml"]'
)


@dataclass(frozen=True)
class BfarmRecord:
    drug_name: str
    drug_form: str
    licence_holder: str
    entry_number: str
    approval_number: str
    version: str
    document_url: str | None
    global_document_id: str | None


class BfarmClient:
    """Deterministic browser client for BfArM product searches."""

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

    @property
    def context(self) -> BrowserContext:
        if self._context is None:
            raise RuntimeError(
                "The BfArM browser context has not been started."
            )

        return self._context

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

        lookup = self._search(
            search_field_value="PZN",
            search_label="Pharmazentralnummer",
            search_term=pzn,
        )

        return {
            "pzn": pzn,
            **lookup,
        }

    def search_product_name(
        self,
        product_name: str,
    ) -> dict[str, Any]:
        """
        Search using the full Arzneimittelname supplied by the DSV.
        """

        cleaned_name = str(product_name or "").strip()

        if not cleaned_name:
            raise ValueError(
                "A product name is required for "
                "Arzneimittelname search."
            )

        lookup = self._search(
            search_field_value="MPD_NAME",
            search_label="Arzneimittelname",
            search_term=cleaned_name,
        )

        return {
            "product_name": cleaned_name,
            **lookup,
        }

    def _search(
        self,
        *,
        search_field_value: str,
        search_label: str,
        search_term: str,
    ) -> dict[str, Any]:
        """
        Run one BfArM search and parse the standard result table.
        """

        self.open_search_page()

        search_input = self.page.locator(
            PZN_INPUT_SELECTOR
        )
        search_field = self.page.locator(
            SEARCH_FIELD_SELECTOR
        )
        search_button = self.page.locator(
            SEARCH_BUTTON_SELECTOR
        )

        search_input.fill(search_term)
        search_field.select_option(
            value=search_field_value
        )
        search_button.click()

        self.page.wait_for_load_state(
            "domcontentloaded",
            timeout=self.timeout_ms,
        )

        self._wait_for_results(
            search_label=search_label,
            search_term=search_term,
        )

        body_text = self.page.locator(
            "body"
        ).inner_text()

        search_verified = (
            search_label in body_text
            and search_term in body_text
        )

        result_count = self._extract_result_count(
            body_text
        )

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
            "search_field": search_field_value,
            "search_label": search_label,
            "search_term": search_term,
            "search_verified": search_verified,
            "result_count": result_count,
            "records": records,
        }

    def get_document_output(
        self,
        document_url: str,
        *,
        global_document_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Open and parse one BfArM structured product-document record.

        A second page is used so the search page remains available for
        subsequent PZN searches.
        """

        if not document_url:
            raise ValueError(
                "A BfArM document URL is required."
            )

        if global_document_id is None:
            global_document_id = (
                self._extract_global_document_id(
                    document_url
                )
            )

        detail_page = self.context.new_page()
        detail_page.set_default_timeout(
            self.timeout_ms
        )

        try:
            detail_page.goto(
                document_url,
                wait_until="domcontentloaded",
                timeout=self.timeout_ms,
            )

            self._wait_for_document_output(
                detail_page
            )

            tables = self._extract_document_tables(
                detail_page
            )

            parsed_document = parse_document_tables(
                tables,
                document_url=document_url,
                global_document_id=(
                    global_document_id
                ),
            )

            parsed_document[
                "provenance"
            ]["retrieved_at"] = (
                datetime.now(
                    timezone.utc
                ).isoformat()
            )

            parsed_document[
                "provenance"
            ]["page_title"] = (
                detail_page.title()
            )

            return parsed_document

        finally:
            detail_page.close()

    def _wait_for_results(
        self,
        *,
        search_label: str,
        search_term: str,
    ) -> None:
        """Wait until BfArM has rendered the current search result."""

        try:
            self.page.wait_for_function(
                """
                ({searchLabel, searchTerm}) => {
                    // During navigation, document.body can briefly be null.
                    const body = document.body;

                    if (!body) {
                        return false;
                    }

                    const text = body.innerText || "";

                    const correctSearch =
                        text.includes(
                            `${searchLabel}=${searchTerm}`
                        ) ||
                        (
                            text.includes(searchLabel) &&
                            text.includes(searchTerm)
                        );

                    const hasResults =
                        text.includes("Gefundene Dokumente:");

                    const hasNoResults =
                        text.includes(
                            "Es wurden keine mit Ihrer Suchanfrage " +
                            "übereinstimmenden Dokumente gefunden."
                        );

                    return (
                        correctSearch &&
                        (hasResults || hasNoResults)
                    );
                }
                """,
                arg={
                    "searchLabel": search_label,
                    "searchTerm": search_term,
                },
                timeout=self.timeout_ms,
            )

        except PlaywrightTimeoutError as error:
            raise RuntimeError(
                "Timed out waiting for BfArM result for "
                f"{search_label} {search_term!r}."
            ) from error

    def _wait_for_document_output(
        self,
        page: Page,
    ) -> None:
        """
        Wait until the structured BfArM record is fully available.
        """

        try:
            page.wait_for_function(
                """
                () => {
                    const body = document.body;

                    if (!body) {
                        return false;
                    }

                    const text = body.innerText || "";

                    return (
                        text.includes("Eingangsnummer") &&
                        text.includes("Arzneimittelbezeichnung") &&
                        text.includes("Darreichungsform")
                    );
                }
                """,
                timeout=self.timeout_ms,
            )

        except PlaywrightTimeoutError as error:
            raise RuntimeError(
                "Timed out waiting for the BfArM "
                "document-output record."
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

    @staticmethod
    def _extract_global_document_id(
        document_url: str,
    ) -> str | None:
        query = parse_qs(
            urlparse(document_url).query
        )

        values = query.get("globalDocId")

        if not values:
            return None

        return values[0] or None

    def _extract_document_reference(
        self,
        row: Locator,
    ) -> tuple[str | None, str | None]:
        links = row.locator(
            DOCUMENT_LINK_SELECTOR
        )

        if links.count() == 0:
            return None, None

        resolved_url = links.first.evaluate(
            "(link) => link.href"
        )

        if not isinstance(
            resolved_url,
            str,
        ) or not resolved_url:
            return None, None

        global_document_id = (
            self._extract_global_document_id(
                resolved_url
            )
        )

        return (
            resolved_url,
            global_document_id,
        )

    def _extract_records(self) -> list[dict[str, Any]]:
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

            records: list[dict[str, Any]] = []
            rows = table.locator("tr")

            for row_index in range(rows.count()):
                row = rows.nth(row_index)

                cells = (
                    row.locator("td")
                    .all_inner_texts()
                )

                cells = [
                    cell.strip()
                    for cell in cells
                ]

                if len(cells) < 7:
                    continue

                (
                    document_url,
                    global_document_id,
                ) = self._extract_document_reference(
                    row
                )

                record = BfarmRecord(
                    drug_name=cells[1],
                    drug_form=cells[2],
                    licence_holder=cells[3],
                    entry_number=cells[4],
                    approval_number=cells[5],
                    version=cells[6],
                    document_url=document_url,
                    global_document_id=(
                        global_document_id
                    ),
                )

                records.append(asdict(record))

            return records

        raise RuntimeError(
            "BfArM returned records, but the results table "
            "could not be located."
        )

    @staticmethod
    def _extract_document_tables(
        page: Page,
    ) -> list[dict[str, Any]]:
        """
        Extract the complete table structure from a document-output page.

        Each table includes its nearest preceding heading where that
        heading occurs before any preceding table. This allows address
        tables with identical structures to be distinguished by AMIce
        role labels such as Zulassungsinhaber and Hersteller Endfreigabe.
        """

        return page.locator("table").evaluate_all(
            """
            tables => {
                const normalise = value =>
                    (value || "")
                        .replace(/\\s+/g, " ")
                        .trim();

                const findPrecedingHeading = table => {
                    let element = table.previousElementSibling;

                    while (element) {
                        const tag = element.tagName.toUpperCase();

                        if (
                            tag === "H1"
                            || tag === "H2"
                            || tag === "H3"
                            || tag === "H4"
                            || tag === "H5"
                            || tag === "H6"
                        ) {
                            return {
                                tag: tag,
                                text: normalise(
                                    element.innerText
                                ),
                                id: element.id || null,
                                class_name:
                                    element.className || null
                            };
                        }

                        if (tag === "TABLE") {
                            return null;
                        }

                        element = element.previousElementSibling;
                    }

                    return null;
                };

                return tables.map(
                    (table, tableIndex) => {
                        const rows = Array.from(
                            table.rows
                        ).map(
                            (row, rowIndex) => {
                                const cells = Array.from(
                                    row.cells
                                ).map(
                                    (cell, cellIndex) => ({
                                        cell_index: cellIndex,
                                        tag: cell.tagName,
                                        text: normalise(
                                            cell.innerText
                                        ),
                                        colspan:
                                            cell.getAttribute(
                                                "colspan"
                                            ),
                                        rowspan:
                                            cell.getAttribute(
                                                "rowspan"
                                            ),
                                        class_name:
                                            cell.className || null
                                    })
                                );

                                return {
                                    row_index: rowIndex,
                                    cells: cells
                                };
                            }
                        );

                        return {
                            table_index: tableIndex,
                            id: table.id || null,
                            class_name:
                                table.className || null,
                            caption: table.caption
                                ? normalise(
                                    table.caption.innerText
                                )
                                : null,
                            preceding_heading:
                                findPrecedingHeading(table),
                            rows: rows
                        };
                    }
                );
            }
            """
        )

