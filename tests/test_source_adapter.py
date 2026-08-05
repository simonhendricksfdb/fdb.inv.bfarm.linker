from bfarm_linker.source_adapter import (
    dsv_product_to_orkes_record,
)


def test_dsv_product_to_orkes_record() -> None:
    product = {
        "rmp_key": "00000135",
        "pzn": "00000135",
        "medicinal_product_name": "Acidum nitricum C6",
        "medicinal_product_form": {
            "put_short": "Globuli",
            "put_long": "Globuli",
            "name": "Streukügelchen",
            "term_id": "2350000063",
        },
        "pharmaceutical_products": [
            {
                "rpp_key": "00000135-1",
                "number": "1",
                "description": "Globuli",
                "substances": [
                    {
                        "rse_key": "00000135-1-1",
                        "name": "Acidum nitricum",
                        "strength": "C6",
                        "substance_id": "02123",
                        "rank": "1",
                    }
                ],
            }
        ],
    }

    result = dsv_product_to_orkes_record(
        product,
        source_row=1,
        snapshot_date="20260715",
    )

    assert result["source_row"] == 1
    assert result["source_snapshot"] == "20260715"
    assert result["source_type"] == "BFARM_REFERENCE_DSV"

    assert result["rmp_key"] == "00000135"
    assert result["pzn"] == "00000135"

    assert result["source_name"] == "Acidum nitricum C6"
    assert result["source_form"] == "Streukügelchen"
    assert result["source_form_id"] == "2350000063"

    assert len(result["source_pharmaceutical_products"]) == 1
    assert "source_pack_size" not in result
