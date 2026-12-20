import json
import os

import boto3
from botocore.exceptions import ClientError

from auth import login, public_user, read_token, signup
from bundles import (add_bundle, add_request, claim_bundle, get_overview,
                     mark_delivered, reassign_bundle, update_request)

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
}

ERROR_STATUS = {
    "not_found": 404,
    "request_not_found": 404,
    "already_claimed": 409,
    "not_claimed": 409,
    "email_taken": 409,
    "not_yours": 403,
    "not_your_request": 403,
    "wrong_role": 403,
    "login_required": 401,
    "invalid_credentials": 401,
}

# which account type may call which route
ROUTE_ROLE = {
    "/claim": "volunteer",
    "/redirect": "volunteer",
    "/delivered": "volunteer",
    "/request/update": "shelter",
    "/request/add": "shelter",
    "/bundle/add": "donor",
}


def _dynamo():
    return boto3.resource(
        "dynamodb",
        region_name=os.environ.get("TABLE_REGION", "ap-south-1"),
        endpoint_url=os.environ.get("DYNAMODB_ENDPOINT") or None,
    )


def get_tables():
    db = _dynamo()
    return (db.Table(os.environ.get("BUNDLES_TABLE", "Bundles")),
            db.Table(os.environ.get("REQUESTS_TABLE", "Requests")))


def get_users_table():
    return _dynamo().Table(os.environ.get("USERS_TABLE", "Users"))


def respond(status, body):
    return {"statusCode": status, "headers": HEADERS, "body": json.dumps(body)}


def from_result(result):
    if result.get("ok"):
        return respond(200, result)
    return respond(ERROR_STATUS.get(result.get("error"), 400), result)


def text(data, name):
    value = data.get(name)
    return value.strip() if isinstance(value, str) and value.strip() else None


def current_user(event):
    headers = {str(k).lower(): v for k, v in (event.get("headers") or {}).items()}
    value = headers.get("authorization", "")
    if not isinstance(value, str) or not value.lower().startswith("bearer "):
        return None
    return read_token(value[7:].strip())


def handler(event, context=None):
    method = (event.get("requestContext", {}).get("http", {}).get("method")
              or event.get("httpMethod") or "").upper()
    path = event.get("rawPath") or event.get("path") or ""

    if method == "OPTIONS":
        return respond(200, {})

    try:
        data = json.loads(event.get("body") or "{}")
    except ValueError:
        return respond(400, {"ok": False, "error": "bad_json"})
    if not isinstance(data, dict):
        return respond(400, {"ok": False, "error": "bad_json"})

    # accounts
    if path == "/auth/signup" and method == "POST":
        return from_result(signup(get_users_table(), data.get("name"), data.get("email"),
                                  data.get("password"), data.get("role")))
    if path == "/auth/login" and method == "POST":
        return from_result(login(get_users_table(), data.get("email"), data.get("password")))
    if path == "/auth/me" and method == "GET":
        user = current_user(event)
        if user is None:
            return respond(401, {"ok": False, "error": "login_required"})
        return respond(200, {"ok": True, "user": public_user(user)})

    bundles, requests = get_tables()

    if method == "GET" and path == "/overview":
        return respond(200, get_overview(bundles, requests))

    if method != "POST":
        return respond(404, {"ok": False, "error": "not_found"})

    # everything below needs a logged-in user of the right type
    needed_role = ROUTE_ROLE.get(path)
    user = None
    if needed_role:
        user = current_user(event)
        if user is None:
            return respond(401, {"ok": False, "error": "login_required"})
        if user.get("role") != needed_role:
            return respond(403, {"ok": False, "error": "wrong_role"})

    bundle_id = text(data, "bundleId")
    request_id = text(data, "requestId")

    if path == "/claim":
        if not (bundle_id and request_id):
            return respond(400, {"ok": False, "error": "missing_fields"})
        if "Item" not in requests.get_item(Key={"requestId": request_id}):
            return respond(404, {"ok": False, "error": "request_not_found"})
        return from_result(claim_bundle(bundles, bundle_id, user["handle"], request_id))

    if path == "/redirect":
        if not (bundle_id and request_id):
            return respond(400, {"ok": False, "error": "missing_fields"})
        return from_result(
            reassign_bundle(requests, bundles, bundle_id, user["handle"], request_id))

    if path == "/delivered":
        if not bundle_id:
            return respond(400, {"ok": False, "error": "missing_fields"})
        return from_result(mark_delivered(bundles, bundle_id, user["handle"]))

    if path == "/request/update":
        qty = data.get("quantityNeeded")
        if not request_id or isinstance(qty, bool) or not isinstance(qty, int) or qty < 0:
            return respond(400, {"ok": False, "error": "missing_fields"})
        existing = requests.get_item(Key={"requestId": request_id}).get("Item")
        if existing is None:
            return respond(404, {"ok": False, "error": "request_not_found"})
        owner = existing.get("ownerHandle")
        if owner and owner != user["handle"]:
            return respond(403, {"ok": False, "error": "not_your_request"})
        try:
            return respond(200, update_request(requests, bundles, request_id, qty))
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return respond(404, {"ok": False, "error": "request_not_found"})
            raise

    if path == "/bundle/add":
        return from_result(add_bundle(
            bundles, data.get("collectionPoint"), data.get("area"),
            data.get("itemType"), data.get("quantity"), donor=user["handle"]))

    if path == "/request/add":
        return from_result(add_request(
            requests, data.get("shelterName"), data.get("area"),
            data.get("itemType"), data.get("quantity"), owner=user["handle"]))

    return respond(404, {"ok": False, "error": "not_found"})
