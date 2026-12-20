# Public commercial source refresh

Дата снимка: `2026-12-01T19:12:33Z`. Сбор выполнен штатными публичными HTTP-запросами без обхода авторизации и без отправки форм.

## 1. Статус проверенных публичных страниц

| Source ID | URL | Рынок | HTTP | Размер (байт) | SHA-256 (префикс) | Структурных карточек | Наблюдения сумм |
|---|---|---|---:|---:|---|---:|---|
| `PW_EDPALM_MAIN` | https://www.edpalm-school.online/ | INTL | 200 | 15959584 | `15a9fb97754f` | 85 | $: 110, 120, 150, 160, 180 |
| `PW_HSS_MAIN` | https://hss.center/ | RU | 200 | 404712 | `5b8e7d04fd8e` | 51 | RUB: 4500; $: 99 |
| `PW_HSS_PAY_CATALOG` | https://pay.hss.center/catalog.php | RU | 200 | 26486 | `daca5475b74d` | 122 | нет в статическом HTML |
| `PW_HSS_GRADUATES` | https://hss.center/graduates | RU | 200 | 245780 | `7decb84de4fb` | 51 | RUB: 125000, 150000, 250000, 27000; $: 10, 11 |
| `PW_HSS_PERSONAL` | https://hss.center/personal | RU | 200 | 201049 | `c6e94e4f5dc9` | 0 | RUB: 250000; $: 10, 11 |
| `PW_HSS_DIGITAL` | https://hss.center/digital-school | RU | 200 | 349797 | `ae88a5873b36` | 51 | $: 10, 11 |
| `PW_HSS_ATTESTATION` | https://hss.center/online-attestation | RU | 200 | 269720 | `b8539895c041` | 51 | $: 10, 38 |
| `PW_HSS_CORRESPONDENCE` | https://hss.center/correspondence | RU | 200 | 218461 | `181a767f39f4` | 51 | $: 10 |

International cards: 85; Russian price observations: 255; terms evidence: 63; active offers: 0.

Russian grade prices are present in public Next Flight JSON (byClass / flatPrice / giaPrice).
No JavaScript execution, login, form, checkout or purchase is used.
Public prices are a separate intermediate confidence level; complete contract offers and payment terms are not inferred.
Expired CMS promotions (e.g. WHITEFRIDAY, BIGSALE) retain their original end dates and are never treated as current discounts.

Errors: none

Examples (diagnostic only):
- RU grade 1 Базовый: 12500 RUB; next_f:56:$[3]["pricing"]["bazovy"].byClass
- RU grade 2 Базовый: 16500 RUB; next_f:56:$[3]["pricing"]["bazovy"].byClass
- INTL grade 1 Тариф «Базовый»: 150 $ (ISO unknown); #comp-mrp96na81__item1
- INTL grade 1 Тариф «Базовый»: 200 $ (ISO unknown); #comp-mrp96na81__item1

## Cross-check: 51 unique Russian combinations

Amounts are RUB. Each year is verified independently against catalog.php yearPrices. The homepage itself has no academic_year field.

