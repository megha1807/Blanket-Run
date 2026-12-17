import json

from bundles import claim_bundle, update_request, mark_delivered, get_overview


def seed(bundles, requests):
    requests.put_item(Item={"requestId": "r1", "shelterName": "Night Shelter A",
                            "area": "Ratanada", "itemType": "blankets", "quantityNeeded": 20})
    requests.put_item(Item={"requestId": "r2", "shelterName": "Paota Home",
                            "area": "Paota", "itemType": "jackets", "quantityNeeded": 5})
    for bid, cp, area, item, qty in [
        ("b1", "Hall", "Ratanada", "blankets", 12),
        ("b2", "Hall", "Ratanada", "blankets", 8),
        ("b3", "School", "Paota", "jackets", 5),
    ]:
        bundles.put_item(Item={"bundleId": bid, "collectionPoint": cp, "area": area,
                               "itemType": item, "quantity": qty,
                               "status": "available", "needsReview": False})


def point(ov, name):
    return next(p for p in ov["collectionPoints"] if p["name"] == name)


def request(ov, rid):
    return next(r for r in ov["requests"] if r["requestId"] == rid)


def test_stock_and_nearby_suggestions(tables):
    bundles, requests = tables
    seed(bundles, requests)
    ov = get_overview(bundles, requests)
    json.dumps(ov)  # fails if any Decimal slipped through
    assert point(ov, "Hall")["stock"] == {"blankets": 20}
    assert point(ov, "School")["stock"] == {"jackets": 5}
    b1 = next(b for b in point(ov, "Hall")["bundles"] if b["bundleId"] == "b1")
    assert b1["suggestedRequestIds"] == ["r1"]


def test_claim_and_delivery_update_numbers(tables):
    bundles, requests = tables
    seed(bundles, requests)
    claim_bundle(bundles, "b1", "Asha", "r1")
    ov = get_overview(bundles, requests)
    assert point(ov, "Hall")["stock"] == {"blankets": 8}
    assert request(ov, "r1")["covered"] == 12 and request(ov, "r1")["remaining"] == 8
    assert ov["claims"][0]["claimedBy"] == "Asha"
    assert ov["claims"][0]["shelterName"] == "Night Shelter A"
    mark_delivered(bundles, "b1", "Asha")
    ov = get_overview(bundles, requests)
    assert request(ov, "r1")["covered"] == 12
    assert ov["claims"][0]["status"] == "delivered"


def test_need_drop_shows_surplus_and_review_flag(tables):
    bundles, requests = tables
    seed(bundles, requests)
    claim_bundle(bundles, "b1", "Asha", "r1")
    update_request(requests, bundles, "r1", 10)
    ov = get_overview(bundles, requests)
    assert request(ov, "r1")["surplus"] == 2
    assert ov["claims"][0]["needsReview"] is True
