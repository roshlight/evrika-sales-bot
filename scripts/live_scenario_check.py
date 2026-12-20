"""Synthetic multi-scenario check: class in the first message, refusal, complaint.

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

SCENARIOS = {
    'class_in_first_message': ['Здравствуйте! Мы в 5 классе, хотим перейти на семейное, сколько стоит?'],
    'refusal': ['Дорого, передумали, спасибо', 'Нет, точно не будем'],
    'complaint': ['Здравствуйте, у нас списали деньги два раза за продление'],
    'handoff_consent': ['Хочу поговорить с менеджером про рассрочку', 'Да, передайте, пожалуйста'],
}


async def run(name, turns):
    config = Config.from_env()
    store = SQLiteStore(':memory:')
    llm = LLMClient(config=config)
    runtime = AgentRuntime(store, llm, retriever=KnowledgeRetriever(), config=config)
    print(f'--- {name}')
    try:
        for index, text in enumerate(turns, 1):
            batch = [{'message_id': index, 'raw_text': text}]
            started = time.monotonic()
            result = await runtime.generate(1, batch, index, lambda: True)
            answer = await runtime.commit(1, batch, index, result, lambda: True)
            elapsed = time.monotonic() - started
            turn = store.begin_delivery(1, index, batch, answer, [answer])
            store.complete_delivery(turn, 1, index, batch, 'sent', 1)
            print(f'  [{elapsed:5.2f}s] USER: {text}')
            print(f'           BOT : {answer}')
            if result.handoffs:
                print(f'           HANDOFF: consent={result.handoffs[0].get("client_consent")}')
    finally:
        await llm.close()


async def main():
    for name, turns in SCENARIOS.items():
        await run(name, turns)


if __name__ == '__main__':
    asyncio.run(main())