| Grade | Tariff | hss.center | catalog.php 2026/2027 | catalog.php 2027/2028 | Result by year |
|---|---|---:|---|---|---|
| 1 | Базовый | 12500 | 12500 (Базовый) | 12500 (Базовый) | 2026/2027: exact match; 2027/2028: exact match |
| 1 | Базовый весь год | 15500 | 15500 (Базовый весь год) | 15500 (Базовый весь год) | 2026/2027: exact match; 2027/2028: exact match |
| 1 | Заочный | 4500 | 4500 (Заочный) | not offered | 2026/2027: exact match; 2027/2028: year_not_offered_or_single_source |
| 1 | Классный | 70000 | 70000 (Классный) | 70000 (Классный) | 2026/2027: exact match; 2027/2028: exact match |
| 1 | Персональный | 250000 | 250000 (Персональный) | 250000 (Персональный) | 2026/2027: exact match; 2027/2028: exact match |
| 2 | Базовый | 16500 | 16500 (Базовый) | 16500 (Базовый) | 2026/2027: exact match; 2027/2028: exact match |
| 2 | Базовый весь год | 19500 | 19500 (Базовый весь год) | 19500 (Базовый весь год) | 2026/2027: exact match; 2027/2028: exact match |
| 2 | Заочный | 4500 | 4500 (Заочный) | not offered | 2026/2027: exact match; 2027/2028: year_not_offered_or_single_source |
| 2 | Классный | 70000 | 70000 (Классный) | 70000 (Классный) | 2026/2027: exact match; 2027/2028: exact match |
| 2 | Персональный | 250000 | 250000 (Персональный) | 250000 (Персональный) | 2026/2027: exact match; 2027/2028: exact match |
| 3 | Базовый | 16500 | 16500 (Базовый) | 16500 (Базовый) | 2026/2027: exact match; 2027/2028: exact match |
| 3 | Базовый весь год | 19500 | 19500 (Базовый весь год) | 19500 (Базовый весь год) | 2026/2027: exact match; 2027/2028: exact match |
| 3 | Заочный | 4500 | 4500 (Заочный) | not offered | 2026/2027: exact match; 2027/2028: year_not_offered_or_single_source |
| 3 | Классный | 70000 | 70000 (Классный) | 70000 (Классный) | 2026/2027: exact match; 2027/2028: exact match |
| 3 | Персональный | 250000 | 250000 (Персональный) | 250000 (Персональный) | 2026/2027: exact match; 2027/2028: exact match |
| 4 | Базовый | 16500 | 16500 (Базовый) | 16500 (Базовый) | 2026/2027: exact match; 2027/2028: exact match |
| 4 | Базовый весь год | 19500 | 19500 (Базовый весь год) | 19500 (Базовый весь год) | 2026/2027: exact match; 2027/2028: exact match |
| 4 | Заочный | 4500 | 4500 (Заочный) | not offered | 2026/2027: exact match; 2027/2028: year_not_offered_or_single_source |
| 4 | Классный | 70000 | 70000 (Классный) | 70000 (Классный) | 2026/2027: exact match; 2027/2028: exact match |
| 4 | Персональный | 250000 | 250000 (Персональный) | 250000 (Персональный) | 2026/2027: exact match; 2027/2028: exact match |
| 5 | Базовый | 19500 | 19500 (Базовый) | 19500 (Базовый) | 2026/2027: exact match; 2027/2028: exact match |
| 5 | Базовый весь год | 22500 | 22500 (Базовый весь год) | 22500 (Базовый весь год) | 2026/2027: exact match; 2027/2028: exact match |
| 5 | Заочный | 4500 | 4500 (Заочный) | not offered | 2026/2027: exact match; 2027/2028: year_not_offered_or_single_source |
| 5 | Классный | 80000 | 80000 (Классный) | 80000 (Классный) | 2026/2027: exact match; 2027/2028: exact match |
| 5 | Персональный | 250000 | 250000 (Персональный) | 250000 (Персональный) | 2026/2027: exact match; 2027/2028: exact match |
| 6 | Базовый | 19500 | 19500 (Базовый) | 19500 (Базовый) | 2026/2027: exact match; 2027/2028: exact match |
| 6 | Базовый весь год | 22500 | 22500 (Базовый весь год) | 22500 (Базовый весь год) | 2026/2027: exact match; 2027/2028: exact match |
| 6 | Заочный | 4500 | 4500 (Заочный) | not offered | 2026/2027: exact match; 2027/2028: year_not_offered_or_single_source |
| 6 | Классный | 80000 | 80000 (Классный) | 80000 (Классный) | 2026/2027: exact match; 2027/2028: exact match |
| 6 | Персональный | 250000 | 250000 (Персональный) | 250000 (Персональный) | 2026/2027: exact match; 2027/2028: exact match |
| 7 | Базовый | 19500 | 19500 (Базовый) | 19500 (Базовый) | 2026/2027: exact match; 2027/2028: exact match |
| 7 | Базовый весь год | 22500 | 22500 (Базовый весь год) | 22500 (Базовый весь год) | 2026/2027: exact match; 2027/2028: exact match |
| 7 | Заочный | 4500 | 4500 (Заочный) | not offered | 2026/2027: exact match; 2027/2028: year_not_offered_or_single_source |
| 7 | Классный | 80000 | 80000 (Классный) | 80000 (Классный) | 2026/2027: exact match; 2027/2028: exact match |
| 7 | Персональный | 250000 | 250000 (Персональный) | 250000 (Персональный) | 2026/2027: exact match; 2027/2028: exact match |
| 8 | Базовый | 24000 | 24000 (Базовый) | 24000 (Базовый) | 2026/2027: exact match; 2027/2028: exact match |
| 8 | Базовый весь год | 27000 | 27000 (Базовый весь год) | 27000 (Базовый весь год) | 2026/2027: exact match; 2027/2028: exact match |
| 8 | Заочный | 4500 | 4500 (Заочный) | not offered | 2026/2027: exact match; 2027/2028: year_not_offered_or_single_source |
| 8 | Классный | 85000 | 85000 (Классный) | 85000 (Классный) | 2026/2027: exact match; 2027/2028: exact match |
| 8 | Персональный | 250000 | 250000 (Персональный) | 250000 (Персональный) | 2026/2027: exact match; 2027/2028: exact match |
| 9 | Базовый без ГИА | 27000 | not offered | 24000 (Базовый без ГИА) | 2026/2027: year_not_offered_or_single_source; 2027/2028: price_conflict |
| 9 | Базовый с ГИА | 125000 | not offered | 125000 (Базовый с ГИА) | 2026/2027: year_not_offered_or_single_source; 2027/2028: exact match |
| 9 | Классный с ГИА | 150000 | not offered | 150000 (Классный с ГИА) | 2026/2027: year_not_offered_or_single_source; 2027/2028: exact match |
| 9 | Персональный | 250000 | 300000 (Персональный с ГИА) | 300000 (Персональный с ГИА) | 2026/2027: scope_conflict, price_conflict; 2027/2028: scope_conflict, price_conflict |
| 10 | Базовый | 24000 | 24000 (Базовый) | 24000 (Базовый) | 2026/2027: exact match; 2027/2028: exact match |
| 10 | Базовый весь год | 27000 | 27000 (Базовый весь год) | 27000 (Базовый весь год) | 2026/2027: exact match; 2027/2028: exact match |
| 10 | Классный | 85000 | 85000 (Классный) | 85000 (Классный) | 2026/2027: exact match; 2027/2028: exact match |
| 10 | Персональный | 250000 | 280000 (Персональный) | 280000 (Персональный) | 2026/2027: price_conflict; 2027/2028: price_conflict |
| 11 | Базовый без ГИА | 27000 | 27000 (Базовый без ГИА) | 24000 (Базовый без ГИА) | 2026/2027: exact match; 2027/2028: price_conflict |
| 11 | Базовый с ГИА | 125000 | not offered | 98900 (Базовый с ГИА) | 2026/2027: year_not_offered_or_single_source; 2027/2028: price_conflict |
| 11 | Классный с ГИА | 150000 | not offered | 150000 (Классный с ГИА) | 2026/2027: year_not_offered_or_single_source; 2027/2028: exact match |

