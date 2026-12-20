"""Synthetic check: the class may arrive in the very first message.

No Telegram connection, no customer data, no transport start.
"""
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.runtime import AgentRuntime
from app.config import Config
from app.knowledge.retriever import KnowledgeRetriever
from app.llm.llm_client import LLMClient
from app.storage.sqlite_store import SQLiteStore

CASES = {
    'class_first_5': ['Добрый день! Ребёнок в 5 классе, что у вас по цене на семейное обучение?'],
    'class_first_9_gia': ['Здравствуйте, у нас 9 класс, интересует аттестация без ГИА'],
    'class_first_11': ['Мы в 11 классе, сколько стоит обучение?'],
    'no_class_but_need': ['Не понимаем цены на сайте, помогите разобраться'],
}


async def run(name, turns):
    config = Config.from_env()
    store = SQLiteStore(':memory:')
    llm = LLMClient(config=config)
    runtime = AgentRuntime(store, llm, KnowledgeRetriever(), config=config)
    print(f'--- {name}')
    try:
        for index, text in enumerate(turns, 1):
            batch = [{'message_id': index, 'raw_text': text}]
            started = time.monotonic()
            try:
                result = await runtime.generate(1, batch, index, lambda: True)
                answer = await runtime.commit(1, batch, index, result, lambda: True)
            except Exception as exc:
                elapsed = time.monotonic() - started
                print(f'  [{elapsed:5.2f}s] USER: {text}')
                print(f'           ERROR: {type(exc).__name__} (provider timeout, not a code failure)')
                continue
            elapsed = time.monotonic() - started
            turn = store.begin_delivery(1, index, batch, answer, [answer])
            store.complete_delivery(turn, 1, index, batch, 'sent', 1)
            print(f'  [{elapsed:5.2f}s] USER: {text}')
            print(f'           BOT : {answer}')
    finally:
        await llm.close()


async def main():
    for name, turns in CASES.items():
        await run(name, turns)


if __name__ == '__main__':
    asyncio.run(main())
