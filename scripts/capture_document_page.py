from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from bfarm_linker.client import BfarmClient


PZN = "19844539"
OUTPUT_DIRECTORY = Path("fixtures/bfarm") / PZN


def get_document_url(client: BfarmClient) -> str:
    links = client.page.locator(
        'a[href*="/amguifree/am/docoutput/jpadocdisplay.xhtml"]'
    )

    if links.count() == 0:
        raise RuntimeError(
            "No BfArM document-output link was found."
        )

    href = links.first.get_attribute("href")

    if not href:
        raise RuntimeError(
            "The BfArM document-output link had no href."
        )

    return links.first.evaluate(
        "(link) => link.href"
    )


def extract_global_document_id(document_url: str) -> str:
    query = parse_qs(
        urlparse(document_url).query
    )

    values = query.get("globalDocId")

    if not values or not values[0]:
        raise RuntimeError(
            "The document URL did not contain globalDocId."
        )

    return values[0]


def extract_pharmaceutical_organisations(
    detail_page,
) -> dict:
    organisations = detail_page.locator(
        "h3, h4"
    ).evaluate_all(
        """
        headings => {
            const normalise = value =>
                (value || "")
                    .replace(/\\s+/g, " ")
                    .trim();

            const output = [];
            let insideOrganisationSection = false;

            for (const heading of headings) {
                const tag = heading.tagName.toUpperCase();
                const headingText = normalise(
                    heading.innerText
                );

                if (tag === "H3") {
                    insideOrganisationSection =
                        headingText ===
                        "Pharmazeutische Unternehmer";
                    continue;
                }

                if (
                    tag !== "H4"
                    || !insideOrganisationSection
                ) {
                    continue;
                }

                let sibling = heading.nextElementSibling;

                while (
                    sibling
                    && sibling.tagName.toUpperCase() !== "H3"
                    && sibling.tagName.toUpperCase() !== "H4"
                    && sibling.tagName.toUpperCase() !== "TABLE"
                ) {
                    sibling = sibling.nextElementSibling;
                }

                if (
                    !sibling
                    || sibling.tagName.toUpperCase() !== "TABLE"
                ) {
                    continue;
                }

                const fields = {};

                for (const row of sibling.rows) {
                    const cells = Array.from(row.cells);

                    if (cells.length < 2) {
                        continue;
                    }

                    const label = normalise(
                        cells[0].innerText
                    );
                    const value = normalise(
                        cells[1].innerText
                    );

                    if (label) {
                        fields[label] =
                            value && value !== "-"
                                ? value
                                : null;
                    }
                }

                output.push({
                    role_label: headingText,
                    fields
                });
            }

            return output;
        }
        """
    )

    role_key_map = {
        "Zulassungsinhaber*": "authorisation_holders",
        "Zulassungsinhaber": "authorisation_holders",
        "Hersteller Endfreigabe": (
            "batch_release_manufacturers"
        ),
        "Wirkstoffherstellung": (
            "active_substance_manufacturers"
        ),
    }

    result = {
        "source": "AMICE",
        "organisations_by_role": {},
        "authorisation_holders": [],
        "batch_release_manufacturers": [],
        "active_substance_manufacturers": [],
    }

    for organisation in organisations:
        role_label = organisation["role_label"]
        fields = organisation["fields"]

        record = {
            "role_label": role_label,
            "pu_number": fields.get("PU-Nummer"),
            "name": fields.get("Name"),
            "street_address": fields.get(
                "Straße Hausnummer"
            ),
            "postal_code_and_city": fields.get(
                "PLZ Ort"
            ),
            "administrative_region": fields.get(
                "Regierungsbezirk"
            ),
            "federal_state": fields.get(
                "Bundesland"
            ),
            "country": fields.get("Land"),
            "raw_fields": fields,
        }

        result["organisations_by_role"].setdefault(
            role_label,
            [],
        ).append(record)

        role_key = role_key_map.get(role_label)

        if role_key:
            result[role_key].append(record)

    result["authorisation_holder_names"] = list(
        dict.fromkeys(
            record["name"]
            for record in result[
                "authorisation_holders"
            ]
            if record.get("name")
        )
    )

    result[
        "batch_release_manufacturer_names"
    ] = list(
        dict.fromkeys(
            record["name"]
            for record in result[
                "batch_release_manufacturers"
            ]
            if record.get("name")
        )
    )

    result[
        "active_substance_manufacturer_names"
    ] = list(
        dict.fromkeys(
            record["name"]
            for record in result[
                "active_substance_manufacturers"
            ]
            if record.get("name")
        )
    )

    return result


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

        if lookup["result_count"] != 1:
            raise RuntimeError(
                f"Expected one result, got "
                f"{lookup['result_count']}."
            )

        document_url = get_document_url(client)
        global_document_id = extract_global_document_id(
            document_url
        )

        detail_page = client.page.context.new_page()
        detail_page.set_default_timeout(60_000)

        try:
            detail_page.goto(
                document_url,
                wait_until="domcontentloaded",
                timeout=60_000,
            )

            detail_page.locator("body").wait_for(
                state="visible",
                timeout=60_000,
            )

            # Give JSF/PrimeFaces content a brief opportunity to finish.
            detail_page.wait_for_timeout(2_000)

            body_text = detail_page.locator(
                "body"
            ).inner_text()

            headings = detail_page.locator(
                "h1, h2, h3, h4, h5, h6"
            ).evaluate_all(
                """
                headings => headings.map((heading, index) => ({
                    index,
                    tag: heading.tagName,
                    text: (heading.innerText || "")
                        .replace(/\\s+/g, " ")
                        .trim(),
                    id: heading.id || null,
                    class_name: heading.className || null
                }))
                """
            )

            tables = detail_page.locator(
                "table"
            ).evaluate_all(
                """
                tables => tables.map((table, tableIndex) => ({
                    table_index: tableIndex,
                    id: table.id || null,
                    class_name: table.className || null,
                    caption: table.caption
                        ? (table.caption.innerText || "")
                            .replace(/\\s+/g, " ")
                            .trim()
                        : null,
                    rows: Array.from(table.rows).map(
                        (row, rowIndex) => ({
                            row_index: rowIndex,
                            cells: Array.from(row.cells).map(
                                (cell, cellIndex) => ({
                                    cell_index: cellIndex,
                                    tag: cell.tagName,
                                    text: (cell.innerText || "")
                                        .replace(/\\s+/g, " ")
                                        .trim(),
                                    colspan:
                                        cell.getAttribute("colspan"),
                                    rowspan:
                                        cell.getAttribute("rowspan"),
                                    class_name:
                                        cell.className || null
                                })
                            )
                        })
                    )
                }))
                """
            )

            table_inventory = []

            for table in tables:
                preview_rows = []

                for row in table["rows"][:8]:
                    preview_rows.append(
                        [
                            cell["text"]
                            for cell in row["cells"]
                        ]
                    )

                table_inventory.append(
                    {
                        "table_index": table["table_index"],
                        "id": table["id"],
                        "class_name": table["class_name"],
                        "row_count": len(table["rows"]),
                        "preview_rows": preview_rows,
                    }
                )

            organisations = (
                extract_pharmaceutical_organisations(
                    detail_page
                )
            )

            metadata = {
                "pzn": PZN,
                "document_url": document_url,
                "global_document_id": global_document_id,
                "page_url_after_navigation": detail_page.url,
                "page_title": detail_page.title(),
                "table_count": len(tables),
                "heading_count": len(headings),
            }

            (
                OUTPUT_DIRECTORY
                / "document_metadata.json"
            ).write_text(
                json.dumps(
                    metadata,
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            (
                OUTPUT_DIRECTORY
                / "document_headings.json"
            ).write_text(
                json.dumps(
                    headings,
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            (
                OUTPUT_DIRECTORY
                / "document_tables.json"
            ).write_text(
                json.dumps(
                    tables,
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            (
                OUTPUT_DIRECTORY
                / "document_table_inventory.json"
            ).write_text(
                json.dumps(
                    table_inventory,
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            (
                OUTPUT_DIRECTORY
                / "document_organisations.json"
            ).write_text(
                json.dumps(
                    organisations,
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            (
                OUTPUT_DIRECTORY
                / "document_body.txt"
            ).write_text(
                body_text,
                encoding="utf-8",
            )

            (
                OUTPUT_DIRECTORY
                / "document_page.html"
            ).write_text(
                detail_page.content(),
                encoding="utf-8",
            )

            detail_page.screenshot(
                path=str(
                    OUTPUT_DIRECTORY
                    / "document_page.png"
                ),
                full_page=True,
            )

            print(
                json.dumps(
                    {
                        "metadata": metadata,
                        "files_written": [
                            str(
                                OUTPUT_DIRECTORY
                                / "document_metadata.json"
                            ),
                            str(
                                OUTPUT_DIRECTORY
                                / "document_headings.json"
                            ),
                            str(
                                OUTPUT_DIRECTORY
                                / "document_tables.json"
                            ),
                            str(
                                OUTPUT_DIRECTORY
                                / "document_table_inventory.json"
                            ),
                            str(
                                OUTPUT_DIRECTORY
                                / "document_organisations.json"
                            ),
                            str(
                                OUTPUT_DIRECTORY
                                / "document_body.txt"
                            ),
                            str(
                                OUTPUT_DIRECTORY
                                / "document_page.html"
                            ),
                            str(
                                OUTPUT_DIRECTORY
                                / "document_page.png"
                            ),
                        ],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )

        finally:
            detail_page.close()


if __name__ == "__main__":
    main()
