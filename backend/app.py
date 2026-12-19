import json
import os

import boto3
from botocore.exceptions import ClientError

from bundles import (add_bundle, add_request, claim_bundle, get_overview,
                     mark_delivered, reassign_bundle, update_request)

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
}

ERROR_STATUS = {
    "not_found": 404,
    "request_not_found": 404,
    "already_claimed": 409,
    "not_claimed": 409,
    "not_yours": 403,
}


def get_tables():
    db = boto3.resource(
        "dynamodb",
        region_name=os.environ.get("TABLE_REGION", "ap-south-1"),
        endpoint_url=os.environ.get("DYNAMODB_ENDPOINT") or None,
    )
    return (db.Table(os.environ.get("BUNDLES_TABLE", "Bundles")),
            db.Table(os.environ.get("REQUESTS_TABLE", "Requests")))


def respond(status, body):
    return {"statusCode": status, "headers": HEADERS, "body": json.dumps(body)}


def from_result(result):
    if result.get("ok"):
        return respond(200, result)
    return respond(ERROR_STATUS.get(result.get("error"), 400), result)


def text(data, name):
    value = data.get(name)
    return value.strip() if isinstance(value, str) and value.strip() else None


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

    bundles, requests = get_tables()

    if method == "GET" and path == "/overview":
        return respond(200, get_overview(bundles, requests))

    if method != "POST":
        return respond(404, {"ok": False, "error": "not_found"})

    bundle_id = text(data, "bundleId")
    volunteer = text(data, "volunteer")
    request_id = text(data, "requestId")

    if volunteer and len(volunteer) > 50:
        return respond(400, {"ok": False, "error": "name_too_long"})

    if path == "/claim":
        if not (bundle_id and volunteer and request_id):
            return respond(400, {"ok": False, "error": "missing_fields"})
        if "Item" not in requests.get_item(Key={"requestId": request_id}):
            return respond(404, {"ok": False, "error": "request_not_found"})
        return from_result(claim_bundle(bundles, bundle_id, volunteer, request_id))

    if path == "/redirect":
        if not (bundle_id and volunteer and request_id):
            return respond(400, {"ok": False, "error": "missing_fields"})
        return from_result(
            reassign_bundle(requests, bundles, bundle_id, volunteer, request_id))

    if path == "/delivered":
        if not (bundle_id and volunteer):
            return respond(400, {"ok": False, "error": "missing_fields"})
        return from_result(mark_delivered(bundles, bundle_id, volunteer))

    if path == "/request/update":
        qty = data.get("quantityNeeded")
        if not request_id or isinstance(qty, bool) or not isinstance(qty, int) or qty < 0:
            return respond(400, {"ok": False, "error": "missing_fields"})
        try:
            return respond(200, update_request(requests, bundles, request_id, qty))
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return respond(404, {"ok": False, "error": "request_not_found"})
            raise

    if path == "/bundle/add":
        return from_result(add_bundle(
            bundles, data.get("collectionPoint"), data.get("area"),
            data.get("itemType"), data.get("quantity")))

    if path == "/request/add":
        return from_result(add_request(
            requests, data.get("shelterName"), data.get("area"),
            data.get("itemType"), data.get("quantity")))

    return respond(404, {"ok": False, "error": "not_found"})
