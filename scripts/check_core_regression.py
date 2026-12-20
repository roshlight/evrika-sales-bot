# -*- coding: utf-8 -*-
"""Локальные проверки 10 пунктов восстановления качества ядра V2.2."""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.formatting import split_into_bubbles
from app.agent.handoff_privacy import sanitize_unconfirmed_handoff_reply
from app.agent.runtime import AgentRuntime, _commercial_scope, _needs_commercial
from app.commercial.catalog import validate_claims
from app.llm.llm_client import LLMResponse
from app.storage.sqlite_store import SQLiteStore

# 1. Обычный ответ сохраняется побайтно после handoff sanitizer, если запрещённых утверждений нет.
plain = (
    "Здравствуйте! Конечно, расскажу. У нас дети учатся дистанционно на собственной платформе: "
    "изучают темы, смотрят уроки и выполняют задания в удобном темпе.\n\n"
    "Есть как самостоятельное обучение, так и формат с живым наставником, который помогает ребёнку организовать занятия.\n\n"
    "Для какого класса вы сейчас подбираете школу?"
)
assert sanitize_unconfirmed_handoff_reply(plain) == plain
print("PASS 1: ordinary reply preserved byte-for-byte")

# 2. Ответ с абзацами разделяется на несколько Telegram-сообщений, а неподтверждённый handoff удаляется точечно.
bubbles = split_into_bubbles(sanitize_unconfirmed_handoff_reply(plain), 3)
assert len(bubbles) == 3, bubbles
mixed = (
    "Уверена, этот формат подойдёт.\n\n"
    "Менеджер уже подключён и скоро напишет вам.\n\n"
    "Есть вопросы по расписанию?"
)
sanitized = sanitize_unconfirmed_handoff_reply(mixed)
assert "подключён" not in sanitized
assert "Уверена, этот формат подойдёт." in sanitized and "Есть вопросы по расписанию?" in sanitized
print("PASS 2: multi-bubble split and surgical handoff sanitization work")

# 3. «На этот», «текущий» и естественные продолжения ценовых запросов получают нужный коммерческий контекст.
store = SQLiteStore(":memory:")
store.update_context(
    1,
    country="RU",
    children_updates=[{"label": "дочь", "current_grade": 7, "primary_tariff": "Классный"}],
)
ctx1 = store.context(1)
assert _commercial_scope("На этот", ctx1)["request"]["academic_year"] == "2026/2027"
assert _commercial_scope("текущий", ctx1)["request"]["academic_year"] == "2026/2027"
assert _needs_commercial("На этот", ctx1, [{"role": "assistant", "content": "На какой учебный год планируете обучение стоимости?"}])
print("PASS 3: 'На этот' and 'текущий' resolve to 2026/2027 and trigger commercial context")

# 4. В модели нет 43 просроченных акций, коммерческий контекст компактен и автоматически доступен при известном классе и рынке.
captured = {}


class CapturingLLM:
    def __init__(self, reply_text, patch=None, handoff=None):
        self.reply_text = reply_text
        self.patch = patch or {}
        self.handoff = handoff or {"requested": False}

    async def complete_agent_step(self, messages, tools=None):
        captured["payload"] = json.loads(messages[1]["content"].split(": ", 1)[1])
        return LLMResponse(
            content="",
            tool_calls=[
                {
                    "id": "1",
                    "name": "submit_turn",
                    "arguments": {
                        "reply": self.reply_text,
                        "state_patch": self.patch,
                        "handoff_proposal": self.handoff,
                    },
                }
            ],
        )


class DummyRetriever:
    def search(self, *a, **kw):
        return []


rt = AgentRuntime(
    store,
    CapturingLLM(
        "Понимаю. Вы рассчитывали примерно на 50 тысяч, и основная разница здесь именно из-за сопровождения.\n\n"
        "Могу уточнить у менеджера, какие условия оплаты можем предложить по «Классному»."
    ),
    DummyRetriever(),
)
res_objection = asyncio.run(
    rt.generate(
        1,
        [{"message_id": 1, "raw_text": "Ого, дороговато конечно, мы рассчитывали тысяч на 50 примерно"}],
        1,
        lambda: True,
    )
)
cl = captured["payload"]["commercial_lookup"]
assert "expired_promotions" not in cl
assert len(cl.get("prices", [])) >= 1
print("PASS 4: 0 expired promotions in model payload; compact prices prepared automatically:", len(cl["prices"]))

