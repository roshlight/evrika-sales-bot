"""Measure real end-to-end latency of the consultation turn through the project code.

Synthetic text only: no Telegram connection, no customer data, no transport start.
"""
import asyncio
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.runtime import AgentRuntime
from app.config import Config
from app.knowledge.retriever import KnowledgeRetriever
from app.llm.llm_client import LLMClient
from app.storage.sqlite_store import SQLiteStore

TURNS = [
    'Вечер вам добрый',
    'Хотели поступать к вам, но не понимаем с ценами на сайте ничего',
    'В 5 классе учимся, переходим в 6',
    'А сколько стоит и что входит?',
]


async def main():
    config = Config.from_env()
    store = SQLiteStore(':memory:')
    retriever = KnowledgeRetriever()
    llm = LLMClient(config=config)
    runtime = AgentRuntime(store, llm, retriever, config=config)
    timings = []
    try:
        for index, text in enumerate(TURNS, 1):
            batch = [{'message_id': index, 'raw_text': text}]
            started = time.monotonic()
            result = await runtime.generate(1, batch, index, lambda: True)
            answer = await runtime.commit(1, batch, index, result, lambda: True)
            elapsed = time.monotonic() - started
            turn = store.begin_delivery(1, index, batch, answer, [answer])
            store.complete_delivery(turn, 1, index, batch, 'sent', 1)
            timings.append(elapsed)
            print(f'[{index}] {elapsed:6.2f}s  USER: {text}')
            print(f'             BOT : {answer}')
    finally:
        await llm.close()
    print(f'p50={statistics.median(timings):.2f}s max={max(timings):.2f}s model={config.model!r}')


if __name__ == '__main__':
    asyncio.run(main())
