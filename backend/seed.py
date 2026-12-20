REQUESTS = [
    {"requestId": "r1", "shelterName": "Ratanada Night Shelter", "area": "Ratanada",
     "itemType": "blankets", "quantityNeeded": 30, "updatedAt": "2026-12-17T00:00:00+00:00"},
    {"requestId": "r2", "shelterName": "Paota Women's Shelter", "area": "Paota",
     "itemType": "jackets", "quantityNeeded": 15, "updatedAt": "2026-12-17T00:00:00+00:00"},
    {"requestId": "r3", "shelterName": "Sardarpura Rain Basera", "area": "Sardarpura",
     "itemType": "blankets", "quantityNeeded": 20, "updatedAt": "2026-12-17T00:00:00+00:00"},
    {"requestId": "r4", "shelterName": "Paota Night Shelter", "area": "Paota",
     "itemType": "blankets", "quantityNeeded": 25, "updatedAt": "2026-12-17T00:00:00+00:00"},
]

# (bundleId, collectionPoint, area, itemType, quantity)
BUNDLES = [
    ("b01", "Ratanada Community Hall", "Ratanada", "blankets", 12),
    ("b02", "Ratanada Community Hall", "Ratanada", "blankets", 10),
    ("b03", "Ratanada Community Hall", "Ratanada", "blankets", 6),
    ("b04", "Paota Govt School", "Paota", "blankets", 15),
    ("b05", "Paota Govt School", "Paota", "jackets", 8),
    ("b06", "Paota Govt School", "Paota", "jackets", 7),
    ("b07", "Sardarpura Temple Trust", "Sardarpura", "blankets", 10),
    ("b08", "Sardarpura Temple Trust", "Sardarpura", "blankets", 10),
    ("b09", "Sardarpura Temple Trust", "Sardarpura", "blankets", 5),
    ("b10", "Ratanada Community Hall", "Ratanada", "blankets", 8),
]

# demo accounts for trying the app (all share one password)
DEMO_PASSWORD = "winter2026"
DEMO_USERS = [
    ("Asha", "asha@demo.test", "volunteer"),
    ("Ravi", "ravi@demo.test", "volunteer"),
    ("Shelter Team", "shelter@demo.test", "shelter"),
    ("Meera", "donor@demo.test", "donor"),
]


def clear(table, key):
    resp = table.scan(ProjectionExpression=key)
    items = resp["Items"]
    while "LastEvaluatedKey" in resp:
        resp = table.scan(ProjectionExpression=key, ExclusiveStartKey=resp["LastEvaluatedKey"])
        items += resp["Items"]
    with table.batch_writer() as batch:
        for item in items:
            batch.delete_item(Key={key: item[key]})


def seed(bundles_table, requests_table, reset=False):
    if reset:
        clear(bundles_table, "bundleId")
        clear(requests_table, "requestId")
    for r in REQUESTS:
        requests_table.put_item(Item=r)
    for bid, cp, area, item, qty in BUNDLES:
        bundles_table.put_item(Item={
            "bundleId": bid, "collectionPoint": cp, "area": area,
            "itemType": item, "quantity": qty,
            "status": "available", "needsReview": False,
        })


def seed_users(users_table):
    from auth import signup
    for name, email, role in DEMO_USERS:
        signup(users_table, name, email, DEMO_PASSWORD, role)  # an existing email is simply skipped


def assign_demo_owner(requests_table, users_table):
    """The demo shelter account owns the demo requests, so other shelters cannot edit them."""
    shelter = users_table.get_item(Key={"email": "shelter@demo.test"}).get("Item")
    if not shelter:
        return
    for r in REQUESTS:
        requests_table.update_item(
            Key={"requestId": r["requestId"]},
            UpdateExpression="SET ownerHandle = :h",
            ExpressionAttributeValues={":h": shelter["handle"]},
        )


def assign_demo_donor(bundles_table, users_table):
    """The demo donor account donated a few of the demo bundles, so its history is not empty."""
    donor = users_table.get_item(Key={"email": "donor@demo.test"}).get("Item")
    if not donor:
        return
    for bundle_id in ("b01", "b04", "b07"):
        bundles_table.update_item(
            Key={"bundleId": bundle_id},
            UpdateExpression="SET donorHandle = :h",
            ExpressionAttributeValues={":h": donor["handle"]},
        )


if __name__ == "__main__":
    import sys
    from app import get_tables, get_users_table
    bundles, requests = get_tables()
    users = get_users_table()
    reset = "--reset" in sys.argv
    seed(bundles, requests, reset=reset)
    if reset:
        clear(users, "email")
    seed_users(users)
    assign_demo_owner(requests, users)
    assign_demo_donor(bundles, users)
    print("Seeded", len(BUNDLES), "bundles,", len(REQUESTS), "requests and", len(DEMO_USERS), "demo accounts")
