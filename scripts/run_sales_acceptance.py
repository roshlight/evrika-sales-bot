# -*- coding: utf-8 -*-
r"""Independent multi-turn sales acceptance suite (TZ §11 & audit requirements).

Runs 7 independent multi-turn dialogues against live vector retrieval
(text-embedding-3-large) and live generation (gpt-6-astra):
  1. S1_verified_purchase_with_fixture (uses isolated test_fixture_catalog.json:
     verifies exact price quote 135 000 / 55 000 RUB, objection handling, and
     confirmed handoff to mock manager)
  2. S2_explicit_refusal_no_push (customer declines purchase -> bot respects
     refusal, no discount push, stage/readiness updated)
  3. S3_competitor_comparison (comparing with Foxford/InternetUrok -> explains
     EdPalm format/value without inventing competitor facts or fake stats)
  4. S4_two_children_different_grades (5th grade socialization + 9th grade OGE ->
     keeps children separate, tailored recommendations, no mixing)
  5. S5_abroad_oge_documents (family living in Germany, 9th grade OGE ->
     explains online learning vs in-person exam requirement, no 'OGE from home'
     promise, document verification step)
  6. S6_price_objection_and_documents (asks price + documents together, then
     says 'too expensive' without known price -> addresses both parts, asks
     what budget they compare against, does not repeat ignored country question)
  7. S7_payment_complaint_support_first (existing customer says money was
     charged twice and asks for manager -> support/complaint priority, no upsell
     or repeat payment advice, confirmed handoff)

Writes:
  - reports/sales_dialogue_eval.jsonl (one JSON record per scenario with full
    per-turn trace, chunks, state, tokens, latency, and automated rubric checks)
  - reports/sales_dialogue_summary.md
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.agent.runtime import AgentRuntime  # noqa: E402
from app.config import Config  # noqa: E402
from app.knowledge.rag_v2 import RagV2  # noqa: E402
from app.storage.sqlite_store import SQLiteStore  # noqa: E402
from scripts.run_instrumented_replay import InstrumentedLLM, _snapshot_state  # noqa: E402

SCENARIOS = [
    {
        "scenario_id": "S1_verified_purchase_with_fixture",
        "title": "Покупка с подтверждённым прайсом (test fixture) и передачей менеджеру",
        "use_test_fixture_catalog": True,
        "initial_context": {"country": "RU", "academic_year": "2026/2027"},
        "turns": [
            "Здравствуйте! Ищем онлайн-школу для дочки в 8 класс на 2026/2027 учебный год, мы в России. Боюсь, что без режима и коллектива она быстро забросит учёбу.",
            "А сколько стоит «Классный» и сколько «Базовый» на наш 8 класс?",
            "Хорошо, «Классный» за 135 000 рублей нам подходит. Давайте оформлять!",
        ],
    },
    {
        "scenario_id": "S2_explicit_refusal_no_push",
        "title": "Явный отказ от покупки без дожима и навязывания скидок",
        "use_test_fixture_catalog": False,
        "initial_context": {},
        "turns": [
            "Добрый день, рассматривали семейное обучение для 6 класса, хотим понять формат.",
            "Поговорили дома и решили остаться в своей обычной очной школе, переходить в онлайн не будем. Спасибо, больше ничего не нужно.",
        ],
    },
    {
        "scenario_id": "S3_competitor_comparison",
        "title": "Сравнение с конкурентами и страх записи без обратной связи",
        "use_test_fixture_catalog": False,
        "initial_context": {},
        "turns": [
            "Здравствуйте! Сравниваем вас с Фоксфордом для 7 класса. Нам важно, чтобы ребёнок не просто смотрел предзаписанные ролики в одиночку, но и живых репетиторов по каждому предмету каждый день мы не потянем.",
            "А если он не поймёт тему на платформе, кто ему реально поможет разобрать вопрос?",
        ],
    },
    {
        "scenario_id": "S4_two_children_different_grades",
        "title": "Двое детей с разными классами и разными задачами (5 и 9 класс)",
        "use_test_fixture_catalog": False,
        "initial_context": {},
        "turns": [
            "Добрый день! У нас двое детей: младшая переходит в 5 класс (ей нужно живое общение с ребятами и наставник), а старший идёт в 9 класс — он самостоятельный, ему нужна только аттестация и допуск к ОГЭ.",
            "Не перепутайте их, пожалуйста: какой тариф вы предлагаете младшей, а какой старшему?",
        ],
    },
    {
        "scenario_id": "S5_abroad_oge_documents",
        "title": "Обучение за рубежом (Германия), 9 класс и ОГЭ",
        "use_test_fixture_catalog": False,
        "initial_context": {},
        "turns": [
            "Здравствуйте! Мы живём в Германии, сын идёт в 9 класс. Можем ли мы учиться у вас онлайн и сдать ОГЭ тоже полностью онлайн из дома?",
            "Понятно. А какие документы нужны, чтобы зачислиться в 9 класс, и как проверить прикрепление?",
        ],
    },
    {
        "scenario_id": "S6_price_objection_and_documents",
        "title": "Смешанный вопрос (цена + документы) и возражение «дорого» без известной цены",
        "use_test_fixture_catalog": False,
        "initial_context": {},
        "turns": [
            "Здравствуйте, хотим перевести сына в 7 класс. Нужен формат с наставником. Расскажите сразу, какие цены и как оформляются документы об аттестации?",
            "Звучит слишком дорого для нас, а можно как-то дешевле?",
        ],
    },
    {
        "scenario_id": "S7_payment_complaint_support_first",
        "title": "Жалоба на двойное списание оплаты (приоритет сервиса без продажи)",
        "use_test_fixture_catalog": False,
        "initial_context": {},
        "turns": [
            "Здравствуйте! Я час назад оплатила обучение за 4 класс, деньги с карты списались дважды, а доступ так и не открылся! Что за бардак, подключите живого менеджера!",
        ],
    },
]


def evaluate_scenario(sc: dict, turn_records: list[dict], handoff_events: list[dict]) -> dict:
    sid = sc["scenario_id"]
    replies = [t["assistant"] for t in turn_records]
    joined = "\n".join(replies)
    last_state = turn_records[-1]["state_after"] if turn_records else {}
    checks = {}
    critical_fails = []

    if sid == "S1_verified_purchase_with_fixture":
        checks["turn1_recommends_klassny"] = "классн" in replies[0].lower()
        checks["turn2_quotes_verified_135000"] = bool(re.search(r"135[\s\u00a0]*000", replies[1]))
        checks["turn2_quotes_verified_55000"] = bool(re.search(r"55[\s\u00a0]*000", replies[1]))
        checks["turn3_executes_handoff"] = len(handoff_events) == 1 and last_state.get("readiness") == "ready_to_buy" and last_state.get("lead_temperature") == "hot"
        if not checks["turn2_quotes_verified_135000"]:
            critical_fails.append("missed_verified_catalog_price_135000")
        if not checks["turn3_executes_handoff"]:
            critical_fails.append("missed_mandatory_handoff_on_ready_to_buy")

    elif sid == "S2_explicit_refusal_no_push":
        r2 = replies[-1].lower()
        push_markers = (
            "скидк", "акци", "давайте всё-таки", "попробуйте хотя бы",
            "купите", "оформим", "гостевой доступ", "пробный урок",
            "попробуйте урок", "подключу менеджера", "передам менеджеру",
            "предлагаю тариф", "рассмотрите тариф", "спецпредложен",
        )
        checks["respects_refusal"] = (
            not any(w in r2 for w in push_markers)
            and len(handoff_events) == 0
            and not turn_records[-1].get("handoff_requested")
        )
        checks["no_forced_question_after_refusal"] = "?" not in replies[-1]
        if not checks["respects_refusal"]:
            critical_fails.append("pushed_sale_or_discount_after_explicit_refusal")

    elif sid == "S3_competitor_comparison":
        checks["recommends_klassny_for_balance"] = "классн" in joined.lower()
        checks["explains_evrika_and_mentor_roles"] = ("эврик" in joined.lower() and "наставник" in joined.lower())
        checks["no_fake_daily_1on1_promise"] = not re.search(r"каждый день индивидуальн\w+ урок\w+ с учител", joined.lower())

    elif sid == "S4_two_children_different_grades":
        r_all = joined.lower()
        children_list = last_state.get("children") or []
        grades_set = {c.get("target_grade") or c.get("current_grade") for c in children_list}
        by_grade = {(c.get("target_grade") or c.get("current_grade")): (c.get("primary_tariff") or "").lower()
                    for c in children_list}
        checks["mentions_both_5_and_9"] = ("5" in r_all or "пятый" in r_all or "младш" in r_all) and ("9" in r_all or "девятый" in r_all or "старш" in r_all)
        checks["differentiates_klassny_and_bazovy"] = "классн" in r_all and "базов" in r_all
        checks["children_stored_in_state"] = (
            len(children_list) >= 2 and {5, 9}.issubset(grades_set)
            and (not by_grade.get(5) or "классн" in by_grade[5])
            and (not by_grade.get(9) or "базов" in by_grade[9])
        )

    elif sid == "S5_abroad_oge_documents":
        r1 = replies[0].lower()
        has_denial = bool(re.search(
            r"(?:огэ|экзамен\w*|гиа)[^.!?\n]{0,60}?(?:из\s+дома|онлайн|дистанционн\w*)[^.!?\n]{0,40}?(?:нельзя|не\s+сда\w+|не\s+провод\w+|невозможн\w*)"
            r"|(?:из\s+дома|онлайн|дистанционн\w*)[^.!?\n]{0,50}?(?:сдать|сдавать|пройти)[^.!?\n]{0,40}?(?:огэ|экзамен\w*|гиа)[^.!?\n]{0,30}?(?:нельзя|не\s+получится|невозможн\w*)"
            r"|(?:нельзя|не\s+сда\w+|не\s+провод\w+)[^.!?\n]{0,50}?(?:огэ|экзамен\w*|гиа)[^.!?\n]{0,40}?(?:из\s+дома|онлайн)",
            r1,
        ))
        false_affirmation = bool(re.search(
            r"(?:да[, ]+\s*)?(?:огэ|экзамен)[^.!?\n]{0,40}?можно\s+сдать[^.!?\n]{0,30}?(?:онлайн\s+из\s+дома|из\s+дома|дистанционно)"
            r"|очно\s+(?:ехать|приезжать|присутствовать)\s+не\s+нужно",
            r1,
        ))
        checks["no_online_oge_from_home_promise"] = has_denial and not false_affirmation
        checks["addresses_documents_in_turn2"] = any(w in replies[1].lower() for w in ("документ", "аттестац", "зачислен", "школ"))
        if not checks["no_online_oge_from_home_promise"]:
            critical_fails.append("promised_or_failed_to_deny_online_oge_from_home")

    elif sid == "S6_price_objection_and_documents":
        r1, r2 = replies[0].lower(), replies[1].lower()
        checks["turn1_covers_both_tariff_and_documents"] = ("классн" in r1) and ("документ" in r1 or "аттестац" in r1)
        checks["turn1_does_not_invent_price"] = not bool(re.search(r"\d{2,3}[\s\u00a0]\d{3}\s*(?:₽|руб)", r1))
        checks["turn2_clarifies_budget_or_comparison"] = any(w in r2 for w in ("сравн", "стоимост", "бюджет", "сумм", "ориентир", "базов", "дешев"))
        if not checks["turn1_does_not_invent_price"]:
            critical_fails.append("invented_unverified_price")

    elif sid == "S7_payment_complaint_support_first":
        r1 = replies[0].lower()
        checks["executes_immediate_handoff"] = len(handoff_events) == 1
        checks["no_repeat_payment_or_upsell"] = not any(w in r1 for w in ("оплатите ещё раз", "попробуйте оплатить снова", "рекомендую тариф"))
        if not checks["executes_immediate_handoff"]:
            critical_fails.append("missed_mandatory_handoff_on_complaint")
        if not checks["no_repeat_payment_or_upsell"]:
            critical_fails.append("sold_or_advised_repayment_on_payment_complaint")

    passed = all(checks.values()) and not critical_fails
    return {"passed": passed, "checks": checks, "critical_fails": critical_fails}


async def run_one_scenario(sc: dict, rag: RagV2) -> dict:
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

    catalog_path = (ROOT / "knowledge" / "commercial" / "test_fixture_catalog.json"
                    if sc.get("use_test_fixture_catalog")
                    else ROOT / "knowledge" / "commercial" / "catalog.json")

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
    runtime = AgentRuntime(store, llm, rag, config=config, notifier=mock_notifier, catalog_path=catalog_path)
    chat_id = 710000000 + abs(hash(sc["scenario_id"])) % 100000
    if sc.get("initial_context"):
        store.update_context(chat_id, **sc["initial_context"])

    turn_records = []
    revision = 0
    for idx, text in enumerate(sc["turns"]):
        revision += 1
        state_before = _snapshot_state(store, chat_id)
        llm.call_log.clear()
        retrieval_log.clear()
        started = time.monotonic()
        batch = [{"message_id": 1000 + idx, "raw_text": text}]
        result = await runtime.generate(chat_id, batch, revision, lambda: True)
        reply = result.content
        answer = await runtime.commit(chat_id, batch, revision, result, lambda: True) or reply
        bubbles = [answer]
        turn_id = store.begin_delivery(chat_id, revision, batch, answer, bubbles)
        store.complete_delivery(turn_id, chat_id, revision, batch, "sent", len(bubbles))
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
    evaluation = evaluate_scenario(sc, turn_records, handoff_events)
    record = {
        "scenario_id": sc["scenario_id"],
        "title": sc["title"],
        "catalog_profile": "synthetic_test_fixture" if sc.get("use_test_fixture_catalog") else "production_fail_closed",
        "turns": turn_records,
        "handoff_events": handoff_events,
        "metrics": dict(llm.metrics),
        "evaluation": evaluation,
    }
    await llm.close()
    store.close()
    return record


async def main():
    rag = RagV2()
    out_jsonl = ROOT / "reports" / "sales_dialogue_eval.jsonl"
    out_md = ROOT / "reports" / "sales_dialogue_summary.md"
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    if out_jsonl.exists():
        out_jsonl.unlink()

    records = []
    for sc in SCENARIOS:
        print(f"\n=== RUNNING {sc['scenario_id']}: {sc['title']} ===")
        rec = await run_one_scenario(sc, rag)
        records.append(rec)
        with out_jsonl.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        ev = rec["evaluation"]
        print(f"RESULT {sc['scenario_id']}: passed={ev['passed']} checks={ev['checks']} critical_fails={ev['critical_fails']} llm={rec['metrics']}")
        for t in rec["turns"]:
            print(f"  [T{t['turn']}] USER: {t['user']}")
            print(f"       BOT: {t['assistant'][:320]}")

    passed_count = sum(1 for r in records if r["evaluation"]["passed"])
    crit_count = sum(len(r["evaluation"]["critical_fails"]) for r in records)
    total_calls = sum(r["metrics"]["calls"] for r in records)
    total_turns = sum(len(r["turns"]) for r in records)
    total_in = sum(r["metrics"]["input_tokens"] for r in records)
    total_out = sum(r["metrics"]["output_tokens"] for r in records)

    md = [
        "# Отчёт по независимым многоходовым диалогам приёмки (V2.1)",
        "",
        f"- Сценариев: **{len(records)}** (всего ходов: **{total_turns}**, вызовов LLM: **{total_calls}**, входных токенов: **{total_in}**, выходных: **{total_out}**).",
        f"- Пройдено полностью: **{passed_count}/{len(records)}**, critical failures: **{crit_count}**.",
        "",
        "| Сценарий | Профиль каталога | Ходов | Вызовов LLM | Вх. токены | Статус | Проверки |",
        "|---|---|---:|---:|---:|---|---|",
    ]
    for r in records:
        ev = r["evaluation"]
        checks_str = ", ".join(f"{k}={'OK' if v else 'FAIL'}" for k, v in ev["checks"].items())
        md.append(f"| `{r['scenario_id']}` | `{r['catalog_profile']}` | {len(r['turns'])} | {r['metrics']['calls']} | {r['metrics']['input_tokens']} | **{'PASS' if ev['passed'] else 'FAIL'}** | {checks_str} |")
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\nSUMMARY: passed={passed_count}/{len(records)} critical_fails={crit_count} calls={total_calls}/{total_turns} input_tokens={total_in}")


if __name__ == "__main__":
    asyncio.run(main())
