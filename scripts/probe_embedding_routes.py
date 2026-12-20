"""Probe configured embedding endpoints without printing credentials."""
import os
import time

import requests
from dotenv import load_dotenv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
KEY = os.getenv("EMBEDDING_API_KEY") or os.getenv("China_KEY", "")
routes = {
    "index_route": os.getenv("EMBEDDING_BASE_URL", "https://api.a6api.vip/v1").rstrip("/"),
    "configured_llm_route": os.getenv("China_URL", "").rstrip("/"),
}

for label, base in routes.items():
    if not base:
        print({"route": label, "status": "not_configured"})
        continue
    started = time.monotonic()
    try:
        response = requests.post(
            base + "/embeddings",
            headers={"Authorization": "Bearer " + KEY},
            json={"model": "text-embedding-3-large", "input": ["Синтетическая проверка векторного доступа"], "encoding_format": "float"},
            timeout=(15, 45), allow_redirects=False,
        )
        item = {"route": label, "status_code": response.status_code,
                "elapsed_seconds": round(time.monotonic() - started, 3)}
        if response.ok:
            payload = response.json()
            data = payload.get("data", [])
            item.update(response_model=payload.get("model"), items=len(data),
                        dimension=len(data[0].get("embedding", [])) if data else None,
                        matches_index_route=(base == routes["index_route"]))
        else:
            item["error_type"] = response.json().get("error", {}).get("type", "http_error")
        print(item)
    except Exception as exc:
        print({"route": label, "exception_class": type(exc).__name__,
               "elapsed_seconds": round(time.monotonic() - started, 3)})
