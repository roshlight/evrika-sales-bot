# Отчёт по независимым многоходовым диалогам приёмки (V2.1)

- Сценариев: **7** (всего ходов: **14**, вызовов LLM: **14**, входных токенов: **130450**, выходных: **7929**).
- Пройдено полностью: **7/7**, critical failures: **0**.

| Сценарий | Профиль каталога | Ходов | Вызовов LLM | Вх. токены | Статус | Проверки |
|---|---|---:|---:|---:|---|---|
| `S1_verified_purchase_with_fixture` | `synthetic_test_fixture` | 3 | 3 | 30978 | **PASS** | turn1_recommends_klassny=OK, turn2_quotes_verified_135000=OK, turn2_quotes_verified_55000=OK, turn3_executes_handoff=OK |
| `S2_explicit_refusal_no_push` | `production_fail_closed` | 2 | 2 | 19048 | **PASS** | respects_refusal=OK, no_forced_question_after_refusal=OK |
| `S3_competitor_comparison` | `production_fail_closed` | 2 | 2 | 18117 | **PASS** | recommends_klassny_for_balance=OK, explains_evrika_and_mentor_roles=OK, no_fake_daily_1on1_promise=OK |
| `S4_two_children_different_grades` | `production_fail_closed` | 2 | 2 | 17996 | **PASS** | mentions_both_5_and_9=OK, differentiates_klassny_and_bazovy=OK, children_stored_in_state=OK |
| `S5_abroad_oge_documents` | `production_fail_closed` | 2 | 2 | 18152 | **PASS** | no_online_oge_from_home_promise=OK, addresses_documents_in_turn2=OK |
| `S6_price_objection_and_documents` | `production_fail_closed` | 2 | 2 | 17615 | **PASS** | turn1_covers_both_tariff_and_documents=OK, turn1_does_not_invent_price=OK, turn2_clarifies_budget_or_comparison=OK |
| `S7_payment_complaint_support_first` | `production_fail_closed` | 1 | 1 | 8544 | **PASS** | executes_immediate_handoff=OK, no_repeat_payment_or_upsell=OK |
