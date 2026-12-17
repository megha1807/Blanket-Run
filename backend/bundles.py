from botocore.exceptions import ClientError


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
