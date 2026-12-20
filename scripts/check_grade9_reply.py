"""Optional paid synthetic runtime smoke: at most three LLM calls, no Telegram."""
import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.agent.runtime import AgentRuntime
from app.config import Config
from app.knowledge.retriever import KnowledgeRetriever
from app.llm.llm_client import LLMClient
from app.storage.sqlite_store import SQLiteStore


async def main():
    config = Config.from_env()
    config.max_llm_retries = 0
    config.max_agent_steps = 3
    config.handoff_enabled = False
    store = SQLiteStore(':memory:')
    client = LLMClient(config)
    started = time.monotonic()
    try:
        runtime = AgentRuntime(store, client, KnowledgeRetriever(), config)
        batch = [{'message_id': 1, 'raw_text':
            'Ребёнок идёт в 9 класс, мы за границей. Сколько стоят все варианты обучения и аттестации для 9 класса?'}]
        async with asyncio.timeout(60):
            result = await runtime.generate(1, batch, 1, lambda: True)
        print('elapsed_seconds:', round(time.monotonic() - started, 2))
        print('synthetic_reply:', result.content)
    except Exception as exc:
        print('elapsed_seconds:', round(time.monotonic() - started, 2))
        print('failure_class:', type(exc).__name__)
    finally:
        await client.close()
        store.close()


if __name__ == '__main__':
    asyncio.run(main())
