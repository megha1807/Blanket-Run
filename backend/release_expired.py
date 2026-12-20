"""Release pickups that were claimed but never delivered.

If a volunteer claims a bundle and then disappears, the bundle would stay promised
forever. This puts claims older than the limit (3 hours by default) back on the
available list so another volunteer can take them.

Locally:     python release_expired.py            (3 hours)
             python release_expired.py 0          (release every open claim, for a demo)
In AWS:      handler() is written to be run by an EventBridge schedule (not set up here).
"""
import os
import sys
from datetime import datetime, timedelta, timezone

from botocore.exceptions import ClientError

from bundles import _scan_all

DEFAULT_LIMIT_SECONDS = 3 * 60 * 60


def release_expired(bundles_table, limit_seconds=DEFAULT_LIMIT_SECONDS, now=None):
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=limit_seconds)
    released = 0
    for item in _scan_all(bundles_table):
        if item.get("status") != "claimed" or not item.get("claimedAt"):
            continue
        try:
            claimed_at = datetime.fromisoformat(item["claimedAt"])
        except ValueError:
            continue
        if claimed_at >= cutoff:
            continue
        try:
            bundles_table.update_item(
                Key={"bundleId": item["bundleId"]},
                UpdateExpression="SET #s = :available, needsReview = :f REMOVE claimedBy, requestId, claimedAt",
                # only if it is still the same open claim (not delivered or re-claimed meanwhile)
                ConditionExpression="#s = :claimed AND claimedAt = :at",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":available": "available", ":claimed": "claimed",
                                           ":f": False, ":at": item["claimedAt"]},
            )
            released += 1
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
    return {"ok": True, "released": released}


def handler(event=None, context=None):
    from app import get_tables
    bundles, _ = get_tables()
    limit = int(os.environ.get("CLAIM_LIMIT_SECONDS", DEFAULT_LIMIT_SECONDS))
    return release_expired(bundles, limit)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        os.environ["CLAIM_LIMIT_SECONDS"] = sys.argv[1]
    print(handler())
