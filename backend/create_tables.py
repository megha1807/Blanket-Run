import os

import boto3

db = boto3.resource(
    "dynamodb",
    region_name="ap-south-1",
    endpoint_url=os.environ.get("DYNAMODB_ENDPOINT", "http://localhost:8000"),
)

db.create_table(
    TableName="Bundles",
    KeySchema=[{"AttributeName": "bundleId", "KeyType": "HASH"}],
    AttributeDefinitions=[
        {"AttributeName": "bundleId", "AttributeType": "S"},
        {"AttributeName": "requestId", "AttributeType": "S"},
    ],
    GlobalSecondaryIndexes=[{
        "IndexName": "requestId-index",
        "KeySchema": [{"AttributeName": "requestId", "KeyType": "HASH"}],
        "Projection": {"ProjectionType": "ALL"},
    }],
    BillingMode="PAY_PER_REQUEST",
)
db.create_table(
    TableName="Requests",
    KeySchema=[{"AttributeName": "requestId", "KeyType": "HASH"}],
    AttributeDefinitions=[{"AttributeName": "requestId", "AttributeType": "S"}],
    BillingMode="PAY_PER_REQUEST",
)
print("Tables created")
