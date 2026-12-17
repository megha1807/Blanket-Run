from bundles import claim_bundle, update_request


def seed(bundles, requests):
    requests.put_item(Item={"requestId": "r1", "quantityNeeded": 20})
    for bid in ("b1", "b2"):
        bundles.put_item(Item={"bundleId": bid, "status": "available",
                               "quantity": 10, "needsReview": False})


def get(table, key, value):
    return table.get_item(Key={key: value})["Item"]


def test_need_change_flags_claimed_bundle(tables):
    bundles, requests = tables
    seed(bundles, requests)
    claim_bundle(bundles, "b1", "Asha", "r1")
    result = update_request(requests, bundles, "r1", 10)
    assert result["flagged"] == 1
    assert get(bundles, "bundleId", "b1")["needsReview"] is True
    assert get(bundles, "bundleId", "b2")["needsReview"] is False
    assert get(requests, "requestId", "r1")["quantityNeeded"] == 10


def test_delivered_bundle_not_flagged(tables):
    bundles, requests = tables
    seed(bundles, requests)
    claim_bundle(bundles, "b1", "Asha", "r1")
    bundles.update_item(
        Key={"bundleId": "b1"},
        UpdateExpression="SET #s = :d",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":d": "delivered"},
    )
    assert update_request(requests, bundles, "r1", 10)["flagged"] == 0