# 5. Возражение «рассчитывали тысяч на 50» не воспринимается как неподтверждённая цена школы и не вываливает прайс.
assert "50 тысяч" in res_objection.content
assert "Базовый весь год" not in res_objection.content and "RUB" not in res_objection.content
print("PASS 5: customer budget '50 тысяч' preserved without full price list dump")

# 6. Вопрос о рассрочке не вызывает вывод полного прайса.
rt_installment = AgentRuntime(
    store,
    CapturingLLM(
        "По вопросу оплаты частями точный график платежей для вашего варианта лучше согласовать с менеджером при оформлении."
    ),
    DummyRetriever(),
)
res_installment = asyncio.run(
    rt_installment.generate(1, [{"message_id": 2, "raw_text": "А частями можно оплатить?"}], 2, lambda: True)
)
assert "частями" in res_installment.content
assert "Базовый весь год" not in res_installment.content and "RUB" not in res_installment.content
print("PASS 6: installment question answered directly without full price list dump")

# 7. Вопрос о наставнике / самостоятельном обучении не вызывает универсальную отписку о неизвестной цене.
rt_mentor = AgentRuntime(
    store,
    CapturingLLM(
        "На «Базовом» ребёнок занимается самостоятельно на платформе, а на «Классном» с ним работает живой наставник."
    ),
    DummyRetriever(),
)
res_mentor = asyncio.run(
    rt_mentor.generate(
        1,
        [{"message_id": 3, "raw_text": "А на Базовом ребёнок совсем самостоятельно учится или есть наставник?"}],
        3,
        lambda: True,
    )
)
assert "живой наставник" in res_mentor.content
assert "стоимость" not in res_mentor.content.lower()
print("PASS 7: mentor/self-study question has no artificial price disclaimer")

# 8. Корректные данные ребёнка сохраняются даже при наличии неподдерживаемого поля в children_updates.
store.update_context(
    1,
    children_updates=[
        {"label": "дочь", "current_grade": 7, "need": "поддержка наставника", "unexpected_llm_field": "ignored"}
    ],
)
saved_child = store.context(1)["children"][0]
assert saved_child["current_grade"] == 7 and saved_child["need"] == "поддержка наставника"
print("PASS 8: valid child fields saved when unsupported extra field is stripped")

# 9. Подтверждённые цены и условия не потеряны (подстановка [[price:p1]] работает детерминированно).
rt_price = AgentRuntime(
    store,
    CapturingLLM("Для седьмого класса подойдёт этот формат:\n\n[[price:p1]]"),
    DummyRetriever(),
)
res_price = asyncio.run(
    rt_price.generate(1, [{"message_id": 4, "raw_text": "А сколько за это платить нужно?"}], 4, lambda: True)
)
assert "80 000 ₽" in res_price.content and "Классный" in res_price.content
print("PASS 9: deterministic [[price:ID]] substitution renders verified amount and conditions")

# 10. Передача менеджеру и файл истории продолжают работать.
from app.config import Config

notified = []
files_sent = []
async def _notifier(cid, card):
    notified.append((cid, card))
    return "notified"

async def _file_sender(cid, path, **kw):
    files_sent.append((cid, Path(path).exists(), kw))
    return "sent"

rt_handoff = AgentRuntime(
    store,
    CapturingLLM(
        "Хорошо, передаю ваш запрос менеджеру.",
        handoff={"requested": True, "client_consent": True, "reason": "Оформление Классный 7 класс"},
    ),
    DummyRetriever(),
    config=Config(handoff_enabled=True, handoff_chat_id=999999),
    notifier=_notifier,
    file_sender=_file_sender,
)
res_handoff = asyncio.run(
    rt_handoff.generate(
        1,
        [{"message_id": 5, "raw_text": "Давайте, почему нет, поговорим с менеджером"}],
        5,
        lambda: True,
    )
)
ack = asyncio.run(
    rt_handoff.commit(
        1,
        [{"message_id": 5, "raw_text": "Давайте, почему нет, поговорим с менеджером"}],
        5,
        res_handoff,
        lambda: True,
    )
)
assert len(notified) == 1 and len(files_sent) == 1 and files_sent[0][1] is True
assert store.state(1)["bot_paused"] == 1
print("PASS 10: manager notification, history file export, and confirmed ack work")

