from __future__ import annotations

import json
from pathlib import Path

from bfarm_linker.client import BfarmClient


PZN = "19844539"
OUTPUT_DIRECTORY = Path("fixtures/bfarm") / PZN


def main() -> None:
    OUTPUT_DIRECTORY.mkdir(
        parents=True,
        exist_ok=True,
    )

    with BfarmClient(
        headless=False,
        timeout_ms=60_000,
        pause_between_searches_ms=500,
    ) as client:
        lookup = client.search_pzn(PZN)

        page = client.page

        links = page.locator("a").evaluate_all(
            """
            links => links.map((link, index) => ({
                index,
                text: (link.innerText || "")
                    .replace(/\\s+/g, " ")
                    .trim(),
                href_attribute: link.getAttribute("href"),
                resolved_href: link.href || null,
                title: link.getAttribute("title"),
                onclick: link.getAttribute("onclick"),
                id: link.id || null,
                class_name: link.className || null
            }))
            """
        )

        relevant_links = [
            link
            for link in links
            if any(
                term in " ".join(
                    str(link.get(field) or "")
                    for field in (
                        "text",
                        "href_attribute",
                        "resolved_href",
                        "title",
                        "onclick",
                    )
                ).lower()
                for term in (
                    "jpadocdisplay",
                    "docoutput",
                    "fachinformation",
                    "smpc",
                    "produktinformation",
                )
            )
        ]

        (OUTPUT_DIRECTORY / "lookup.json").write_text(
            json.dumps(
                lookup,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        (OUTPUT_DIRECTORY / "all_links.json").write_text(
            json.dumps(
                links,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        (
            OUTPUT_DIRECTORY
            / "relevant_links.json"
        ).write_text(
            json.dumps(
                relevant_links,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        (
            OUTPUT_DIRECTORY
            / "search_result.html"
        ).write_text(
            page.content(),
            encoding="utf-8",
        )

        page.screenshot(
            path=str(
                OUTPUT_DIRECTORY
                / "search_result.png"
            ),
            full_page=True,
        )

        print(
            json.dumps(
                {
                    "lookup": lookup,
                    "relevant_links": relevant_links,
                    "files_written": [
                        str(
                            OUTPUT_DIRECTORY
                            / "lookup.json"
                        ),
                        str(
                            OUTPUT_DIRECTORY
                            / "all_links.json"
                        ),
                        str(
                            OUTPUT_DIRECTORY
                            / "relevant_links.json"
                        ),
                        str(
                            OUTPUT_DIRECTORY
                            / "search_result.html"
                        ),
                        str(
                            OUTPUT_DIRECTORY
                            / "search_result.png"
                        ),
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
