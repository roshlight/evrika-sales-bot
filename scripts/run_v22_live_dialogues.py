# -*- coding: utf-8 -*-
r"""EdPalm V2.2 live conversational quality evaluation (TZ §12).

Runs three live multi-turn conversations with real vector retrieval
(text-embedding-3-large) and real generation (gpt-6-astra) through the
test transport / ConversationManager pipeline:

  1. D1_owner_benchmark_10th_grade_ege — the owner-approved benchmark flow
     (greeting "Доброго утра!", legality/license question, how learning works +
     son dislikes lessons / self-study worry, 10th grade + EGE preparation,
     subjects follow-up and tariff/next step).
  2. D2_busy_parent_value_and_comparison — different phrasing & situation:
     parent works full day, cannot supervise a 6th grader, comparing several
     online schools, skeptical about online learning ("за что именно мы платим,
     если он просто читает платформу?"), asks about price and decides to talk
     to a manager.
  3. D3_returning_customer_continuity — chat already has stored history & state
     about an 8th grader and "Классный"; customer returns later with a simple
     greeting ("Добрый день!") and then a general question ("А подскажите ещё,
     можно ли у вас платить материнским капиталом?") — verifies that the bot
     does NOT dump a long recap of the 8th-grade consultation on the greeting.

Writes:
  - reports/v22_live_dialogues.json
  - docs/v22_live_dialogues_report.md
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.agent.runtime import AgentRuntime  # noqa: E402
from app.config import Config  # noqa: E402
from app.knowledge.rag_v2 import RagV2  # noqa: E402
from app.storage.sqlite_store import SQLiteStore  # noqa: E402
from scripts.run_instrumented_replay import InstrumentedLLM, _snapshot_state  # noqa: E402


DIALOGUES = [
    {
        "dialogue_id": "D1_owner_benchmark_10th_grade_ege",
        "title": "Диалог 1: Сценарий владельца (легальность, не любит уроки, 10 класс и подготовка к ЕГЭ)",
        "preseed": None,
        "turns": [
            "Доброго утра!",
            "Расскажите нам о своей школе, вы вообще легальная организация?",
            "Как строится сам учебный процесс? Наш сын очень не любит уроки, но мы думаем перейти к вам. Сможет ли он самостоятельно учиться?",
            "Да не знаю, говорит скучно. Наш сын учится в десятом классе и мы переживаем, сможет ли он готовиться к ЕГЭ.",
            "Планирует сдавать профильную математику и информатику, ну и русский конечно. Как тогда лучше поступить?",
        ],
    },
    {
        "dialogue_id": "D2_busy_parent_value_and_comparison",
        "title": "Диалог 2: Занятой родитель (работает весь день, 6 класс, скепсис к онлайну, за что платим)",
        "preseed": None,
        "turns": [
            "Здравствуйте!",
            "Мы сейчас выбираем между несколькими онлайн-школами для дочки, 6 класс. Мы с мужем работаем весь день, сидеть над ней с уроками некому. Честно говоря, есть сомнения, что онлайн вообще работает без родителя.",
            "А за что именно мы тогда платим у вас, если материалы уже записаны на платформе? Чем это отличается от того, что она просто посмотрит видео в интернете?",
            "Звучит разумно. А сколько стоит такой формат с наставником на 6 класс?",
            "Мы в России, на этот учебный год. Давайте тогда подключим менеджера, чтобы уточнить стоимость и расписание.",
        ],
    },
    {
        "dialogue_id": "D3_returning_customer_continuity",
        "title": "Диалог 3: Возвращающийся клиент с сохранённой историей (проверка отсутствия непрошеного пересказа)",
        "preseed": {
            "state": {
                "customer_type": "new",
                "country": "RU",
                "academic_year": "2026/2027",
                "stage": "decision",
                "request_kind": "sales",
                "readiness": "comparing",
                "lead_temperature": "warm",
                "recommendation": {
                    "child_label": "сын",
                    "primary_tariff": "Классный",
                    "alternative_tariff": "Базовый",
                    "reason": "Нужен наставник и расписание для 8 класса",
                },
                "children_updates": [{"label": "сын", "current_grade": 8, "target_grade": 8}],
                "objections": [{"text": "Сомневается, будет ли сын заниматься сам", "status": "open"}],
                "open_questions": ["Точная стоимость на 2026/2027 учебный год"],
                "next_step": "Обсудить с женой формат Классного для 8 класса",
            },
            "history": [
                ("user", "Хотим перевести сына в 8 класс, переживаем за самостоятельность."),
                ("assistant", "Для восьмого класса я бы предложила «Классный» — там есть живой наставник, расписание и общие встречи с ребятами, поэтому сыну будет проще держать учебный ритм."),
                ("user", "Спасибо, я обсужу с женой и вернусь."),
                ("assistant", "Конечно, обсудите спокойно. Буду на связи!"),
            ],
        },
        "turns": [
            "Добрый день!",
            "Подскажите, а материнским капиталом у вас можно оплатить обучение?",
        ],
    },
]


async def run_dialogue(d: dict, rag: RagV2) -> dict:
    config = Config.from_env()
    config.handoff_enabled = True
    config.handoff_chat_id = 555000111
    config.handoff_username = None

    store = SQLiteStore(":memory:")
    llm = InstrumentedLLM(config)
    handoff_events = []

    async def mock_notifier(chat_id, card):
        handoff_events.append({"manager_chat": chat_id, "card": card})
        return "notified"

    orig_search = rag.search
    retrieval_log = []

    def logged_search(query, **kwargs):
        rows = orig_search(query, **kwargs)
        retrieval_log.append({
            "query": query,
            "chunks": [{"id": r.get("id"),
                        "title": (r.get("chunk", {}).get("title") if isinstance(r.get("chunk"), dict) else None),
                        "score": round(float(r.get("score", 0) or 0), 4)} for r in rows],
        })
        return rows

    rag.search = logged_search
    runtime = AgentRuntime(store, llm, rag, config=config, notifier=mock_notifier)
    chat_id = 720000000 + abs(hash(d["dialogue_id"])) % 10000
    revision = 0

    if d.get("preseed"):
        store.update_context(chat_id, **d["preseed"]["state"])
        pairs = d["preseed"]["history"]
        for idx in range(0, len(pairs), 2):
            revision += 1
            u_text = pairs[idx][1]
            a_text = pairs[idx + 1][1]
            batch = [{"message_id": 500 + idx, "raw_text": u_text}]
            tid = store.begin_delivery(chat_id, revision, batch, a_text, [a_text])
            store.complete_delivery(tid, chat_id, revision, batch, "sent", 1)

    turn_records = []
    for idx, text in enumerate(d["turns"]):
        revision += 1
        state_before = _snapshot_state(store, chat_id)
        llm.call_log.clear()
        retrieval_log.clear()
        started = time.monotonic()
        batch = [{"message_id": 2000 + idx, "raw_text": text}]
        result = await runtime.generate(chat_id, batch, revision, lambda: True)
        reply = result.content
        answer = await runtime.commit(chat_id, batch, revision, result, lambda: True) or reply
        tid = store.begin_delivery(chat_id, revision, batch, answer, [answer])
        store.complete_delivery(tid, chat_id, revision, batch, "sent", 1)
        state_after = _snapshot_state(store, chat_id)
        turn_records.append({
            "turn": idx + 1,
            "user": text,
            "assistant": answer,
            "state_before": state_before,
            "state_after": state_after,
            "retrieved_chunks": list(retrieval_log),
            "llm_calls": list(llm.call_log),
            "turn_elapsed_seconds": round(time.monotonic() - started, 2),
            "handoff_requested": bool(result.handoffs),
        })

    rag.search = orig_search
    await llm.close()
    store.close()
    return {
        "dialogue_id": d["dialogue_id"],
        "title": d["title"],
        "turns": turn_records,
        "handoff_events": handoff_events,
        "metrics": dict(llm.metrics),
    }


async def main():
    rag = RagV2()
    results = []
    for d in DIALOGUES:
        print(f"\n================ {d['title']} ================")
        rec = await run_dialogue(d, rag)
        results.append(rec)
        for t in rec["turns"]:
            chunks = [c["id"] for r in (t["retrieved_chunks"] or []) for c in (r["chunks"] or [])]
            print(f"\n[Ход {t['turn']}] Клиент: {t['user']}")
            print(f"Консультант:\n{t['assistant']}")
            print(f"  (чанков: {len(chunks)} {chunks}, вызовов LLM: {len(t['llm_calls'])}, stage={t['state_after'].get('stage')}, rec={(t['state_after'].get('recommendation') or {}).get('primary_tariff')})")

    out_json = ROOT / "reports" / "v22_live_dialogues.json"
    out_json.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [
        "# EdPalm V2.2 — Живые диалоги после восстановления естественного общения",
        "",
        "Модель генерации: `gpt-6-astra`. Векторный поиск: `text-embedding-3-large` (Large C, Top-8). Одновызовная генерация `submit_turn`.",
        "",
    ]
    for r in results:
        md.append(f"## {r['title']}")
        md.append("")
        for t in r["turns"]:
            chunks = [f"`{c['id']}`" for row in (t["retrieved_chunks"] or []) for c in (row["chunks"] or [])]
            md.extend([
                f"### Ход {t['turn']}",
                "",
                f"**Клиент:**\n> {t['user']}",
                "",
                f"**Консультант:**\n\n{t['assistant']}",
                "",
                f"- *Внутреннее состояние (не видно клиенту):* `stage={t['state_after'].get('stage')}`, `readiness={t['state_after'].get('readiness')}`, `temp={t['state_after'].get('lead_temperature')}`, `recommendation={(t['state_after'].get('recommendation') or {}).get('primary_tariff')}`",
                f"- *Retrieval:* {', '.join(chunks) if chunks else 'пропущено (приветствие)'} | *Вызовов LLM:* `{len(t['llm_calls'])}` (`{t['turn_elapsed_seconds']}s`)",
                "",
            ])
    out_md = ROOT / "docs" / "v22_live_dialogues_report.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\nSaved {out_json} and {out_md}")


if __name__ == "__main__":
    asyncio.run(main())
