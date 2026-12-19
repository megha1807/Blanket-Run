import boto3
import pytest
from moto import mock_aws

import auth


@pytest.fixture(autouse=True)
def fast_hashing(monkeypatch):
    # real logins use 120,000 rounds; tests use fewer so they run quickly
    monkeypatch.setattr(auth, "ITERATIONS", 1000)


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


@pytest.fixture
def users(tables):
    db = boto3.resource("dynamodb", region_name="ap-south-1")
    return db.create_table(
        TableName="Users",
        KeySchema=[{"AttributeName": "email", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "email", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
