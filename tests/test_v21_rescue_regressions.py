# -*- coding: utf-8 -*-
"""Regression test suite for V2.1 sales rescue (TZ §§4–11 & audit P0 items)."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from app.agent.runtime import AgentRuntime, _commercial_scope, _needs_retrieval
from app.commercial.catalog import load_catalog, select_offers, validate_claims, validate_structured_claims
from app.config import Config
from app.llm.llm_client import LLMResponse
from app.storage.sqlite_store import SQLiteStore

LAB_DIAGNOSTIC_CATALOG = (Path(__file__).resolve().parents[1] / "EdPalm_RAG_Lab" /
                          "EdPalm_RAG_Lab" / "edpalm_rag_v1" / "edpalm_rag_v1" /
                          "commercial_data.json")


def test_objections_merge_preserves_unresolved_across_turns(tmp_path):
    db_path = tmp_path / "state.sqlite3"
    store = SQLiteStore(str(db_path))
    store.update_context(1, objections=[
        {"text": "Слишком дорого", "status": "open"},
        {"text": "Сомнения в качестве обучения", "status": "open"},
    ])
    # Next turn model sends only the new objection about self-study
    store.update_context(1, objections=[
        {"text": "Ребёнок не будет заниматься самостоятельно", "status": "open"},
    ])
    objs = store.context(1)["objections"]
    texts = [o["text"] for o in objs]
    assert len(objs) == 3
    assert "Слишком дорого" in texts
    assert "Сомнения в качестве обучения" in texts
    assert "Ребёнок не будет заниматься самостоятельно" in texts

    # Explicit closing updates status without losing others; survives restart
    store.update_context(1, objections=[{"text": "Слишком дорого", "status": "answered"}])
    store.close()

    restarted = SQLiteStore(str(db_path))
    by_text = {o["text"]: o["status"] for o in restarted.context(1)["objections"]}
    restarted.close()
    assert by_text["Слишком дорого"] == "answered"
    assert by_text["Сомнения в качестве обучения"] == "open"
    assert by_text["Ребёнок не будет заниматься самостоятельно"] == "open"


def test_open_questions_merge_and_explicit_resolution():
    store = SQLiteStore(":memory:")
    store.update_context(1, open_questions=["Страна проживания", "Подтверждённый последний класс"])
    store.update_context(1, open_questions=["Приемлемый бюджет"], resolved_open_questions=["Страна проживания"], next_step=None)
    qs = store.context(1)["open_questions"]
    store.close()
    assert "Страна проживания" not in qs
    assert "Подтверждённый последний класс" in qs
    assert "Приемлемый бюджет" in qs


@pytest.mark.parametrize("text,selected,expected", [
    ("Стоимость 50 тысяч рублей", [], False),
    ("Стоимость пятьдесят тысяч рублей", [], False),
    ("Стоимость пятьдесят тысяч рублей", [{"name": "Классный", "price": {"amount": 50000, "currency": "RUB"}}], True),
    ("Скидка 40%", [], False),
    ("Скидка 40%", [{"name": "Классный", "price": {"amount": 50000, "currency": "RUB"}}], False),
    ("Рассрочка 0%", [], False),
    ("Рассрочка 0%", [{"name": "Классный", "price": {"amount": 50000, "currency": "RUB"}}], False),
    ("Базовый — 50 000 ₽", [{"name": "Классный", "price": {"amount": 50000, "currency": "RUB"}}], False),
    ("Классный — 50 000 ₽ за неделю", [{"name": "Классный", "price": {"amount": 50000, "currency": "RUB"}}], False),
    ("Стоимость 50 000 ₽", [{"price": {"amount": 50000.0, "currency": "RUB"}}], True),
    ("Цена $500", [{"price": {"amount": 500, "currency": "USD"}}], True),
    ("Цена $5", [{"price": {"amount": 500, "currency": "USD"}}], False),
    ("Стоимость 49 999 ₽", [{"price": {"amount": 50000, "currency": "RUB"}}], False),
    ("8 класс, 7 дней гостевой доступ", [{"price": {"amount": 50000, "currency": "RUB"}}], True),
    ("Это 4166 ₽ в месяц", [{"price": {"amount": 50000, "currency": "RUB"}}], False),
    ("Цена $500", [{"price": {"amount": 500, "currency": "RUB"}}], False),
    ("Цена 50 000 ₽ на Базовый", [{"name": "Классный", "price": {"amount": 50000, "currency": "RUB"}}], False),
    ("Цена 50 000 ₽ на Классный", [{"name": "Классный", "price": {"amount": 50000, "currency": "RUB"}}], True),
    ("Налоговый вычет 13% НДФЛ", [{"name": "Классный", "price": {"amount": 50000, "currency": "RUB"}}], True),
    ("Цена — 50 тысяч", [], False),
    ("Действует скидка двадцать процентов", [{"name": "Классный", "price": {"amount": 50000, "currency": "RUB"}}], False),
    ("Используйте промокод WHITEFRIDAY", [{"name": "Классный", "price": {"amount": 50000, "currency": "RUB"}}], False),
    ("Промокод WHITEFRIDAY уже закончился и не действует", [{"name": "Классный", "price": {"amount": 50000, "currency": "RUB"}}], True),
    ("Рассрочка на 12 месяцев без переплаты", [{"name": "Классный", "price": {"amount": 50000, "currency": "RUB"}}], False),
    ("Для 9 класса Классный стоит 80 000 ₽", [{"name": "Классный", "grade": 5, "price": {"amount": 80000, "currency": "RUB"}}], False),
    ("На 2027/2028 год Классный стоит 80 000 ₽", [{"name": "Классный", "grade": 5, "academic_year": "2026/2027", "price": {"amount": 80000, "currency": "RUB"}}], False),
    ("Тариф Заочный стоит 4 500 ₽ за год", [{"name": "Заочный", "grade": 5, "condition_key": "public_ru_moscow_registration", "price": {"amount": 4500, "currency": "RUB"}}], False),
    ("Тариф Заочный стоит 4 500 ₽ за год (только с московской регистрацией)", [{"name": "Заочный", "grade": 5, "condition_key": "public_ru_moscow_registration", "price": {"amount": 4500, "currency": "RUB"}}], True),
])
def test_validate_claims_counterexamples(text, selected, expected):
    assert validate_claims(text, selected) is expected


def test_commercial_scope_explicit_overrides_and_per_child_year():
    ctx = {
        "country": "RU",
        "academic_year": "2026/2027",
        "children": [
            {"label": "младшая", "current_grade": 5, "target_grade": 5, "academic_year": "2026/2027"},
            {"label": "старший", "current_grade": 9, "target_grade": 9, "academic_year": "2027/2028"},
        ],
    }
    assert _commercial_scope("Сколько на следующий учебный год?", ctx)["request"]["academic_year"] == "2027/2028"
    assert _commercial_scope("Мы теперь в Германии, сколько стоит?", ctx)["request"]["market"] == "INTL"
    elder = _commercial_scope("А сколько для старшего?", ctx)
    assert elder["request"]["grade"] == 9 and elder["request"]["academic_year"] == "2027/2028"


@pytest.mark.parametrize("greeting", [
    "Добрый вечер",
    "Доброе утро!",
    "Доброго утра!",
    "Доброго дня",
    "Доброго вечера!",
    "Здравствуйте",
    "Здрасте",
    "Здрасьте!",
    "Привет!",
    "Спасибо большое!",
])
def test_greeting_variants_skip_retrieval(greeting):
    assert _needs_retrieval(greeting, []) is False


def test_short_substantive_question_triggers_retrieval():
    assert _needs_retrieval("А сколько?", [{"role": "user", "content": "Расскажите про Классный"}]) is True


def test_per_child_objections_and_recommendations_do_not_collide():
    store = SQLiteStore(":memory:")
    store.update_context(1, objections=[
        {"text": "Беспокоит качество обучения младшего ребёнка", "status": "open", "child_label": "младший"}
    ])
    store.update_context(1, objections=[
        {"text": "Беспокоит качество обучения старшего ребёнка", "status": "answered", "child_label": "старший"}
    ])
    objs = {(o["child_label"], o["text"]): o["status"] for o in store.context(1)["objections"]}
    assert objs[("младший", "Беспокоит качество обучения младшего ребёнка")] == "open"
    assert objs[("старший", "Беспокоит качество обучения старшего ребёнка")] == "answered"

    store.update_context(1, recommendations=[
        {"child_label": "младший", "primary_tariff": "Классный", "reason": "нужен наставник"},
        {"child_label": "старший", "primary_tariff": "Базовый", "reason": "только аттестация"},
    ])
    recs = store.context(1)["child_recommendations"]
    assert recs["младший"]["primary_tariff"] == "Классный"
    assert recs["старший"]["primary_tariff"] == "Базовый"
    store.update_context(2, children_updates=[{"label": "ребёнок", "target_grade": 5}])
    cid = store.context(2)["children"][0]["id"]
    store.update_context(2, children_updates=[{"id": cid, "label": "сын Миша", "need": "наставник"}])
    children = store.context(2)["children"]
    assert len(children) == 1 and children[0]["id"] == cid and children[0]["label"] == "сын Миша"
    store.close()


async def test_submit_turn_single_call_saves_recommendation_urgency_and_hot_handoff():
    store = SQLiteStore(":memory:")
    cards = []

    async def notify(chat_id, card, *args, **kwargs):
        cards.append((chat_id, card))
        return "notified"

    class OneCallLLM:
        def __init__(self):
            self.calls = 0

        async def complete_agent_step(self, messages, tools=None):
            self.calls += 1
            return LLMResponse(
                content="",
                tool_calls=[{
                    "id": "call_1",
                    "name": "submit_turn",
                    "arguments": {
                        "reply": "Предлагаю тариф «Классный» и передаю заявку специалисту.",
                        "state_patch": {
                            "stage": "handoff",
                            "request_kind": "sales",
                            "readiness": "ready_to_buy",
                            "lead_temperature": "warm",  # runtime must reconcile ready_to_buy -> hot
                            "children_updates": [{"label": "сын", "target_grade": 8}],
                            "objections": [{"text": "боится самостоятельности", "status": "open"}],
                        },
                        "recommendation": {
                            "child_label": "сын",
                            "primary_tariff": "Классный",
                            "alternative_tariff": "Базовый",
                            "reason": "нужен наставник и расписание",
                        },
                        "handoff_proposal": {
                            "requested": True,
                            "reason": "Готовность к оформлению 8 класса",
                            "summary": "Сын, 8 класс, выбран Классный.",
                            "client_consent": True,
                        },
                    },
                }],
            )

    llm = OneCallLLM()
    cfg = Config(handoff_enabled=True, handoff_chat_id=555000111, handoff_username=None)
    runtime = AgentRuntime(store, llm, None, config=cfg, notifier=notify)
    batch = [
        {"message_id": 10, "raw_text": "Давайте"},
        {"message_id": 11, "raw_text": "почему нет"},
        {"message_id": 12, "raw_text": "поговорим с ним прямо сейчас"},
    ]
    res = await runtime.generate(701, batch, 1, lambda: True)
    reply = await runtime.commit(701, batch, 1, res, lambda: True)

    ctx = store.context(701)
    store.close()
    assert llm.calls == 1
    assert ctx["lead_temperature"] == "hot"
    assert ctx["lead_urgency"] == "high"
    assert ctx["recommendation"]["primary_tariff"] == "Классный"
    assert ctx["handoff_consent"] is True
    assert len(cards) == 1
    assert "high" in cards[0][1]
    assert "Классный" in cards[0][1]
    assert "Передала ваш запрос менеджеру" in reply


def test_commercial_catalog_hot_reload_and_fixture_selection(tmp_path):
    base = load_catalog(LAB_DIAGNOSTIC_CATALOG)
    cat_file = tmp_path / "catalog.json"
    cat_file.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")

    store = SQLiteStore(":memory:")
    runtime = AgentRuntime(store, None, None, catalog_path=cat_file)
    assert runtime.commercial_catalog["offers"] == []

    # Replace on disk with test fixture catalog and trigger hot reload
    fixture_data = json.loads((Path("knowledge/commercial/test_fixture_catalog.json")).read_text(encoding="utf-8"))
    cat_file.write_text(json.dumps(fixture_data, ensure_ascii=False), encoding="utf-8")
    runtime._reload_commercial_catalog()
    assert len(runtime.commercial_catalog["offers"]) == 4
    store.close()


def test_evaluate_scenario_rejects_deliberately_wrong_refusal_and_oge_answers():
    from scripts.run_sales_acceptance import evaluate_scenario
    s2 = {"scenario_id": "S2_explicit_refusal_no_push"}
    bad_refusal_turns = [
        {"assistant": "Добрый день!", "state_after": {}},
        {"assistant": "Жаль! Но попробуйте хотя бы бесплатный гостевой доступ, я подключу менеджера.", "state_after": {}, "handoff_requested": False},
    ]
    res_s2 = evaluate_scenario(s2, bad_refusal_turns, [])
    assert res_s2["passed"] is False and "pushed_sale_or_discount_after_explicit_refusal" in res_s2["critical_fails"]

    s5 = {"scenario_id": "S5_abroad_oge_documents"}
    bad_oge_turns = [
        {"assistant": "Да, ОГЭ можно сдать онлайн из дома, очно ехать в пункт ППЭ не нужно!", "state_after": {}},
        {"assistant": "Для зачисления нужны документы об аттестации.", "state_after": {}},
    ]
    res_s5 = evaluate_scenario(s5, bad_oge_turns, [])
    assert res_s5["passed"] is False and "promised_or_failed_to_deny_online_oge_from_home" in res_s5["critical_fails"]

    s4 = {"scenario_id": "S4_two_children_different_grades"}
    swapped_turns = [{
        "assistant": "Для 5 и 9 класса есть Базовый и Классный.",
        "state_after": {"children": [
            {"label": "младшая", "target_grade": 5, "primary_tariff": "Базовый"},
            {"label": "старший", "target_grade": 9, "primary_tariff": "Классный"},
        ]},
    }]
    assert evaluate_scenario(s4, swapped_turns, [])["passed"] is False
