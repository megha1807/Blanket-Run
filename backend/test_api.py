import json

from app import handler
from auth import make_token
from seed import DEMO_PASSWORD, seed, seed_users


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


def test_signup_login_and_me(tables, users):
    token, user = sign_up("Asha", "volunteer")
    status, body = call("GET", "/auth/me", token=token)
    assert status == 200 and body["user"]["handle"] == user["handle"]
    status, body = call("POST", "/auth/login", {"email": "asha@demo.test", "password": "winter2026"})
    assert status == 200 and body["token"]
    assert call("POST", "/auth/login", {"email": "asha@demo.test", "password": "nope"})[0] == 401
    assert call("POST", "/auth/signup", {"name": "Asha", "email": "asha@demo.test",
                                         "password": "winter2026", "role": "donor"})[0] == 409
    assert call("POST", "/auth/signup", {"name": "X", "email": "bad", "password": "winter2026",
                                         "role": "donor"})[0] == 400
    assert call("GET", "/auth/me")[0] == 401
    assert call("GET", "/auth/me", token="garbage")[0] == 401


def test_overview_is_public(tables, users):
    bundles, requests = tables
    seed(bundles, requests)
    status, ov = call("GET", "/overview")
    assert status == 200 and len(ov["collectionPoints"]) == 3 and len(ov["requests"]) == 4


def test_actions_need_login(tables, users):
    bundles, requests = tables
    seed(bundles, requests)
    for path, body in [("/claim", {"bundleId": "b01", "requestId": "r1"}),
                       ("/redirect", {"bundleId": "b01", "requestId": "r1"}),
                       ("/delivered", {"bundleId": "b01"}),
                       ("/request/update", {"requestId": "r1", "quantityNeeded": 3}),
                       ("/request/add", {"shelterName": "S", "area": "Paota", "itemType": "jackets", "quantity": 2}),
                       ("/bundle/add", {"collectionPoint": "H", "area": "Paota", "itemType": "jackets", "quantity": 2})]:
        status, resp = call("POST", path, body)
        assert status == 401 and resp["error"] == "login_required", path


def test_each_account_type_can_only_use_its_own_routes(tables, users):
    bundles, requests = tables
    seed(bundles, requests)
    donor, _ = sign_up("Meera", "donor")
    volunteer, _ = sign_up("Asha", "volunteer")
    shelter, _ = sign_up("Team", "shelter")
    claim = {"bundleId": "b01", "requestId": "r1"}
    need = {"requestId": "r1", "quantityNeeded": 5}
    add = {"collectionPoint": "Hall", "area": "Paota", "itemType": "jackets", "quantity": 4}
    assert call("POST", "/claim", claim, donor)[1]["error"] == "wrong_role"
    assert call("POST", "/claim", claim, shelter)[0] == 403
    assert call("POST", "/request/update", need, volunteer)[0] == 403
    assert call("POST", "/request/update", need, donor)[0] == 403
    assert call("POST", "/bundle/add", add, volunteer)[0] == 403
    assert call("POST", "/bundle/add", add, shelter)[0] == 403
    assert call("POST", "/bundle/add", add, donor)[0] == 200
    assert call("POST", "/claim", claim, volunteer)[0] == 200
    assert call("POST", "/request/update", need, shelter)[0] == 200


def test_claim_uses_the_account_not_a_name_in_the_request(tables, users):
    bundles, requests = tables
    seed(bundles, requests)
    token, user = sign_up("Asha", "volunteer")
    status, _ = call("POST", "/claim", {"bundleId": "b01", "requestId": "r1",
                                         "volunteer": "Someone Else"}, token)
    assert status == 200
    assert bundles.get_item(Key={"bundleId": "b01"})["Item"]["claimedBy"] == user["handle"]


