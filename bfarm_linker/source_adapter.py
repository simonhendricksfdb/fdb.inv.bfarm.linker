from __future__ import annotations

from typing import Any


def dsv_product_to_orkes_record(
    product: dict[str, Any],
    *,
    source_row: int,
    snapshot_date: str,
) -> dict[str, Any]:
    """
    Convert one nested BfArM DSV medicinal-product record into
    the input structure expected by the Orkes lookup worker.

    Pack fields are deliberately omitted because the supplied
    reference files do not provide a reliable general pack size.
    """

    medicinal_form = product.get("medicinal_product_form") or {}

    source_form = (
        medicinal_form.get("name")
        or medicinal_form.get("put_long")
        or medicinal_form.get("put_short")
        or ""
    )

    pzn = str(product.get("pzn") or "").strip()

    return {
        "source_row": source_row,
        "source_snapshot": snapshot_date,
        "source_type": "BFARM_REFERENCE_DSV",
        "rmp_key": product.get("rmp_key"),
        "pzn": pzn,
        "source_name": product.get("medicinal_product_name") or "",
        "source_form": source_form,
        "source_form_id": medicinal_form.get("term_id"),
        "source_pharmaceutical_products": (
            product.get("pharmaceutical_products") or []
        ),
    }