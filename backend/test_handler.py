import json

from app import handler
from seed import seed


def call(method, path, body=None):
    event = {"requestContext": {"http": {"method": method}}, "rawPath": path}
    if body is not None:
        event["body"] = json.dumps(body)
    resp = handler(event)
    return resp["statusCode"], json.loads(resp["body"])


def test_overview_after_seed(tables):
    bundles, requests = tables
    seed(bundles, requests)
    status, ov = call("GET", "/overview")
    assert status == 200
    assert len(ov["collectionPoints"]) == 3
    assert len(ov["requests"]) == 4


def test_second_claim_gets_409(tables):
    bundles, requests = tables
    seed(bundles, requests)
    first = call("POST", "/claim", {"bundleId": "b01", "volunteer": "Asha", "requestId": "r1"})
    assert first[0] == 200
    status, body = call("POST", "/claim", {"bundleId": "b01", "volunteer": "Ravi", "requestId": "r1"})
    assert status == 409 and body["error"] == "already_claimed"


def test_claim_validation(tables):
    bundles, requests = tables
    seed(bundles, requests)
    assert call("POST", "/claim", {"bundleId": "b01"})[0] == 400
    status, body = call("POST", "/claim", {"bundleId": "b01", "volunteer": "Asha", "requestId": "zzz"})
    assert status == 404 and body["error"] == "request_not_found"


def test_full_flow_through_api(tables):
    bundles, requests = tables
    seed(bundles, requests)
    call("POST", "/claim", {"bundleId": "b01", "volunteer": "Asha", "requestId": "r1"})
    status, body = call("POST", "/request/update", {"requestId": "r1", "quantityNeeded": 5})
    assert status == 200 and body["flagged"] == 1
    _, ov = call("GET", "/overview")
    assert ov["claims"][0]["needsReview"] is True
    assert call("POST", "/redirect", {"bundleId": "b01", "volunteer": "Ravi", "requestId": "r3"})[0] == 403
    assert call("POST", "/redirect", {"bundleId": "b01", "volunteer": "Asha", "requestId": "r3"})[0] == 200
    assert call("POST", "/delivered", {"bundleId": "b01", "volunteer": "Asha"})[0] == 200


def test_update_missing_request(tables):
    bundles, requests = tables
    status, body = call("POST", "/request/update", {"requestId": "nope", "quantityNeeded": 3})
    assert status == 404 and body["error"] == "request_not_found"


def test_unknown_route(tables):
    assert call("GET", "/nothing")[0] == 404
