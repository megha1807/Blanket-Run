import uuid
from datetime import datetime, timezone

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError


def now_iso():
    return datetime.now(timezone.utc).isoformat()


ITEMS = ["blankets", "jackets"]
AREAS = ["Ratanada", "Paota", "Sardarpura"]


def claim_bundle(bundles_table, bundle_id, volunteer, request_id):
    try:
        bundles_table.update_item(
            Key={"bundleId": bundle_id},
            UpdateExpression="SET #s = :claimed, claimedBy = :v, requestId = :r, needsReview = :f, claimedAt = :t",
            ConditionExpression="#s = :available",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":claimed": "claimed", ":available": "available",
                ":v": volunteer, ":r": request_id, ":f": False, ":t": now_iso(),
            },
        )
        return {"ok": True}
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        item = bundles_table.get_item(Key={"bundleId": bundle_id}).get("Item")
        if item is None:
            return {"ok": False, "error": "not_found"}
        return {"ok": False, "error": "already_claimed"}


def update_request(requests_table, bundles_table, request_id, new_quantity):
    requests_table.update_item(
        Key={"requestId": request_id},
        UpdateExpression="SET quantityNeeded = :q, updatedAt = :t",
        ConditionExpression="attribute_exists(requestId)",
        ExpressionAttributeValues={":q": new_quantity, ":t": now_iso()},
    )
    resp = bundles_table.query(
        IndexName="requestId-index",
        KeyConditionExpression=Key("requestId").eq(request_id),
    )
    flagged = 0
    for item in resp["Items"]:
        try:
            bundles_table.update_item(
                Key={"bundleId": item["bundleId"]},
                UpdateExpression="SET needsReview = :t",
                ConditionExpression="#s = :claimed",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":t": True, ":claimed": "claimed"},
            )
            flagged += 1
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
    return {"ok": True, "flagged": flagged}


def _why_failed(bundles_table, bundle_id):
    item = bundles_table.get_item(Key={"bundleId": bundle_id}).get("Item")
    if item is None:
        return "not_found"
    if item["status"] != "claimed":
        return "not_claimed"
    return "not_yours"


def reassign_bundle(requests_table, bundles_table, bundle_id, volunteer, new_request_id):
    if "Item" not in requests_table.get_item(Key={"requestId": new_request_id}):
        return {"ok": False, "error": "request_not_found"}
    try:
        bundles_table.update_item(
            Key={"bundleId": bundle_id},
            UpdateExpression="SET requestId = :r, needsReview = :f",
            ConditionExpression="#s = :claimed AND claimedBy = :v",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":r": new_request_id, ":f": False,
                ":claimed": "claimed", ":v": volunteer,
            },
        )
        return {"ok": True}
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        return {"ok": False, "error": _why_failed(bundles_table, bundle_id)}


def mark_delivered(bundles_table, bundle_id, volunteer):
    try:
        bundles_table.update_item(
            Key={"bundleId": bundle_id},
            UpdateExpression="SET #s = :delivered, needsReview = :f",
            ConditionExpression="#s = :claimed AND claimedBy = :v",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":delivered": "delivered", ":claimed": "claimed",
                ":v": volunteer, ":f": False,
            },
        )
        return {"ok": True}
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        return {"ok": False, "error": _why_failed(bundles_table, bundle_id)}


def _scan_all(table):
    resp = table.scan()
    items = resp["Items"]
    while "LastEvaluatedKey" in resp:
        resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
        items += resp["Items"]
    return items


