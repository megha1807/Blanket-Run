import boto3
import pytest
from moto import mock_aws


@pytest.fixture
def tables():
    with mock_aws():
        db = boto3.resource("dynamodb", region_name="ap-south-1")
        bundles = db.create_table(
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
        requests = db.create_table(
            TableName="Requests",
            KeySchema=[{"AttributeName": "requestId", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "requestId", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        yield bundles, requests
