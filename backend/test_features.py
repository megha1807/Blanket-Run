import json
from datetime import datetime, timedelta, timezone

from app import handler
from bundles import claim_bundle, get_overview
from release_expired import release_expired
from seed import assign_demo_donor, assign_demo_owner, seed, seed_users


def call(method, path, body=None, token=None):
    event = {"requestContext": {"http": {"method": method}}, "rawPath": path, "headers": {}}
    if body is not None:
        event["body"] = json.dumps(body)
    if token:
        event["headers"]["Authorization"] = "Bearer " + token
    resp = handler(event)
    return resp["statusCode"], json.loads(resp["body"])


def sign_up(name, role, email=None):
    email = email or f"{name.lower()}@demo.test"
    status, body = call("POST", "/auth/signup",
                        {"name": name, "email": email, "password": "winter2026", "role": role})
    assert status == 200, body
    return body["token"], body["user"]


def backdate(bundles, bundle_id, hours):
    when = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    bundles.update_item(Key={"bundleId": bundle_id}, UpdateExpression="SET claimedAt = :t",
                        ExpressionAttributeValues={":t": when})


# ---- who added what ----

def test_bundles_and_requests_remember_who_added_them(tables, users):
    donor, d = sign_up("Meera", "donor")
    shelter, s = sign_up("Team", "shelter")
    call("POST", "/bundle/add", {"collectionPoint": "Temple", "area": "Paota", "itemType": "jackets", "quantity": 4}, donor)
    call("POST", "/request/add", {"shelterName": "New", "area": "Paota", "itemType": "jackets", "quantity": 6}, shelter)
    _, ov = call("GET", "/overview")
    bundle = next(b for p in ov["collectionPoints"] for b in p["bundles"])
    assert bundle["donorHandle"] == d["handle"]
    assert ov["requests"][0]["ownerHandle"] == s["handle"]


def test_claims_carry_the_donor_and_the_area(tables, users):
    bundles, requests = tables
    seed(bundles, requests)
    bundles.update_item(Key={"bundleId": "b01"}, UpdateExpression="SET donorHandle = :h",
                        ExpressionAttributeValues={":h": "Meera#abcd"})
    claim_bundle(bundles, "b01", "Asha#1111", "r1")
    claim = get_overview(bundles, requests)["claims"][0]
    assert claim["donorHandle"] == "Meera#abcd" and claim["area"] == "Ratanada"


# ---- a shelter can only change its own requests ----

def test_a_shelter_cannot_change_another_shelters_request(tables, users):
    alpha, _ = sign_up("Alpha", "shelter")
    beta, _ = sign_up("Beta", "shelter")
    _, body = call("POST", "/request/add", {"shelterName": "Alpha House", "area": "Paota",
                                            "itemType": "blankets", "quantity": 10}, alpha)
    rid = body["requestId"]
    status, resp = call("POST", "/request/update", {"requestId": rid, "quantityNeeded": 1}, beta)
    assert status == 403 and resp["error"] == "not_your_request"
    # marking it "no longer needed" is the same route, so it is protected too
    assert call("POST", "/request/update", {"requestId": rid, "quantityNeeded": 0}, beta)[0] == 403
    _, ov = call("GET", "/overview")
    assert ov["requests"][0]["quantityNeeded"] == 10
    assert call("POST", "/request/update", {"requestId": rid, "quantityNeeded": 3}, alpha)[0] == 200


def test_requests_with_no_owner_can_be_changed_by_any_shelter(tables, users):
    bundles, requests = tables
    seed(bundles, requests)
    shelter, _ = sign_up("Team", "shelter")
    assert call("POST", "/request/update", {"requestId": "r1", "quantityNeeded": 5}, shelter)[0] == 200


def test_unknown_request_is_still_a_404(tables, users):
    shelter, _ = sign_up("Team", "shelter")
    assert call("POST", "/request/update", {"requestId": "nope", "quantityNeeded": 5}, shelter)[0] == 404


