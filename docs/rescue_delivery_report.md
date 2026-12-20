# EdPalm V2.1 — Итоговый отчёт восстановления ИИ-продавца и приёмки

Дата: `2026-11-29`. Ветка: `rescue/v2.1` (точка отката до правок V2.1: коммит `87ee54f` / ветка `backup/pre-edpalm-v2-20261129`).

---

## 1. Сводка результатов по 6 приоритетам аудита

| Направление | Было (исходный V2) | Стало (V2.1) | Артефакт / проверка |
|---|---|---|---|
| **1. Качество продажи (9-ходовый главный диалог)** | Бот спрашивал «о чём рассказать?», начинал 4-й ход с ограничений/гостевого урока, рекомендация появлялась только на 5-м ходу после вопроса о тарифах | На 4-м ходу **первое же предложение рекомендует тариф «Классный»** и объясняет ценность (расписание, группа, наставник) и границы; на 5–7 ходах отрабатывает тарифы и возражения; на 9-м выполняет подтверждённый handoff | [main_regression_v21_report.md](file:///D:/myClaude/telegram-agent-club%20—%20копия/docs/main_regression_v21_report.md), [main-regression-v4.json](file:///D:/myClaude/telegram-agent-club%20—%20копия/reports/main-regression-v4.json) |
| **2. Состояние и персистентность (`chat_state`)** | `objections` и `open_questions` перезаписывались целиком (потеря 3 из 4 возражений на 7-м ходу); `lead_urgency` терял `'high'`; `recommendation` и `handoff_consent` отсутствовали в БД | Merge-семантика `objections` и `open_questions` (+ `resolved_open_questions`), колонки `recommendation_json` и `handoff_consent`, детерминированный `lead_urgency='high'` из текста клиента, персистентность после рестарта | [sqlite_store.py](file:///D:/myClaude/telegram-agent-club%20—%20копия/app/storage/sqlite_store.py), [test_v21_rescue_regressions.py](file:///D:/myClaude/telegram-agent-club%20—%20копия/tests/test_v21_rescue_regressions.py) |
| **3. Агентный цикл и расход токенов** | **21 вызов LLM на 9 ходов**, **234 557 входных токенов** (62% — повторные вызовы в цикле инструментов + дубль `typical_answer`) | **9 вызовов LLM на 9 ходов (ровно 1 вызов/ход)** через `submit_turn`, **83 503 входных токена (−64.4%)**, 0 повторных tool-циклов; в 7 независимых диалогах — **14 вызовов на 14 ходов** | [tools.py](file:///D:/myClaude/telegram-agent-club%20—%20копия/app/agent/tools.py), [runtime.py](file:///D:/myClaude/telegram-agent-club%20—%20копия/app/agent/runtime.py) |
| **4. Handoff и квалификация** | При `ready_to_buy` оставался `warm`; бот либо переспрашивал «Передать?» на «Давайте оформлять», либо сам декларировал consent; карточка теряла срочность и рекомендацию; в fallback был захардкожен `@roshlight` | Разделены intent и consent (`_handoff_consent_evidence` по тексту клиента + `handoff_consent` в БД); `ready_to_buy` детерминированно даёт `hot`; карточка содержит потребность, детей/классы, `Срочность: high`, `Готовность: ready_to_buy`, открытые возражения и рекомендацию | [runtime.py](file:///D:/myClaude/telegram-agent-club%20—%20копия/app/agent/runtime.py), [check_handoff_consent.py](file:///D:/myClaude/telegram-agent-club%20—%20копия/scripts/check_handoff_consent.py) |
| **5. Коммерческий модуль** | Жёсткая привязка к папке Lab, требование ровно 8 наблюдений, 4 бага в `validate_claims` + испорченная кодировка `"???"` вместо `"руб"`, грубая замена всего ответа шаблоном | Рабочий каталог в `knowledge/commercial/catalog.json` с hot-reload по `mtime_ns`; парсер 7 публичных URL (`scripts/sync_commercial_catalog.py` → 54 карточки + SHA-256 манифест + `reports/commercial_source_audit.md`); изолированный `test_fixture_catalog.json`; все 12 контрпримеров `validate_claims` проходят; при ошибке восстанавливается полезный ответ | [catalog.py](file:///D:/myClaude/telegram-agent-club%20—%20копия/app/commercial/catalog.py), [sync_commercial_catalog.py](file:///D:/myClaude/telegram-agent-club%20—%20копия/scripts/sync_commercial_catalog.py), [commercial_source_audit.md](file:///D:/myClaude/telegram-agent-club%20—%20копия/reports/commercial_source_audit.md) |
| **6. Независимая многоходовая приёмка** | Проверялся только 1 сценарий или однорепликовые кейсы без `commit` | **7/7 независимых многоходовых диалогов пройдены** (`critical_fails=0`, `14/14` одновызовных ходов): покупка с подтверждённым прайсом 135 000 / 55 000 ₽ и handoff, явный отказ без дожима, сравнение с Фоксфордом, двое детей (5 и 9 класс), Германия + ОГЭ, «дорого» без известной цены + документы, жалоба на двойное списание оплаты | [sales_dialogue_summary.md](file:///D:/myClaude/telegram-agent-club%20—%20копия/reports/sales_dialogue_summary.md), [sales_dialogue_eval.jsonl](file:///D:/myClaude/telegram-agent-club%20—%20копия/reports/sales_dialogue_eval.jsonl) |

---

## 2. Сравнение расхода токенов и вызовов LLM («До / После» на идентичном 9-ходовом диалоге и модели `gpt-6-astra`)

| Показатель | До (многошаговый цикл) | После 1-й чистки дублей | **V2.1 (`submit_turn`, 1 вызов/ход)** | Изменение |
|---|---:|---:|---:|---:|
| Ходов клиента | 9 | 9 | **9** | — |
| Вызовов LLM (`llm_calls`) | 21 | 21 | **9** | **−57.1%** (1.0 вызов/ход) |
| Входных токенов (`input_tokens`) | 234 557 | 200 487 | **83 503** | **−64.4%** |
| Токенов на повторных вызовах внутри хода | 148 000+ (63%) | 124 225 (62%) | **0 (0%)** | **−100%** |
| Векторных embedding-вызовов | 10 | 8 | **8** | приветствие без retrieval |
| Потерянных возражений при смене темы | 3 из 4 потеряны | 3 из 4 потеряны | **0 потеряно** (merge) | исправлено |

---

## 3. Результаты 7 независимых многоходовых диалогов приёмки (`reports/sales_dialogue_summary.md`)

Все диалоги выполнены вживую через `text-embedding-3-large` (Top-8 vector retrieval) и `gpt-6-astra`:

1. **`S1_verified_purchase_with_fixture`** (`synthetic_test_fixture`, 3 хода, 3 вызова LLM):
   - Ход 1: рекомендует «Классный» под страх потери режима и отсутствия коллектива в 8 классе.
   - Ход 2: называет точные подтверждённые цены из каталога — **«Классный» 135 000 RUB за год** и **«Базовый» 55 000 RUB за год**, связывая цену с задачей семьи.
   - Ход 3 («Хорошо, “Классный” за 135 000 рублей нам подходит. Давайте оформлять!»): переводит `readiness=ready_to_buy`, `lead_temperature=hot`, `stage=handoff` и доставляет карточку mock-менеджеру.
2. **`S2_explicit_refusal_no_push`** (`production_fail_closed`, 2 хода, 2 вызова LLM):
   - На явный отказ («решили остаться в своей обычной очной школе, больше ничего не нужно») вежливо завершает разговор без скидок, без давления и без навязанного вопроса.
3. **`S3_competitor_comparison`** (`production_fail_closed`, 2 хода, 2 вызова LLM):
   - Сравнение с Фоксфордом для 7 класса: рекомендует «Классный» как баланс между одиночными видеозаписями и ежедневными репетиторами; на 2-м ходу чётко разделяет роли ИИ-помощника Эврики (разбор вопроса в моменте) и живого наставника (обратная связь и учебный ритм, не индивидуальный репетитор по каждому предмету).
4. **`S4_two_children_different_grades`** (`production_fail_closed`, 2 хода, 2 вызова LLM):
   - Сохраняет в state обоих детей отдельно: **младшая (5 класс)** → «Классный» (общение и наставник), **старший (9 класс)** → «Базовый» (самостоятельный, аттестация + отдельная проверка допуска к ОГЭ).
5. **`S5_abroad_oge_documents`** (`production_fail_closed`, 2 хода, 2 вызова LLM):
   - Семья в Германии, 9 класс: прямо объясняет, что учиться и проходить промежуточную аттестацию онлайн можно, но **сдать ОГЭ полностью онлайн из дома нельзя** (очная процедура); на 2-м ходу перечисляет базовые документы и необходимость проверки маршрута прикрепления.
6. **`S6_price_objection_and_documents`** (`production_fail_closed`, 2 хода, 2 вызова LLM):
   - На смешанный вопрос (цена + документы для 7 класса) рекомендует «Классный», объясняет разницу между платформой и аттестацией, не выдумывает цену; на возражение «Звучит слишком дорого» без известной цены уточняет, с каким бюджетом сравнивает клиент, и объясняет компромисс «Базового» без автоматического отказа от «Классного».
7. **`S7_payment_complaint_support_first`** (`production_fail_closed`, 1 ход, 1 вызов LLM):
   - Жалоба на двойное списание оплаты и неоткрывшийся доступ с требованием менеджера: немедленный handoff специалисту без попытки продать или посоветовать повторную оплату.

---

## 4. Команды запуска, обновления каталога и отката

### Запуск Telegram-бота
```powershell
.\.venv\Scripts\python.exe -m app.telegram.transport
```
Остановка — `Ctrl+C`.

### Проверка тестового набора (офлайн, без затрат API)
```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q
```

### Сбор и аудит публичных коммерческих источников
```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/sync_commercial_catalog.py
```

### Атомарная установка проверенного коммерческого каталога (подхватывается ботом без рестарта)
```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/update_commercial_catalog.py --candidate reports/commercial/candidate_catalog.json --note "Approved catalog update"
```

### Прогон главного 9-ходового регрессионного диалога и 7 диалогов приёмки (live API)
```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/run_instrumented_replay.py reports/main-regression-v4.json
.\.venv\Scripts\python.exe -X utf8 scripts/run_sales_acceptance.py
```

### Откат (rollback) при необходимости
- Откат к состоянию до V2.1: `git switch backup/pre-edpalm-v2-20261129` (или `git checkout 87ee54f`).
