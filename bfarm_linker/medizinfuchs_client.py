from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)


MEDIZINFUCHS_URL = "https://www.medizinfuchs.de/"


class MedizinfuchsClient:
    """Deterministic browser client for Medizinfuchs PZN lookups."""

    def __init__(
        self,
        *,
        headless: bool = True,
        timeout_ms: int = 60_000,
        pause_between_requests_ms: int = 1000,
    ) -> None:
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.pause_between_requests_ms = (
            pause_between_requests_ms
        )

        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None

    def __enter__(self) -> "MedizinfuchsClient":
        self._playwright = sync_playwright().start()

        self._browser = self._playwright.chromium.launch(
            headless=self.headless,
        )

        self._context = self._browser.new_context(
            locale="de-DE",
        )

        self._page = self._context.new_page()
        self._page.set_default_timeout(self.timeout_ms)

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
                "The Medizinfuchs browser session "
                "has not been started."
            )

        return self._page

    @staticmethod
    def build_lookup_url(pzn: str) -> str:
        query = urlencode({
            "params[search]": pzn,
            "params[search_cat]": "1",
        })

        return f"{MEDIZINFUCHS_URL}?{query}"

    def lookup_pzn(self, pzn: str) -> dict[str, Any]:
        if not re.fullmatch(r"\d{8}", pzn):
            raise ValueError(
                f"PZN must contain exactly eight digits: {pzn!r}"
            )

        requested_url = self.build_lookup_url(pzn)

        try:
            response = self.page.goto(
                requested_url,
                wait_until="domcontentloaded",
                timeout=self.timeout_ms,
            )

            self._handle_cookie_banner()
            self._wait_for_result(pzn)

            body_text = self.page.locator("body").inner_text()

            status_code = (
                response.status
                if response is not None
                else None
            )

            if status_code == 404:
                return self._failure_result(
                    pzn=pzn,
                    lookup_status="PRODUCT_PAGE_ERROR",
                    requested_url=requested_url,
                    http_status=status_code,
                )

            if self._is_error_page(body_text):
                return self._failure_result(
                    pzn=pzn,
                    lookup_status="PRODUCT_PAGE_ERROR",
                    requested_url=requested_url,
                    http_status=status_code,
                )

            displayed_pzn = self._extract_displayed_pzn(
                body_text
            )

            package_size_text = self._extract_pack_size(
                body_text=body_text,
                displayed_pzn=displayed_pzn,
                page_title=self.page.title(),
            )

            product_name = self._extract_product_name()

            active_ingredients = self._extract_active_ingredients(
                body_text
            )

            pzn_verified = displayed_pzn == pzn

            lookup_status = (
                "FOUND"
                if pzn_verified and package_size_text
                else "PZN_OR_PACK_NOT_VERIFIED"
            )

            result = {
                "pzn": pzn,
                "lookup_status": lookup_status,
                "requested_url": requested_url,
                "resolved_url": self.page.url,
                "http_status": status_code,
                "displayed_pzn": displayed_pzn,
                "pzn_verified": pzn_verified,
                "product_name": product_name,
                "package_size_text": package_size_text,
                "active_ingredients": active_ingredients,
                "page_title": self.page.title(),
                "retrieved_at": datetime.now(
                    timezone.utc
                ).isoformat(),
            }

        except PlaywrightTimeoutError as error:
            result = {
                "pzn": pzn,
                "lookup_status": "TIMEOUT",
                "requested_url": requested_url,
                "resolved_url": self.page.url,
                "error": str(error),
                "retrieved_at": datetime.now(
                    timezone.utc
                ).isoformat(),
            }

        if self.pause_between_requests_ms > 0:
            self.page.wait_for_timeout(
                self.pause_between_requests_ms
            )

        return result

    def _failure_result(
        self,
        *,
        pzn: str,
        lookup_status: str,
        requested_url: str,
        http_status: int | None,
    ) -> dict[str, Any]:
        return {
            "pzn": pzn,
            "lookup_status": lookup_status,
            "requested_url": requested_url,
            "resolved_url": self.page.url,
            "http_status": http_status,
            "page_title": self.page.title(),
            "retrieved_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

    def _handle_cookie_banner(self) -> None:
        button_names = (
            "Einstellungen & ablehnen",
            "Nur notwendige Cookies",
            "Alle ablehnen",
            "Ablehnen",
        )

        for name in button_names:
            button = self.page.get_by_role(
                "button",
                name=name,
                exact=True,
            )

            try:
                if button.count() > 0 and button.first.is_visible():
                    button.first.click()
                    self.page.wait_for_timeout(500)
                    return
            except Exception:
                continue

    def _wait_for_result(self, pzn: str) -> None:
        try:
            self.page.wait_for_function(
                """
                (pzn) => {
                    const body = document.body;

                    if (!body) {
                        return false;
                    }

                    const text = body.innerText || "";

                    const hasExactPzn =
                        text.includes(`PZN: ${pzn}`) ||
                        text.includes(
                            `PZN (Pharmazentralnummer): ${pzn}`
                        ) ||
                        (
                            text.includes("PZN") &&
                            text.includes(pzn)
                        );

                    const hasNoResult =
                        text.includes(
                            "Keine passenden Produkte gefunden"
                        ) ||
                        text.includes(
                            "keine Suchergebnisse"
                        ) ||
                        text.includes(
                            "Es wurden keine Produkte gefunden"
                        );

                    return hasExactPzn || hasNoResult;
                }
                """,
                arg=pzn,
                timeout=self.timeout_ms,
            )

        except PlaywrightTimeoutError as error:
            raise PlaywrightTimeoutError(
                "Timed out waiting for Medizinfuchs "
                f"result for PZN {pzn}."
            ) from error

    @staticmethod
    def _extract_active_ingredients(
        body_text: str,
    ) -> list[dict[str, Any]]:
        heading_match = re.search(
            r"Wirkstoffe\s*&\s*Inhaltsstoffe",
            body_text,
            flags=re.IGNORECASE,
        )

        if not heading_match:
            return []

        section = body_text[heading_match.end():]

        end_match = re.search(
            r"\n\s*(?:"
            r"Weitere Produkteigenschaften|"
            r"Produktinformationen|"
            r"Packungsgröße|"
            r"Anwendungsgebiete|"
            r"Dosierung|"
            r"Nebenwirkungen|"
            r"Gegenanzeigen|"
            r"Erfahrungsberichte|"
            r"Ähnliche Produkte|"
            r"Weitere Angebote|"
            r"Hersteller|"
            r"Anbieter|"
            r"Sitemap|"
            r"Informationen über Preisvergleichsportal|"
            r"Sicherheit\s*&\s*Vertrauen"
            r")\b",
            section,
            flags=re.IGNORECASE,
        )

        if end_match:
            section = section[:end_match.start()]

        lines = [
            re.sub(r"\s+", " ", line).strip()
            for line in section.splitlines()
            if line.strip()
        ]

        quantity_pattern = re.compile(
            r"^(?P<quantity>\d+(?:[.,]\d+)?)\s*"
            r"(?P<unit>µg|ug|mg|g|kg|ml|l|"
            r"I\.?E\.?|IE|mmol|mol|%)\b",
            flags=re.IGNORECASE,
        )

        ingredients: list[dict[str, Any]] = []

        index = 0

        while index < len(lines):
            name = lines[index]

            if re.search(
                r"(?:"
                r"^(?:Weitere Produkteigenschaften|Packungsgröße|"
                r"verschreibungspflichtiges Medikament|Hersteller|"
                r"Anbieter)|"
                r"\b(?:GmbH|GmbH\s*&\s*Co\.?\s*KG|AG|KG|Ltd\.?|"
                r"Pharma GmbH|Heilmittel GmbH)\b"
                r")",
                name,
                flags=re.IGNORECASE,
            ):
                index += 1
                continue

            if index + 1 >= len(lines):
                break

            quantity_line = lines[index + 1]
            match = quantity_pattern.match(quantity_line)

            if not match:
                index += 1
                continue

            quantity_text = match.group("quantity")

            ingredients.append({
                "name": name,
                "quantity": float(
                    quantity_text.replace(",", ".")
                ),
                "quantity_unit": match.group("unit"),
                "raw_quantity_text": quantity_line,
            })

            index += 2

        return ingredients

    @staticmethod
    def _extract_displayed_pzn(
        body_text: str,
    ) -> str | None:
        patterns = (
            r"\bPZN\s*:\s*(\d{8})\b",
            (
                r"\bPZN\s*\(Pharmazentralnummer\)"
                r"\s*:\s*(\d{8})\b"
            ),
            r"\bPZN\s+(\d{8})\b",
        )

        for pattern in patterns:
            match = re.search(
                pattern,
                body_text,
                flags=re.IGNORECASE,
            )

            if match:
                return match.group(1)

        return None

    @staticmethod
    def _extract_pack_size(
        *,
        body_text: str,
        displayed_pzn: str | None,
        page_title: str,
    ) -> str | None:
        """
        Extract only the explicitly presented package size.

        Medicinal strengths elsewhere in the page must not be treated
        as package-size evidence.
        """

        if not displayed_pzn:
            return None

        number = r"\d+(?:[.,]\d+)?"

        pack_unit = (
            r"(?:"
            r"Stk?\.?|Stück|"
            r"Pck\.?|Pack|Packung(?:en)?|"
            r"ml|l|µl|"
            r"mg|g|kg|µg|"
            r"Dosen?|"
            r"Ampullen?|"
            r"Beutel|"
            r"Flaschen?|"
            r"Spritzen?|"
            r"Pens?|"
            r"Patronen?|"
            r"Pflaster"
            r")"
        )

        pack_expression = (
            rf"(?:{number}\s*[x×]\s*)*"
            rf"{number}\s*{pack_unit}"
        )

        lines = [
            line.strip()
            for line in body_text.splitlines()
            if line.strip()
        ]

        label_patterns = (
            re.compile(
                r"^Packungsgrößen?\s*:?$",
                flags=re.IGNORECASE,
            ),
            re.compile(
                r"^Package sizes?\s*:?$",
                flags=re.IGNORECASE,
            ),
        )

        for index, line in enumerate(lines):
            if not any(
                pattern.fullmatch(line)
                for pattern in label_patterns
            ):
                continue

            for candidate in lines[index + 1:index + 10]:
                match = re.fullmatch(
                    rf"(?P<pack>{pack_expression})",
                    candidate,
                    flags=re.IGNORECASE,
                )

                if match:
                    return MedizinfuchsClient._normalise_pack_text(
                        match.group("pack")
                    )

        # Reliable fallback: the exact selected package size is often
        # included in parentheses in the browser page title.
        title_match = re.search(
            rf"\((?P<pack>{pack_expression})\)",
            page_title,
            flags=re.IGNORECASE,
        )

        if title_match:
            return MedizinfuchsClient._normalise_pack_text(
                title_match.group("pack")
            )

        return None

    @staticmethod
    def _normalise_pack_text(value: str) -> str:
        normalised = value.strip()

        normalised = re.sub(
            r"\s*[x×]\s*",
            " x ",
            normalised,
            flags=re.IGNORECASE,
        )

        normalised = re.sub(
            r"\bStk?\.?",
            "St",
            normalised,
            flags=re.IGNORECASE,
        )

        normalised = re.sub(
            r"\b(?:Pck\.?|Packung(?:en)?|Pack)\b",
            "Pack",
            normalised,
            flags=re.IGNORECASE,
        )

        normalised = re.sub(
            r"\s+",
            " ",
            normalised,
        )

        normalised = normalised.rstrip(".")

        return normalised.strip()

    def _extract_product_name(self) -> str | None:
        heading = self.page.locator("h1").first

        if heading.count() == 0:
            return None

        value = heading.inner_text().strip()

        return value or None

    @staticmethod
    def _is_error_page(body_text: str) -> bool:
        normalised = " ".join(
            body_text.split()
        ).lower()

        error_signals = (
            "keine passenden produkte gefunden",
            "keine suchergebnisse",
            "es wurden keine produkte gefunden",
            "seite nicht gefunden",
            "ein fehler ist aufgetreten",
        )

        return any(
            signal in normalised
            for signal in error_signals
        )
