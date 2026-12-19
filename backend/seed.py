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


if __name__ == "__main__":
    import sys
    from app import get_tables
    bundles, requests = get_tables()
    seed(bundles, requests, reset="--reset" in sys.argv)
    print("Seeded", len(BUNDLES), "bundles and", len(REQUESTS), "requests")
