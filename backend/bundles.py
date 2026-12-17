from datetime import datetime, timezone

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def claim_bundle(bundles_table, bundle_id, volunteer, request_id):
    try:
        bundles_table.update_item(
            Key={"bundleId": bundle_id},
            UpdateExpression="SET #s = :claimed, claimedBy = :v, requestId = :r, needsReview = :f",
            ConditionExpression="#s = :available",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":claimed": "claimed",
                ":available": "available",
                ":v": volunteer,
                ":r": request_id,
                ":f": False,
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
                ":r": new_request_id,
                ":f": False,
                ":claimed": "claimed",
                ":v": volunteer,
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
                ":delivered": "delivered",
                ":claimed": "claimed",
                ":v": volunteer,
                ":f": False,
            },
        )
        return {"ok": True}
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        return {"ok": False, "error": _why_failed(bundles_table, bundle_id)}
