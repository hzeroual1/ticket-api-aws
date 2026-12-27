"""Lambda entry point. API Gateway (HTTP API) events are translated to ASGI by Mangum."""

import os
from typing import Any

import boto3
from fastapi import FastAPI
from mangum import Mangum
from ticket_api.config import Settings
from ticket_api.main import create_app

from ticket_api_aws.repository import DynamoRepository
from ticket_api_aws.service import DynamoTicketService


def build_app() -> FastAPI:
    """Read the API key from SSM Parameter Store and connect the app to DynamoDB."""
    parameter = boto3.client("ssm").get_parameter(
        Name=os.environ["API_KEY_PARAMETER"], WithDecryption=True
    )
    table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    settings = Settings(api_keys=(parameter["Parameter"]["Value"],))
    return create_app(settings, DynamoTicketService(DynamoRepository(table)))


_adapter: Mangum | None = None


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    # Built on the first request and reused while the Lambda instance stays warm.
    global _adapter
    if _adapter is None:
        _adapter = Mangum(build_app(), lifespan="off")
    return _adapter(event, context)
