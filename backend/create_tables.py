import os

import boto3
from botocore.exceptions import ClientError

db = boto3.resource(
    "dynamodb",
    region_name="ap-south-1",
    endpoint_url=os.environ.get("DYNAMODB_ENDPOINT", "http://localhost:8000"),
)


def make(**kwargs):
    try:
        db.create_table(**kwargs)
        print("Created", kwargs["TableName"])
    except ClientError as e:
        if e.response["Error"]["Code"] == "ResourceInUseException":
            print(kwargs["TableName"], "already exists")
        else:
            raise


make(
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
make(
    TableName="Requests",
    KeySchema=[{"AttributeName": "requestId", "KeyType": "HASH"}],
    AttributeDefinitions=[{"AttributeName": "requestId", "AttributeType": "S"}],
    BillingMode="PAY_PER_REQUEST",
)
make(
    TableName="Users",
    KeySchema=[{"AttributeName": "email", "KeyType": "HASH"}],
    AttributeDefinitions=[{"AttributeName": "email", "AttributeType": "S"}],
    BillingMode="PAY_PER_REQUEST",
)
