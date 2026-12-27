"""Feeds API Gateway HTTP API (payload 2.0) events into the Lambda handler."""

import json

import boto3
import pytest

from ticket_api_aws import handler as lambda_handler


@pytest.fixture(autouse=True)
def environment(table, monkeypatch):
    boto3.client("ssm").put_parameter(
        Name="/ticket-api/test/api-key", Value="secret-key", Type="SecureString"
    )
    monkeypatch.setenv("API_KEY_PARAMETER", "/ticket-api/test/api-key")
    monkeypatch.setenv("TABLE_NAME", table.name)
    monkeypatch.setattr(lambda_handler, "_adapter", None)


def invoke(method, path, key=None, body=None):
    headers = {"content-type": "application/json", "host": "example.execute-api"}
    if key:
        headers["x-api-key"] = key
    event = {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": path,
        "rawQueryString": "",
        "headers": headers,
        "requestContext": {
            "http": {"method": method, "path": path, "sourceIp": "127.0.0.1"},
        },
        "body": json.dumps(body) if body else None,
        "isBase64Encoded": False,
    }
    response = lambda_handler.handler(event, None)
    return response["statusCode"], json.loads(response["body"])


def test_health_needs_no_key():
    status, body = invoke("GET", "/health")
    assert (status, body["status"]) == (200, "ok")


def test_key_from_parameter_store_is_enforced():
    assert invoke("GET", "/events", key="local-dev-key")[0] == 401
    assert invoke("GET", "/events", key="secret-key") == (200, [])


def test_created_event_is_stored_in_dynamodb(table):
    payload = {
        "name": "Lambda Live",
        "venue": "Cloud Arena",
        "starts_at": "2099-01-01T20:00:00+00:00",
        "capacity": 5,
        "price_cents": 1000,
    }
    status, event = invoke("POST", "/events", key="secret-key", body=payload)
    assert status == 201
    assert table.get_item(Key={"pk": "EVENT", "sk": event["id"]})["Item"]["version"] == 1
