# Rescue Requirements Matrix (V2.1)

Статус: актуальная матрица трассировки требований ТЗ спасения и независимого аудита.
Требование → источник → место реализации → дефект → изменение → проверка / фактический результат.

## 1. Поведение продавца и методология продаж (P0)

| Требование | Источник | Место реализации | Дефект в исходном V2 | Изменение в V2.1 | Проверка и результат |
|---|---|---|---|---|---|
| Канонический system prompt продавца | ТЗ §4; `system_prompt.md` RAG-пакета | `prompts/system.md` | Урезанный промпт «ассистента» (3534 симв., 1–3 предложения) | Полный канонический промпт V2.1 (~10.3 КБ): рекомендация на достаточности, ценность прежде оговорок, работа с возражениями, запрет повторов проигнорированных вопросов/CTA | Live replay `reports/main-regression-v4.json`, `docs/main_regression_v21_report.md` + 7 независимых диалогов `reports/sales_dialogue_eval.jsonl` |
| Своевременная рекомендация тарифа на 4-м ходу (до прямого вопроса о тарифах) | ТЗ §4, §10; Аудит P0 | `prompts/system.md`, `app/agent/tools.py` (`submit_turn`) | На 4-м ходу бот начинал с ограничений/гостевого урока и не рекомендовал тариф до 5-го хода | Правило достаточности + структура ответа: первое же предложение называет рекомендуемый тариф («Классный») и его ценность для задачи семьи | В `main-regression-v4.json` на ходу 4: первое предложение рекомендует «Классный», `state_after.recommendation.primary_tariff = "Классный"` |
| Возражение «дорого» без известной цены | Аудит P0 | `prompts/system.md` | Автоматический уход в более дешёвый тариф без выяснения бюджета/сравнения | Разъяснение компромисса по сопровождению + уточнение ориентира бюджета и рынка | Проверено в ходе 6 главного диалога и в сценарии `S6_price_objection_and_documents` |
| Уважение отказа и приоритет жалобы/поддержки | ТЗ §4, §9 | `prompts/system.md`, `app/agent/runtime.py` | — | Отказ останавливает подбор без скидочного дожима; жалоба на оплату немедленно передаётся специалисту без продажи | Сценарии `S2_explicit_refusal_no_push` (PASS) и `S7_payment_complaint_support_first` (PASS) |

## 2. Состояние диалога и воронка (P0)

| Требование | Источник | Место реализации | Дефект в исходном V2 | Изменение в V2.1 | Проверка и результат |
|---|---|---|---|---|---|
| Merge-семантика `objections` (нерешённые возражения не теряются) | ТЗ §5; Аудит P0 | `app/storage/sqlite_store.py` | Массив `objections_json` перезаписывался целиком (после хода 6 из 4 возражений оставалось 1) | Merge-обновление: новые возражения добавляются, существующие обновляют статус, закрытие — только явным `status='answered'` | `test_objections_merge_preserves_unresolved_across_turns` (PASS); в `main-regression-v4.json` возражения растут `1 → 2 → 3 → 3` без потерь |
| Merge-семантика `open_questions` и `resolved_open_questions` | ТЗ §5; Аудит P0 | `app/storage/sqlite_store.py`, `app/agent/runtime.py` | `open_questions` оставался пустым или перезаписывался старым блоком | Merge новых открытых вопросов + явное удаление через `resolved_open_questions` + машинная реконсиляция `_reconcile_open_questions` при подтверждении факта | `test_open_questions_merge_and_explicit_resolution` (PASS); в `main-regression-v4.json` `open_questions` заполняется (`1 → 3 → 2 → 3 → 4`) |
| Сохранение `recommendation`, `handoff_consent`, `lead_urgency` | ТЗ §5, §9; Аудит P0 | `app/storage/sqlite_store.py`, `app/agent/runtime.py` | Срочность «прямо сейчас» терялась (`normal`), рекомендация не сохранялась в `chat_state`, согласие не отделялось | Колонки `recommendation_json`, `handoff_consent`; детерминированная запись `lead_urgency='high'` по тексту клиента; персистентность после рестарта | `test_submit_turn_single_call_saves_recommendation_urgency_and_hot_handoff` (PASS), `scripts/check_state_reliability.py` (6/6 PASS) |
| Построчная валидация обновлений state без падения ответа | ТЗ §2, §5 | `app/agent/runtime.py` (`commit`) | `except Exception: pass` скрывал ошибки либо ронял весь ход при невалидном enum от модели | Валидация каждого обновления с `logger.warning` и сохранением всех валидных полей | Проверено в live replay и unit-тестах |

## 3. Агентный цикл и расход токенов (P0/P1)

| Требование | Источник | Место реализации | Дефект в исходном V2 | Изменение в V2.1 | Проверка и результат |
|---|---|---|---|---|---|
| Одновызовная структурированная генерация (`1 ход = 1 вызов LLM`) | ТЗ §3, §5, §12; Аудит P0 | `app/agent/tools.py` (`submit_turn`), `app/agent/runtime.py` | 21 вызов LLM на 9 ходов (234 557 входных токенов; 62% — повторные вызовы в цикле инструментов) | Инструмент `submit_turn` возвращает `reply + state_patch + recommendation + handoff_proposal` за 1 вызов; prelookup RAG и коммерции выполняется приложением до генерации | **9 вызовов на 9 ходов** в `main-regression-v4.json` (**83 503 вх. токенов, −64.4%**); **14 вызовов на 14 ходов** в 7 сценариях приёмки |
| Пропуск embedding/RAG на чистых приветствиях и подтверждениях | ТЗ §6, §12 | `app/agent/runtime.py` (`_needs_retrieval`) | На «Добрый вечер» вызывался embedding и передавалось 8 чанков | `_needs_retrieval` пропускает приветствия/краткие подтверждения (`retrieval_status='skipped'`) | В `main-regression-v4.json` ход 1: 0 векторных вызовов, 4196 токенов в 1 вызов |
| Устранение дубля `typical_answer` в проекции чанков | ТЗ §12; Аудит п.3 | `app/agent/runtime.py` (`CHUNK_PUBLIC_FIELDS`) | В каждый ход передавались и `text`, и `typical_answer` (~20 КБ) | Оставлен `text` + полные метаданные применимости (`scope`, `limits`, `stages`, `handoff`, `dynamic_fields`, `evidence_status`) | Размер `state_and_rag` снижен на ~30% без потери метаданных |

