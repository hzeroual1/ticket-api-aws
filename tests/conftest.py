"""DynamoDB and SSM are faked in memory with moto, so the tests need no AWS account."""

from datetime import timedelta

import boto3
import pytest
from moto import mock_aws
from ticket_api.models import EventCreate, utcnow

from ticket_api_aws.repository import DynamoRepository
from ticket_api_aws.service import DynamoTicketService

TABLE_NAME = "ticket-api-test"


@pytest.fixture(autouse=True)
def fake_aws(monkeypatch):
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(name, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-central-1")
    with mock_aws():
        yield


@pytest.fixture
def table(fake_aws):
    return boto3.resource("dynamodb").create_table(
        TableName=TABLE_NAME,
        KeySchema=[
            {"AttributeName": "pk", "KeyType": "HASH"},
            {"AttributeName": "sk", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "pk", "AttributeType": "S"},
            {"AttributeName": "sk", "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )


@pytest.fixture
def repo(table) -> DynamoRepository:
    return DynamoRepository(table)


@pytest.fixture
def service(repo) -> DynamoTicketService:
    return DynamoTicketService(repo)


def new_event(capacity: int = 10, days: int = 30) -> EventCreate:
    return EventCreate(
        name="Test Concert",
        venue="Test Arena",
        starts_at=utcnow() + timedelta(days=days),
        capacity=capacity,
        price_cents=2500,
    )