# 11. (§10.1–10.3) Известен 5 класс (в т.ч. прописью «в пятом классе»), неизвестна страна и год, нет рекомендации:
# модель получает все 5 российских тарифов условно (conditional_market='RU', conditional_year=True),
# и предположения не записываются в context как подтверждённые факты.
store_g5 = SQLiteStore(":memory:")
rt_g5 = AgentRuntime(
    store_g5,
    CapturingLLM(
        "Для пятого класса с наставником подойдёт «Классный»:\n\n[[price:p4]]",
        patch={"country": "RU", "academic_year": "2026/2027", "children_updates": [{"label": "сын", "current_grade": 5, "academic_year": "2026/2027"}]},
    ),
    DummyRetriever(),
)
res_g5 = asyncio.run(
    rt_g5.generate(
        10,
        [{"message_id": 1, "raw_text": "У нас сын в пятом классе, сколько у вас стоит обучение с наставником?"}],
        1,
        lambda: True,
    )
)
g5_prices = captured["payload"]["commercial_lookup"].get("prices", [])
assert len(g5_prices) == 5, g5_prices
assert any(p["name"] == "Классный" and p.get("conditional_market") == "RU" and p.get("conditional_year") is True for p in g5_prices)
assert "Если планируете поступать на 2026/2027 учебный год и учиться из России: «Классный», 5 класс — 80 000 ₽ за год." in res_g5.content
asyncio.run(rt_g5.commit(10, [{"message_id": 1, "raw_text": "У нас сын в пятом классе"}], 1, res_g5, lambda: True))
ctx_g5 = store_g5.context(10)
assert not ctx_g5.get("country") and not ctx_g5.get("academic_year")
print("PASS 11: grade 5 without country/year gets all 5 conditional RU tariffs and does not persist assumed country/year")

# 12. (§10.4) Для 9 класса на текущий 2026/2027 учебный год не подставляется цена другого учебного года.
store_g9 = SQLiteStore(":memory:")
store_g9.update_context(11, children_updates=[{"label": "сын", "current_grade": 9}])
rt_g9 = AgentRuntime(
    store_g9,
    CapturingLLM("По стоимости перехода в девятом классе посреди учебного года я бы уточнила условия у нашего менеджера."),
    DummyRetriever(),
)
res_g9 = asyncio.run(
    rt_g9.generate(
        11,
        [{"message_id": 1, "raw_text": "Но скажите, сколько это стоит и сможет ли наш ребёнок учиться онлайн?"}],
        1,
        lambda: True,
    )
)
assert not captured["payload"]["commercial_lookup"].get("prices"), captured["payload"]["commercial_lookup"]
print("PASS 12: grade 9 current year has no substituted price from another academic year")

# 13. (§10.5) Чистое приветствие («Доброго вам утра!») обрабатывается локально без RAG и без LLM.
rag_called = False
class FailIfRagRetriever:
    def search(self, *a, **kw):
        global rag_called
        rag_called = True
        raise AssertionError("RAG should not run on pure greeting")

class FailIfLLM:
    async def complete_agent_step(self, *a, **kw):
        raise AssertionError("LLM should not run on pure greeting")

rt_greet = AgentRuntime(store_g9, FailIfLLM(), FailIfRagRetriever())
res_greet = asyncio.run(rt_greet.generate(11, [{"message_id": 2, "raw_text": "Доброго вам утра!"}], 2, lambda: True))
assert "Доброе утро" in res_greet.content and not rag_called
batch_greet = [{"message_id": 2, "raw_text": "Доброго вам утра!"}]
turn_greet = store_g9.begin_delivery(11, 2, batch_greet, res_greet.content, [res_greet.content])
store_g9.complete_delivery(turn_greet, 11, 2, batch_greet, "sent", 1)
print("PASS 13: pure greeting 'Доброго вам утра!' answered locally without RAG or LLM")
res_repeat_greet = asyncio.run(
    rt_greet.generate(
        11,
        [{"message_id": 3, "raw_text": "Доброе утро!"}],
        3,
        lambda: True,
    )
)
assert res_repeat_greet.content == "Чем могу помочь?"
print("PASS 14: repeated greeting in an ongoing conversation does not greet again")
print("ALL CHECKS PASSED")