def get_overview(bundles_table, requests_table):
    bundles = _scan_all(bundles_table)
    requests = _scan_all(requests_table)
    shelter_name = {r["requestId"]: r.get("shelterName") for r in requests}

    covered = {}
    for b in bundles:
        if b["status"] in ("claimed", "delivered") and b.get("requestId"):
            covered[b["requestId"]] = covered.get(b["requestId"], 0) + int(b["quantity"])

    request_view = []
    for r in requests:
        needed = int(r["quantityNeeded"])
        got = covered.get(r["requestId"], 0)
        request_view.append({
            "requestId": r["requestId"],
            "shelterName": r.get("shelterName"),
            "area": r.get("area"),
            "itemType": r.get("itemType"),
            "quantityNeeded": needed,
            "covered": got,
            "remaining": max(0, needed - got),
            "surplus": max(0, got - needed),
            "ownerHandle": r.get("ownerHandle"),
        })

    points = {}
    for b in bundles:
        name = b.get("collectionPoint", "Unknown")
        p = points.setdefault(
            name, {"name": name, "area": b.get("area"), "stock": {}, "bundles": []}
        )
        if b["status"] != "available":
            continue
        item, qty = b["itemType"], int(b["quantity"])
        p["stock"][item] = p["stock"].get(item, 0) + qty
        p["bundles"].append({
            "bundleId": b["bundleId"],
            "itemType": item,
            "quantity": qty,
            "donorHandle": b.get("donorHandle"),
            "suggestedRequestIds": [
                v["requestId"] for v in request_view
                if v["area"] == b.get("area") and v["itemType"] == item and v["remaining"] > 0
            ],
        })

    claims = [
        {
            "bundleId": b["bundleId"],
            "collectionPoint": b.get("collectionPoint"),
            "area": b.get("area"),
            "donorHandle": b.get("donorHandle"),
            "itemType": b.get("itemType"),
            "quantity": int(b["quantity"]),
            "claimedBy": b.get("claimedBy"),
            "requestId": b.get("requestId"),
            "shelterName": shelter_name.get(b.get("requestId")),
            "status": b["status"],
            "needsReview": bool(b.get("needsReview", False)),
        }
        for b in sorted(bundles, key=lambda x: x["bundleId"])
        if b["status"] in ("claimed", "delivered")
    ]

    return {
        "collectionPoints": sorted(points.values(), key=lambda p: p["name"]),
        "requests": sorted(request_view, key=lambda r: r["requestId"]),
        "claims": claims,
        "options": {"items": ITEMS, "areas": AREAS},
    }


def _clean_name(value):
    if not isinstance(value, str):
        return None
    value = " ".join(value.split())
    return value if 1 <= len(value) <= 60 else None


def _check(area, item_type, quantity):
    if item_type not in ITEMS:
        return "invalid_item"
    if area not in AREAS:
        return "invalid_area"
    if isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= 1000:
        return "invalid_quantity"
    return None


def add_bundle(bundles_table, collection_point, area, item_type, quantity, donor=None):
    name = _clean_name(collection_point)
    if name is None:
        return {"ok": False, "error": "invalid_name"}
    problem = _check(area, item_type, quantity)
    if problem:
        return {"ok": False, "error": problem}
    bundle_id = "b-" + uuid.uuid4().hex[:8]
    item = {"bundleId": bundle_id, "collectionPoint": name, "area": area,
            "itemType": item_type, "quantity": quantity,
            "status": "available", "needsReview": False}
    if donor:
        item["donorHandle"] = donor
    bundles_table.put_item(Item=item, ConditionExpression="attribute_not_exists(bundleId)")
    return {"ok": True, "bundleId": bundle_id}


def add_request(requests_table, shelter_name, area, item_type, quantity, owner=None):
    name = _clean_name(shelter_name)
    if name is None:
        return {"ok": False, "error": "invalid_name"}
    problem = _check(area, item_type, quantity)
    if problem:
        return {"ok": False, "error": problem}
    request_id = "r-" + uuid.uuid4().hex[:8]
    item = {"requestId": request_id, "shelterName": name, "area": area,
            "itemType": item_type, "quantityNeeded": quantity, "updatedAt": now_iso()}
    if owner:
        item["ownerHandle"] = owner
    requests_table.put_item(Item=item, ConditionExpression="attribute_not_exists(requestId)")
    return {"ok": True, "requestId": request_id}
