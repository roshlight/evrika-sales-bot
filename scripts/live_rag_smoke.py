"""Run a synthetic live embedding + retrieval + generation check; never connects Telegram."""
import asyncio
import logging
import time

from app.agent.runtime import AgentRuntime
from app.config import Config
from app.knowledge.rag_v2 import MODEL, RagV2
from app.llm.llm_client import LLMClient
from app.storage.sqlite_store import SQLiteStore


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    query = "Что известно об образовательной лицензии EdPalm?"
    store = SQLiteStore(":memory:")
    config = Config.from_env()
    llm = LLMClient(config)
    rag = RagV2()
    started = time.monotonic()
    try:
        rows = rag.search(query, mode="semantic", k=8)
        actual = rows[0]["provenance"]["retrieval"] if rows else "none"
        print({"retrieval": actual, "count": len(rows), "ids": [r["id"] for r in rows],
               "titles": [r["chunk"].get("title") for r in rows]})
        runtime = AgentRuntime(store, llm, rag, config=config)
        result = await runtime.generate(910000001, [{"message_id": 1, "raw_text": query}], 1, lambda: True)
        print({"answer": result.content, "retrieval_used_by_runtime": actual,
               "llm_and_retrieval_elapsed_seconds": round(time.monotonic() - started, 3),
               "llm_model": config.model, "embedding_model": MODEL})
    finally:
        await llm.close()
        store.close()


if __name__ == "__main__":
    asyncio.run(main())
