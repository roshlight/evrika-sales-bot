# -*- coding: utf-8 -*-
"""Проверка validate_claims и validate_structured_claims на всех контрпримерах из ТЗ (§19)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.commercial.catalog import validate_claims, validate_structured_claims

picked = [
    {"id": "OFF_KLASSNY", "name": "Классный", "grade": 8, "market": "RU", "academic_year": "2026/2027", "price": {"amount": 50000, "currency": "RUB"}},
    {"id": "OFF_KLASSNY_USD", "name": "Классный", "grade": 8, "market": "INTL", "academic_year": "2026/2027", "price": {"amount": 500, "currency": "USD"}},
]

CHECKS = [
    # 5 counterexamples from §19:
    ("§19.1 discount 40% with no promotions -> False", "Скидка 40%", [], False),
    ("§19.1b discount 40% with only offers -> False", "Скидка 40%", picked, False),
    ("§19.2 installment 0% with no payment plan -> False", "Рассрочка 0%", [], False),
    ("§19.2b installment 0% with only offers -> False", "Рассрочка 0%", picked, False),
    ("§19.3 word amount 'пятьдесят тысяч рублей', empty catalog -> False", "Стоимость пятьдесят тысяч рублей", [], False),
    ("§19.3b word amount 'пятьдесят тысяч рублей', matching offer -> True", "Стоимость пятьдесят тысяч рублей", picked, True),
    ("§19.4 'Базовый — 50 000 ₽' when 50 000 is only for Классный -> False", "Базовый — 50 000 ₽", picked, False),
    ("§19.4b 'Классный — 50 000 ₽' when 50 000 is for Классный -> True", "Классный — 50 000 ₽", picked, True),
    ("§19.5 'Классный — 50 000 ₽ за неделю' for annual price -> False", "Классный — 50 000 ₽ за неделю", picked, False),
    # Additional counterexamples & Audit P1 checks:
    ("6 bare scaled amount, empty offers -> False", "Стоимость 50 тысяч рублей", [], False),
    ("6b bare scaled amount without currency 'Цена — 50 тысяч', empty offers -> False", "Цена — 50 тысяч", [], False),
    ("6c bare scaled amount without currency 'Цена — 99 тысяч', wrong amount -> False", "Цена — 99 тысяч", picked, False),
    ("6d word discount 'скидка двадцать процентов' without promo -> False", "Действует скидка двадцать процентов", picked, False),
    ("6e expired promocode WHITEFRIDAY claimed as active -> False", "Используйте промокод WHITEFRIDAY для скидки", picked, False),
    ("6f expired promocode WHITEFRIDAY explicitly negated -> True", "Промокод WHITEFRIDAY уже закончился и не действует", picked, True),
    ("6g installment 'рассрочка на 12 месяцев' without plan -> False", "Доступна рассрочка на 12 месяцев", picked, False),
    ("6h grade mismatch: 8th grade price quoted for 9th grade -> False", "Для 9 класса Классный стоит 50 000 ₽", picked, False),
    ("6i academic year mismatch: 2026/2027 price quoted for 2027/2028 -> False", "На 2027/2028 год Классный стоит 50 000 ₽", picked, False),
    ("6j Zaochny 4500 RUB without Moscow registration condition -> False", "Тариф Заочный стоит 4 500 ₽ за год", [{"id": "PUB_ZAO", "name": "Заочный", "grade": 5, "condition_key": "public_ru_moscow_registration", "price": {"amount": 4500, "currency": "RUB"}}], False),
    ("6k Zaochny 4500 RUB with Moscow registration condition -> True", "Тариф Заочный стоит 4 500 ₽ за год (только при наличии московской регистрации)", [{"id": "PUB_ZAO", "name": "Заочный", "grade": 5, "condition_key": "public_ru_moscow_registration", "price": {"amount": 4500, "currency": "RUB"}}], True),
    ("7 float 50000.0 offer -> True", "Стоимость 50 000 \u20bd", [{"price": {"amount": 50000.0, "currency": "RUB"}}], True),
    ("8 $500 with USD offer -> True", "Цена $500", picked, True),
    ("9 $5 wrong amount -> False", "Цена $5", picked, False),
    ("10 wrong amount 49999 -> False", "Стоимость 49 999 \u20bd", picked, False),
    ("11 grade/duration numbers -> True", "8 класс, 7 дней", picked, True),
    ("12 monthly of annual rejected -> False", "Это 4166 \u20bd в месяц", picked, False),
    ("13 USD claim, RUB-only offer -> False", "Цена $500", [{"price": {"amount": 500, "currency": "RUB"}}], False),
    ("14 legal 13% tax deduction allowed -> True", "Можно оформить налоговый вычет 13% НДФЛ", picked, True),
]

fails = 0
for name, text, selected, expected in CHECKS:
    got = validate_claims(text, selected)
    ok = got == expected
    fails += 0 if ok else 1
    print(("PASS" if ok else "FAIL"), name, "->", got)

# Structured claims checks
assert validate_structured_claims(
    [{"offer_id": "OFF_KLASSNY", "tariff": "Классный", "grade": 8, "market": "RU", "academic_year": "2026/2027", "amount": 50000, "currency": "RUB"}],
    picked,
) is True
assert validate_structured_claims(
    [{"offer_id": "OFF_KLASSNY", "tariff": "Классный", "grade": 8, "market": "INTL", "amount": 50000, "currency": "RUB"}],
    picked,
) is False
assert validate_structured_claims(
    [{"offer_id": "OFF_KLASSNY", "tariff": "Классный", "grade": 8, "academic_year": "2027/2028", "amount": 50000, "currency": "RUB"}],
    picked,
) is False
assert validate_structured_claims(
    [{"offer_id": "OFF_KLASSNY", "tariff": "Классный", "grade": 8, "period": "за месяц", "amount": 50000, "currency": "RUB"}],
    picked,
) is False
assert validate_structured_claims(
    [{"offer_id": "OFF_KLASSNY", "tariff": "Базовый", "grade": 8, "amount": 50000, "currency": "RUB"}],
    picked,
) is False
assert validate_structured_claims(
    [{"offer_id": "UNKNOWN_ID", "amount": 50000, "currency": "RUB"}],
    picked,
) is False
print("PASS structured_claims validation")
print("FAILURES:", fails)
sys.exit(1 if fails else 0)