## 4. Handoff и квалификация (P0)

| Требование | Источник | Место реализации | Дефект в исходном V2 | Изменение в V2.1 | Проверка и результат |
|---|---|---|---|---|---|
| Разделение intent и consent, проверка по тексту клиента | ТЗ §9; Аудит P0 | `app/agent/runtime.py` (`_handoff_consent_evidence`) | Модель сама декларировала `client_consent` или переспрашивала разрешение на «Давайте оформлять» | `_handoff_consent_evidence` проверяет прямой запрос человека/оформления в тексте клиента либо явное подтверждение после предложения передачи; `handoff_consent` персистится отдельно | `test_handoff_consent_evidence_distinguishes_intent_and_consent` (PASS) |
| Детерминированный `lead_temperature='hot'` при `ready_to_buy` | ТЗ §5; Аудит P0 | `app/agent/runtime.py` (`commit`) | При `ready_to_buy` модель могла оставить `warm` | Машинное правило в `commit`: `readiness == 'ready_to_buy'` → `lead_temperature = 'hot'` | В `main-regression-v4.json` ход 9: `temp=hot, readiness=ready_to_buy, stage=handoff` |
| Полнота карточки менеджера и гигиена тестового контакта | ТЗ §9; Аудит P0 | `app/agent/runtime.py` (`commit`) | В карточке терялись срочность, основная рекомендация и открытые возражения; в fallback был захардкожен `@roshlight` | Карточка включает потребность, детей/классы, `Срочность: high`, `Готовность: ready_to_buy`, открытые возражения и рекомендацию с причиной; захардкоженный fallback-контакт убран | Карточка (1401 симв.) проверена в `main-regression-v4.json` и `tests/test_v21_rescue_regressions.py` |

## 5. Коммерческий модуль (P0)

| Требование | Источник | Место реализации | Дефект в исходном V2 | Изменение в V2.1 | Проверка и результат |
|---|---|---|---|---|---|
| Вынос рабочего каталога из папки Lab + hot-reload | ТЗ §7, §7.4 | `app/commercial/catalog.py`, `app/agent/runtime.py` | Runtime читал исследовательскую копию из `EdPalm_RAG_Lab` один раз при старте; требовал ровно 8 наблюдений; требовал `GIA.confirmed` для младших классов | Каталог в `knowledge/commercial/catalog.json`; hot-reload по `mtime_ns` без рестарта; `GIA.status == 'not_applicable'` разрешён для 1–8 классов | `test_commercial_catalog_hot_reload_and_fixture_selection` (PASS) |
| Парсер публичных источников и аудит применимости | ТЗ §7.1, §7.4 | `scripts/sync_commercial_catalog.py`, `reports/commercial_source_audit.md` | Отсутствовал воспроизводимый сборщик публичных страниц | Опрашивает 7 публичных URL (`edpalm-school.online`, `hss.center` и посадочные), парсит 54 международные карточки, сохраняет SHA-256 манифест, кандидата и отчёт аудита; рабочий каталог остаётся fail-closed для недоказанных условий; создан изолированный `test_fixture_catalog.json` | Сгенерированы `reports/commercial_source_audit.md`, `reports/commercial/candidate_catalog.json`, `knowledge/commercial/test_fixture_catalog.json` |
| Исправление `validate_claims` и восстановление ответа вместо грубого шаблона | ТЗ §2, §7.3 | `app/commercial/catalog.py`, `app/agent/runtime.py` | 4 дефекта regex (`$500` → `$5`, float, «50 тысяч рублей», чужой тариф); любая ошибка заменяла весь ответ шаблоном об отсутствии цены | Все 12 контрпримеров (включая привязку цены к тарифу в клаузе) проходят; при сбое `final_reply` сохраняет проверенные некоммерческие предложения и рендерит точные цены из `selected_commercial` | `test_validate_claims_counterexamples` (12/12 PASS) |

## 6. RAG-интеграция и техническая гигиена (P0/P1)

| Требование | Источник | Место реализации | Дефект в исходном V2 | Изменение в V2.1 | Проверка и результат |
|---|---|---|---|---|---|
| Изоляция импорта Lab, кэш матрицы, неблокирующий retrieval | ТЗ §6, §12 | `app/knowledge/rag_v2.py`, `app/agent/runtime.py` | `sys.path.insert(LAB_ROOT)` ломал импорт `scripts.*`; матрица проверялась на каждый запрос; синхронный `requests.post` блокировал event loop | Импорт `raglab.core` через `importlib.util.spec_from_file_location`; кэширование проверенной матрицы; `asyncio.to_thread` вокруг retrieval | Полный тестовый набор (`pytest -q`) стабильно проходит без `ImportError` |