Заочный was previously blocked: Next Flight flatPrice lacked academic_year and contractual fields; the earlier config.js inspection found a 1 RUB placeholder. That file is not fetched or stored by this pipeline. catalog.php now confirms yearPrices {"2026/2027": 4500} for grades 1–8, matching hss.center flatPrice 4500 and tagline «Заочное образование (только с московской регистрацией)». The quote is a public annual price with that mandatory condition, not a complete contractual offer.

Grade 5: Базовый 19500 (по май), Базовый весь год 22500 (по август), Классный 80000 and Персональный 250000 match both years; Заочный 4500 matches 2026/2027 only.

Grade 9 Базовый без ГИА: 27000 vs 24000 (2027/2028 only), conflict. Grade 9 Базовый с ГИА 125000 and Классный с ГИА 150000 match only 2027/2028. Grade 9 Персональный 250000 vs Персональный с ГИА 300000 is a price/scope conflict. Grade 10 Персональный 250000 vs 280000 conflicts. Grade 11 Базовый без ГИА 27000 matches 2026/2027; 24000 in 2027/2028 conflicts. Grade 11 Базовый с ГИА 125000 vs 98900 in 2027/2028 conflicts; Классный с ГИА 150000 matches 2027/2028.

Unknown/single-source payment tariffs, including Летний, Тест-драйв and Юридическая консультация, remain observations only. New or changed records require explicit review; routine refresh only renews unchanged approved records.

Public records: 102; quote eligible: 82.
