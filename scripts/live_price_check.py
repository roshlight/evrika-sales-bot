"""Live check of the price answer for grade 9 after the duplicate-max rule.

No Telegram, no customer data, in-memory store only.
"""
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.runtime import AgentRuntime
from app.config import Config
from app.knowledge.retriever import KnowledgeRetriever
from app.llm.llm_client import LLMClient
from app.storage.sqlite_store import SQLiteStore

CHAT = 1


async def main():
    config = Config.from_env()
    store = SQLiteStore(":memory:")
    llm = LLMClient(config)
    runtime = AgentRuntime(store, llm, KnowledgeRetriever(), config)

    turns = [
        "Добрый вечер, думаем в девятый но не знаем какой именно тариф нам подходит",
        "А сколько будет стоить каждое направление распишите пожалуйста",
    ]
    out = []
    try:
        for i, text in enumerate(turns, start=1):
            batch = [{"message_id": i, "raw_text": text}]
            started = time.monotonic()
            result = await asyncio.wait_for(runtime.generate(CHAT, batch, i, lambda: True), timeout=120)
            elapsed = round(time.monotonic() - started, 2)
            out.append({"turn": i, "question": text, "elapsed_seconds": elapsed,
                        "reply": (result.content or "").strip()})
            store.db.execute(
                "INSERT INTO conversation_turns(chat_id,role,content,revision,delivery_status,batch_message_ids,created_at)"
                " VALUES (?,?,?,?,?,?,datetime('now'))",
                (CHAT, "user", text, i, "sent", json.dumps([i])),
            )
            store.db.execute(
                "INSERT INTO conversation_turns(chat_id,role,content,revision,delivery_status,batch_message_ids,created_at)"
                " VALUES (?,?,?,?,?,?,datetime('now'))",
                (CHAT, "assistant", result.content or "", i, "sent", json.dumps([i])),
            )
            store.db.commit()
    finally:
        await llm.close()
        store.close()

    print(json.dumps(out, ensure_ascii=False, indent=2))
    price_turn = out[-1]["reply"] if out else ""
    compact = price_turn.replace(" ", "").replace("\u00a0", "").replace("\u202f", "")
    checks = {
        "mentions_360": "360" in compact,
        "mentions_1600": "1600" in compact,
        "mentions_1900": "1900" in compact,
        "mentions_3500": "3500" in compact,
        "says_no_prices": "нет подтверждённых" in price_turn or "не могу назвать" in price_turn,
        "offers_handoff_instead": "передать" in price_turn.lower() and not any(
            x in compact for x in ("360", "1600", "1900", "3500")),
        "discloses_duplicate_caveat": "повторяющ" in price_turn.lower() or "дубл" in price_turn.lower(),
        "plain_price_without_caveat": not ("повторяющ" in price_turn.lower() or "дубл" in price_turn.lower()),
    }
    print("CHECKS", json.dumps(checks, ensure_ascii=False))
    print("ALL_PRICES_QUOTED", all(checks[k] for k in ("mentions_360", "mentions_1600", "mentions_1900", "mentions_3500")))


if __name__ == "__main__":
    asyncio.run(main())
