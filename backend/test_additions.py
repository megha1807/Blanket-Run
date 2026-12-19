import json

import pytest

from bundles import add_bundle, get_overview
from seed import seed


def test_added_bundle_shows_in_stock(tables):
    bundles, requests = tables
    seed(bundles, requests)
    result = add_bundle(bundles, "  Ratanada   Library ", "Ratanada", "blankets", 7)
    assert result["ok"] is True
    ov = get_overview(bundles, requests)
    library = next(p for p in ov["collectionPoints"] if p["name"] == "Ratanada Library")
    assert library["stock"] == {"blankets": 7}


@pytest.mark.parametrize("name,area,item,qty,error", [
    ("Hall", "Ratanada", "pen", 5, "invalid_item"),
    ("Hall", "Mars", "blankets", 5, "invalid_area"),
    ("Hall", "Ratanada", "blankets", 0, "invalid_quantity"),
    ("Hall", "Ratanada", "blankets", -3, "invalid_quantity"),
    ("Hall", "Ratanada", "blankets", "5", "invalid_quantity"),
    ("Hall", "Ratanada", "blankets", True, "invalid_quantity"),
    ("Hall", "Ratanada", "blankets", 5000, "invalid_quantity"),
    ("", "Ratanada", "blankets", 5, "invalid_name"),
    ("x" * 61, "Ratanada", "blankets", 5, "invalid_name"),
    (None, "Ratanada", "blankets", 5, "invalid_name"),
])
def test_add_bundle_rejects_bad_input(tables, name, area, item, qty, error):
    bundles, _ = tables
    assert add_bundle(bundles, name, area, item, qty) == {"ok": False, "error": error}
    assert bundles.scan()["Items"] == []
