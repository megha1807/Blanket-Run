from bundles import claim_bundle, update_request, reassign_bundle, mark_delivered


def seed(bundles, requests):
    for rid in ("r1", "r2"):
        requests.put_item(Item={"requestId": rid, "quantityNeeded": 20})
    bundles.put_item(Item={"bundleId": "b1", "status": "available",
                           "quantity": 10, "needsReview": False})


def get(bundles, bid):
    return bundles.get_item(Key={"bundleId": bid})["Item"]


def test_redirect_clears_flag_and_moves_bundle(tables):
    bundles, requests = tables
    seed(bundles, requests)
    claim_bundle(bundles, "b1", "Asha", "r1")
    update_request(requests, bundles, "r1", 5)
    assert get(bundles, "b1")["needsReview"] is True
    assert reassign_bundle(requests, bundles, "b1", "Asha", "r2")["ok"] is True
    item = get(bundles, "b1")
    assert item["requestId"] == "r2" and item["needsReview"] is False


def test_only_owner_can_redirect(tables):
    bundles, requests = tables
    seed(bundles, requests)
    claim_bundle(bundles, "b1", "Asha", "r1")
    result = reassign_bundle(requests, bundles, "b1", "Ravi", "r2")
    assert result == {"ok": False, "error": "not_yours"}
    assert get(bundles, "b1")["requestId"] == "r1"


def test_redirect_to_missing_request(tables):
    bundles, requests = tables
    seed(bundles, requests)
    claim_bundle(bundles, "b1", "Asha", "r1")
    result = reassign_bundle(requests, bundles, "b1", "Asha", "zzz")
    assert result["error"] == "request_not_found"


def test_deliver_once_by_owner_only(tables):
    bundles, requests = tables
    seed(bundles, requests)
    claim_bundle(bundles, "b1", "Asha", "r1")
    assert mark_delivered(bundles, "b1", "Ravi")["error"] == "not_yours"
    assert mark_delivered(bundles, "b1", "Asha")["ok"] is True
    assert get(bundles, "b1")["status"] == "delivered"
    assert mark_delivered(bundles, "b1", "Asha")["error"] == "not_claimed"