def test_two_volunteers_one_bundle_and_owner_only_actions(tables, users):
    bundles, requests = tables
    seed(bundles, requests)
    asha, _ = sign_up("Asha", "volunteer")
    ravi, _ = sign_up("Ravi", "volunteer")
    claim = {"bundleId": "b01", "requestId": "r1"}
    assert call("POST", "/claim", claim, asha)[0] == 200
    status, body = call("POST", "/claim", claim, ravi)
    assert status == 409 and body["error"] == "already_claimed"
    assert call("POST", "/delivered", {"bundleId": "b01"}, ravi)[1]["error"] == "not_yours"
    assert call("POST", "/redirect", {"bundleId": "b01", "requestId": "r3"}, ravi)[0] == 403
    assert call("POST", "/redirect", {"bundleId": "b01", "requestId": "r3"}, asha)[0] == 200
    assert call("POST", "/delivered", {"bundleId": "b01"}, asha)[0] == 200
    assert call("POST", "/delivered", {"bundleId": "b01"}, asha)[1]["error"] == "not_claimed"


def test_shelter_change_flags_claim_and_validation(tables, users):
    bundles, requests = tables
    seed(bundles, requests)
    asha, _ = sign_up("Asha", "volunteer")
    shelter, _ = sign_up("Team", "shelter")
    call("POST", "/claim", {"bundleId": "b01", "requestId": "r1"}, asha)
    status, body = call("POST", "/request/update", {"requestId": "r1", "quantityNeeded": 5}, shelter)
    assert status == 200 and body["flagged"] == 1
    assert call("POST", "/request/update", {"requestId": "r1", "quantityNeeded": -1}, shelter)[0] == 400
    assert call("POST", "/request/update", {"requestId": "nope", "quantityNeeded": 1}, shelter)[0] == 404
    _, ov = call("GET", "/overview")
    assert ov["claims"][0]["needsReview"] is True


def test_donor_and_shelter_add_forms(tables, users):
    donor, _ = sign_up("Meera", "donor")
    shelter, _ = sign_up("Team", "shelter")
    status, body = call("POST", "/bundle/add", {"collectionPoint": "Temple", "area": "Paota",
                                                 "itemType": "jackets", "quantity": 4}, donor)
    assert status == 200 and body["bundleId"].startswith("b-")
    assert call("POST", "/bundle/add", {"collectionPoint": "Temple", "area": "Paota",
                                         "itemType": "pen", "quantity": 4}, donor)[1]["error"] == "invalid_item"
    status, body = call("POST", "/request/add", {"shelterName": "New", "area": "Paota",
                                                  "itemType": "jackets", "quantity": 6}, shelter)
    assert status == 200 and body["requestId"].startswith("r-")


def test_expired_and_forged_tokens_are_refused(tables, users):
    bundles, requests = tables
    seed(bundles, requests)
    user = {"email": "a@b.co", "name": "Asha", "role": "volunteer", "handle": "Asha#1234"}
    expired = make_token(user, now=0)
    claim = {"bundleId": "b01", "requestId": "r1"}
    assert call("POST", "/claim", claim, expired)[0] == 401
    good = make_token(user)
    assert call("POST", "/claim", claim, good[:-3] + "abc")[0] == 401
    assert bundles.get_item(Key={"bundleId": "b01"})["Item"]["status"] == "available"


def test_bad_json_unknown_route_and_cors(tables, users):
    resp = handler({"requestContext": {"http": {"method": "POST"}}, "rawPath": "/claim", "body": "{oops"})
    assert resp["statusCode"] == 400
    assert call("GET", "/nothing")[0] == 404
    options = handler({"requestContext": {"http": {"method": "OPTIONS"}}, "rawPath": "/claim"})
    assert options["statusCode"] == 200
    assert "Authorization" in options["headers"]["Access-Control-Allow-Headers"]


def test_demo_accounts_can_log_in(tables, users):
    seed_users(users)
    seed_users(users)  # running it twice must not fail or duplicate
    for email, role in [("asha@demo.test", "volunteer"), ("shelter@demo.test", "shelter"),
                        ("donor@demo.test", "donor")]:
        status, body = call("POST", "/auth/login", {"email": email, "password": DEMO_PASSWORD})
        assert status == 200 and body["user"]["role"] == role
    assert len(users.scan()["Items"]) == 4
