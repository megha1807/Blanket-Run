from bundles import claim_bundle


def add_bundle(bundles):
    bundles.put_item(Item={"bundleId": "b1", "status": "available", "quantity": 10, "needsReview": False})


def get(bundles, bid):
    return bundles.get_item(Key={"bundleId": bid})["Item"]


def test_claim_available(tables):
    bundles, _ = tables
    add_bundle(bundles)
    assert claim_bundle(bundles, "b1", "Asha", "r1")["ok"] is True
    item = get(bundles, "b1")
    assert item["status"] == "claimed" and item["claimedBy"] == "Asha"


def test_second_claim_fails(tables):
    bundles, _ = tables
    add_bundle(bundles)
    claim_bundle(bundles, "b1", "Asha", "r1")
    result = claim_bundle(bundles, "b1", "Ravi", "r1")
    assert result == {"ok": False, "error": "already_claimed"}
    assert get(bundles, "b1")["claimedBy"] == "Asha"


def test_missing_bundle(tables):
    bundles, _ = tables
    assert claim_bundle(bundles, "nope", "Asha", "r1")["error"] == "not_found"