def test_demo_accounts_own_the_demo_data(tables, users):
    bundles, requests = tables
    seed(bundles, requests)
    seed_users(users)
    assign_demo_owner(requests, users)
    assign_demo_donor(bundles, users)
    stranger, _ = sign_up("Other", "shelter")
    assert call("POST", "/request/update", {"requestId": "r1", "quantityNeeded": 5}, stranger)[1]["error"] == "not_your_request"
    _, login = call("POST", "/auth/login", {"email": "shelter@demo.test", "password": "winter2026"})
    assert call("POST", "/request/update", {"requestId": "r1", "quantityNeeded": 5}, login["token"])[0] == 200
    _, login = call("POST", "/auth/login", {"email": "donor@demo.test", "password": "winter2026"})
    _, ov = call("GET", "/overview")
    mine = [b for p in ov["collectionPoints"] for b in p["bundles"] if b["donorHandle"] == login["user"]["handle"]]
    assert sorted(b["bundleId"] for b in mine) == ["b01", "b04", "b07"]


# ---- stale claims are released ----

def test_claiming_records_the_time(tables):
    bundles, requests = tables
    seed(bundles, requests)
    claim_bundle(bundles, "b01", "Asha#1111", "r1")
    stamp = bundles.get_item(Key={"bundleId": "b01"})["Item"]["claimedAt"]
    assert abs((datetime.now(timezone.utc) - datetime.fromisoformat(stamp)).total_seconds()) < 60


def test_an_old_claim_goes_back_on_the_list(tables):
    bundles, requests = tables
    seed(bundles, requests)
    claim_bundle(bundles, "b01", "Asha#1111", "r1")
    bundles.update_item(Key={"bundleId": "b01"}, UpdateExpression="SET needsReview = :t",
                        ExpressionAttributeValues={":t": True})
    backdate(bundles, "b01", hours=5)
    assert release_expired(bundles, 3 * 3600) == {"ok": True, "released": 1}
    item = bundles.get_item(Key={"bundleId": "b01"})["Item"]
    assert item["status"] == "available" and item["needsReview"] is False
    assert "claimedBy" not in item and "requestId" not in item and "claimedAt" not in item
    ov = get_overview(bundles, requests)
    assert ov["claims"] == []
    ratanada = next(p for p in ov["collectionPoints"] if p["name"] == "Ratanada Community Hall")
    assert "b01" in [b["bundleId"] for b in ratanada["bundles"]]
    # and another volunteer can now claim it
    assert claim_bundle(bundles, "b01", "Ravi#2222", "r1")["ok"] is True


def test_recent_delivered_and_old_style_claims_are_left_alone(tables):
    bundles, requests = tables
    seed(bundles, requests)
    claim_bundle(bundles, "b01", "Asha#1111", "r1")                 # recent
    claim_bundle(bundles, "b02", "Asha#1111", "r1")                 # delivered
    backdate(bundles, "b02", hours=9)
    bundles.update_item(Key={"bundleId": "b02"}, UpdateExpression="SET #s = :d",
                        ExpressionAttributeNames={"#s": "status"}, ExpressionAttributeValues={":d": "delivered"})
    claim_bundle(bundles, "b03", "Asha#1111", "r1")                 # claimed before claimedAt existed
    bundles.update_item(Key={"bundleId": "b03"}, UpdateExpression="REMOVE claimedAt")
    assert release_expired(bundles, 3 * 3600)["released"] == 0
    statuses = {i["bundleId"]: i["status"] for i in bundles.scan()["Items"] if i["bundleId"] in ("b01", "b02", "b03")}
    assert statuses == {"b01": "claimed", "b02": "delivered", "b03": "claimed"}


def test_a_zero_limit_releases_every_open_claim(tables):
    bundles, requests = tables
    seed(bundles, requests)
    claim_bundle(bundles, "b01", "Asha#1111", "r1")
    claim_bundle(bundles, "b04", "Ravi#2222", "r4")
    later = datetime.now(timezone.utc) + timedelta(minutes=1)
    assert release_expired(bundles, 0, now=later)["released"] == 2
