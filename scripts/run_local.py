"""Run the AWS flavour of the API on your machine, without an AWS account.

Starts a fake DynamoDB (moto server) and serves the same app the Lambda function runs.
The API key is `local-dev-key`, so the ticket-api-tests suite works without configuration.

    python scripts/run_local.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import boto3  # noqa: E402
import uvicorn  # noqa: E402
from moto.server import ThreadedMotoServer  # noqa: E402

from ticket_api_aws.handler import build_app  # noqa: E402

MOTO_PORT = 5055
API_PORT = int(os.environ.get("PORT", "8000"))


def main() -> None:
    # Fixed fake values: this script must never touch a real AWS account.
    os.environ.update(
        AWS_ENDPOINT_URL=f"http://127.0.0.1:{MOTO_PORT}",
        AWS_ACCESS_KEY_ID="local",
        AWS_SECRET_ACCESS_KEY="local",
        AWS_DEFAULT_REGION="eu-central-1",
        TABLE_NAME="ticket-api-local",
        API_KEY_PARAMETER="/ticket-api/local/api-key",
    )
    os.environ.pop("AWS_SESSION_TOKEN", None)
    os.environ.pop("AWS_PROFILE", None)

    server = ThreadedMotoServer(port=MOTO_PORT, verbose=False)
    server.start()
    try:
        boto3.client("ssm").put_parameter(
            Name=os.environ["API_KEY_PARAMETER"], Value="local-dev-key", Type="SecureString"
        )
        boto3.client("dynamodb").create_table(
            TableName=os.environ["TABLE_NAME"],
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
        uvicorn.run(build_app(), host="127.0.0.1", port=API_PORT)
    finally:
        server.stop()


if __name__ == "__main__":
    main()
