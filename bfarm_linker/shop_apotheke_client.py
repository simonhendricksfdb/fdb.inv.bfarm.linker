from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)


SHOP_APOTHEKE_PZN_URL = (
    "https://www.shop-apotheke.com/arzneimittel/{pzn}"
)


class ShopApothekeClient:
    """Deterministic browser client for Shop Apotheke PZN lookups."""

    def __init__(
        self,
        *,
        headless: bool = True,
        timeout_ms: int = 60_000,
        pause_between_requests_ms: int = 750,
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

    def __enter__(self) -> "ShopApothekeClient":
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
                "The Shop Apotheke browser session "
                "has not been started."
            )

        return self._page

    def lookup_pzn(self, pzn: str) -> dict[str, Any]:
        if not re.fullmatch(r"\d{8}", pzn):
            raise ValueError(
                f"PZN must contain exactly eight digits: {pzn!r}"
            )

        requested_url = SHOP_APOTHEKE_PZN_URL.format(
            pzn=pzn
        )

        try:
            response = self.page.goto(
                requested_url,
                wait_until="domcontentloaded",
                timeout=self.timeout_ms,
            )

            self._handle_cookie_banner()
            self._wait_for_result(pzn)

            body_text = self.page.locator("body").inner_text()

            if self._is_product_error_page(body_text):
                result = {
                    "pzn": pzn,
                    "lookup_status": "PRODUCT_PAGE_ERROR",
                    "requested_url": requested_url,
                    "resolved_url": self.page.url,
                    "http_status": (
                        response.status
                        if response is not None
                        else None
                    ),
                    "page_title": self.page.title(),
                    "retrieved_at": datetime.now(
                        timezone.utc
                    ).isoformat(),
                }

                if self.pause_between_requests_ms > 0:
                    self.page.wait_for_timeout(
                        self.pause_between_requests_ms
                    )

                return result

            displayed_pzn = self._extract_displayed_pzn(
                body_text
            )
            pack_size_text = self._extract_pack_size(
                body_text=body_text,
                displayed_pzn=displayed_pzn,
                page_title=self.page.title(),
            )
            product_name = self._extract_product_name()

            status_code = (
                response.status
                if response is not None
                else None
            )

            result = {
                "pzn": pzn,
                "lookup_status": (
                    "FOUND"
                    if displayed_pzn == pzn
                    and pack_size_text
                    else "PZN_OR_PACK_NOT_VERIFIED"
                ),
                "requested_url": requested_url,
                "resolved_url": self.page.url,
                "http_status": status_code,
                "displayed_pzn": displayed_pzn,
                "pzn_verified": displayed_pzn == pzn,
                "product_name": product_name,
                "package_size_text": pack_size_text,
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

    def _handle_cookie_banner(self) -> None:
        """
        Dismiss the Shop Apotheke cookie banner when present.

        Prefer technically necessary cookies so the lookup does not
        opt into optional tracking.
        """

        button_names = (
            "Nur technisch Notwendige",
            "Only technically necessary",
            "Alle ablehnen",
            "Reject all",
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

    @staticmethod
    def _is_product_error_page(body_text: str) -> bool:
        normalised = " ".join(body_text.split()).lower()

        error_signals = (
            "entschuldigung!",
            "seite nicht gefunden",
            "produkt nicht gefunden",
            "leider ist ein fehler aufgetreten",
            "something went wrong",
            "page not found",
        )

        return any(
            signal in normalised
            for signal in error_signals
        )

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

                    const hasPzn =
                        text.includes("PZN") &&
                        text.includes(pzn);

                    const looksUnavailable =
                        text.includes("Seite nicht gefunden") ||
                        text.includes("Produkt nicht gefunden") ||
                        text.includes("Entschuldigung!") ||
                        text.includes(
                            "Leider ist ein Fehler aufgetreten"
                        );

                    return hasPzn || looksUnavailable;
                }
                """,
                arg=pzn,
                timeout=self.timeout_ms,
            )

        except PlaywrightTimeoutError as error:
            raise PlaywrightTimeoutError(
                "Timed out waiting for Shop Apotheke "
                f"result for PZN {pzn}."
            ) from error

    @staticmethod
    def _extract_displayed_pzn(
        body_text: str,
    ) -> str | None:
        patterns = (
            r"\bPZN\s*[:\n]\s*(\d{8})\b",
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
        Extract the selected product pack size.

        Shop Apotheke may expose it:
        - next to the Packungsgröße label;
        - elsewhere in the product detail text; or
        - in the HTML page title.
        """

        if not displayed_pzn:
            return None

        number = r"\d+(?:[.,]\d+)?"
        unit = (
            r"(?:St(?:ück)?|ml|l|µl|mg|g|kg|µg|"
            r"Dosen?|Ampullen?|Beutel|Flaschen?|"
            r"Spritzen?|Pens?|Patronen?|Pflaster)"
        )

        pack_pattern = re.compile(
            rf"(?P<pack>"
            rf"(?:{number}\s*[x×]\s*)*"
            rf"{number}\s*{unit}"
            rf")",
            flags=re.IGNORECASE,
        )

        # First preference: a value associated with Packungsgröße.
        labelled_patterns = (
            re.compile(
                rf"Packungsgröße\s*[:\n]?\s*"
                rf"(?P<pack>(?:{number}\s*[x×]\s*)*"
                rf"{number}\s*{unit})",
                flags=re.IGNORECASE,
            ),
            re.compile(
                rf"Packungsgr(?:ö|oe)sse\s*[:\n]?\s*"
                rf"(?P<pack>(?:{number}\s*[x×]\s*)*"
                rf"{number}\s*{unit})",
                flags=re.IGNORECASE,
            ),
        )

        for pattern in labelled_patterns:
            match = pattern.search(body_text)

            if match:
                return re.sub(
                    r"\s*[x×]\s*",
                    " x ",
                    match.group("pack").strip(),
                    flags=re.IGNORECASE,
                )

        lines = [
            line.strip()
            for line in body_text.splitlines()
            if line.strip()
        ]

        pzn_indexes = [
            index
            for index, line in enumerate(lines)
            if displayed_pzn in line
        ]

        # Search a window on both sides of each displayed PZN.
        for pzn_index in pzn_indexes:
            start = max(0, pzn_index - 30)
            end = min(len(lines), pzn_index + 31)

            for line in lines[start:end]:
                match = pack_pattern.fullmatch(line)

                if match:
                    return re.sub(
                        r"\s*[x×]\s*",
                        " x ",
                        match.group("pack").strip(),
                        flags=re.IGNORECASE,
                    )

        # Reliable fallback: product titles often contain the exact
        # selected pack immediately before "mit dem E-Rezept".
        title_match = re.search(
            rf"(?P<pack>"
            rf"(?:{number}\s*[x×]\s*)*"
            rf"{number}\s*{unit}"
            rf")"
            rf"(?=\s+mit\s+dem\s+E-Rezept|\s*[–-]\s*Shop)",
            page_title,
            flags=re.IGNORECASE,
        )

        if title_match:
            return re.sub(
                r"\s*[x×]\s*",
                " x ",
                title_match.group("pack").strip(),
                flags=re.IGNORECASE,
            )

        return None

    def _extract_product_name(self) -> str | None:
        heading = self.page.locator("h1").first

        if heading.count() == 0:
            return None

        value = heading.inner_text().strip()

        return value or None
