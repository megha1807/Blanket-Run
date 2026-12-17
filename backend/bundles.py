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
