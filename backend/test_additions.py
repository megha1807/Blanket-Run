import json

import pytest

from app import handler
from bundles import add_bundle, add_request, get_overview
from seed import seed


def call(method, path, body=None):
    event = {"requestContext": {"http": {"method": method}}, "rawPath": path}
    if body is not None:
        event["body"] = json.dumps(body)
    resp = handler(event)
    return resp["statusCode"], json.loads(resp["body"])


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


@pytest.mark.parametrize("name,area,item,qty,error", [
    ("", "Paota", "blankets", 5, "invalid_name"),
    ("Shelter", "Paota", "pen", 5, "invalid_item"),
    ("Shelter", "Mars", "blankets", 5, "invalid_area"),
    ("Shelter", "Paota", "blankets", 0, "invalid_quantity"),
    ("Shelter", "Paota", "blankets", True, "invalid_quantity"),
])
def test_add_request_rejects_bad_input(tables, name, area, item, qty, error):
    _, requests = tables
    assert add_request(requests, name, area, item, qty) == {"ok": False, "error": error}
    assert requests.scan()["Items"] == []


def test_new_request_gets_nearby_suggestions(tables):
    bundles, requests = tables
    seed(bundles, requests)
    new_id = add_request(requests, "Paota Hostel", "Paota", "blankets", 10)["requestId"]
    ov = get_overview(bundles, requests)
    b04 = next(b for p in ov["collectionPoints"] for b in p["bundles"] if b["bundleId"] == "b04")
    assert new_id in b04["suggestedRequestIds"]


def test_overview_lists_form_options(tables):
    bundles, requests = tables
    ov = get_overview(bundles, requests)
    assert "Paota" in ov["options"]["areas"] and "blankets" in ov["options"]["items"]


def test_add_endpoints(tables):
    status, body = call("POST", "/bundle/add",
                        {"collectionPoint": "Temple", "area": "Paota", "itemType": "jackets", "quantity": 4})
    assert status == 200 and body["bundleId"].startswith("b-")
    status, body = call("POST", "/request/add",
                        {"shelterName": "New Shelter", "area": "Paota", "itemType": "jackets", "quantity": 6})
    assert status == 200 and body["requestId"].startswith("r-")
    status, body = call("POST", "/bundle/add",
                        {"collectionPoint": "Temple", "area": "Paota", "itemType": "pen", "quantity": 4})
    assert status == 400 and body["error"] == "invalid_item"


def test_reset_clears_added_items(tables):
    bundles, requests = tables
    seed(bundles, requests)
    add_bundle(bundles, "Temple", "Paota", "jackets", 4)
    seed(bundles, requests, reset=True)
    ids = [b["bundleId"] for b in bundles.scan()["Items"]]
    assert len(ids) == 10 and not any(i.startswith("b-") for i in ids)
