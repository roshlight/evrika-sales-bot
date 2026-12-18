"""Synchronous Bedrock caller; invoke via asyncio.to_thread in Telegram loop."""
from __future__ import annotations

import boto3
from botocore.config import Config
from botocore.exceptions import (
    ClientError, ConnectionClosedError, ConnectTimeoutError, EndpointConnectionError,
    ReadTimeoutError,
)

from evrika.prompts import extract_text


def is_transient_error(exc: Exception) -> bool:
    if isinstance(exc, (ConnectTimeoutError, ConnectionClosedError, EndpointConnectionError, ReadTimeoutError)):
        return True
    if isinstance(exc, ClientError):
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
        code = exc.response.get("Error", {}).get("Code")
        return status in {429, 500, 502, 503, 504} or code in {"ThrottlingException", "ModelNotReadyException"}
    return False


class Bedrock:
    def __init__(self, region: str, model_id: str):
        self.model_id = model_id
        self.client = boto3.client(
            "bedrock-runtime", region_name=region,
            config=Config(
                connect_timeout=5,
                read_timeout=25,
                retries={"mode": "standard", "total_max_attempts": 2},
            ),
        )

    def generate(self, system: str, messages: list[dict], max_tokens: int, temperature: float) -> tuple[str, dict]:
        result = self.client.converse(
            modelId=self.model_id,
            system=[{"text": system}],
            messages=messages,
            inferenceConfig={"maxTokens": max_tokens, "temperature": temperature},
        )
        if result.get("stopReason") == "max_tokens":
            raise RuntimeError("Bedrock reply reached the output token limit")
        text = extract_text(result)
        if not text:
            raise RuntimeError("Bedrock response does not contain text")
        return text, result.get("usage", {})
