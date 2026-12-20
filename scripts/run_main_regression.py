"""Контрольная точка 1: живой прогон главного регрессионного диалога.

Не фиксирует точные реплики; проверяет смысл. Пишет фактические ответы модели,
состояние после каждого хода и использованные chunk IDs.
"""
import asyncio, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Config
from app.storage.sqlite_store import SQLiteStore
from app.llm.llm_client import LLMClient
from app.knowledge.rag_v2 import RagV2
from app.agent.runtime import AgentRuntime

TURN_TURNS = [
    "Добрый вечер",
    "Хотели к вам устроить мальчика",
    "В восьмой, вот прямо сейчас, но мы немного сомневаемся по вашей школе",
    "Качество обучения и документы, вообще не представляем, как само обучение выглядит, мне кажется наш ребёнок будет плохо учиться самостоятельно",
    "А какие цены вообще, какие тарифы, вот у вас несколько видно тарифов",
    "Дорого, можем ли мы дешевле?",
    "А вдруг он вообще не будет заниматься?",
    "Нужно подумать, обсужу с женой",
    "Давайте оформлять, что делать?",
]


async def main():
    config = Config.from_env()
    store = SQLiteStore(":memory:")
    llm = LLMClient(config)
    rag = RagV2()
    runtime = AgentRuntime(store, llm, rag, config=config)
    chat_id = 700000001
    revision = 0
    turns = []
    for i, text in enumerate(TURN_TURNS):
        batch = [{"message_id": 100 + i, "raw_text": text}]
        revision += 1
        result = await runtime.generate(chat_id, batch, revision, lambda: True)
        reply = result.content
        answer = await runtime.commit(chat_id, batch, revision, result, lambda: True) or reply
        # record delivered user+assistant turn exactly like the real manager:
        # begin_delivery converts the pending user turn and completes delivery
        bubbles=[answer]
        turn = store.begin_delivery(chat_id, revision, batch, answer, bubbles)
        store.complete_delivery(turn, chat_id, revision, batch, 'sent', len(bubbles))
        state = store.context(chat_id)
        turns.append({
            "turn": i + 1,
            "user": text,
            "assistant": answer,
            "state": {k: state.get(k) for k in ("stage","request_kind","readiness","lead_temperature","open_questions","objections","next_step")},
            "children": [{c.get("label"): c.get("target_grade") or c.get("current_grade")} for c in state.get("children", [])],
        })
        print(f"\n[{i+1}] USER: {text}")
        print(f"    BOT ({len(answer)} chars): {answer[:400]}")
        print(f"    STAGE={state.get('stage')} READINESS={state.get('readiness')} TEMPERATURE={state.get('lead_temperature')} OBJECTIONS={len(state.get('objections') or [])} NEXT_STEP={state.get('next_step')}")
    await llm.close()
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "reports/main-regression.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"turns": turns, "metrics": {"llm": llm.metrics, "rag": rag.metrics}}, f, ensure_ascii=False, indent=1)
    print("\nMETRICS llm:", llm.metrics, "rag:", rag.metrics)
    store.close()
    await llm.close()


if __name__ == "__main__":
    asyncio.run(main())
