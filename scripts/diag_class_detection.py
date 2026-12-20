import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.knowledge.retriever import grade_numbers, KnowledgeRetriever

texts = [
    "Добрый вечер, думаем в девятый но не знаем какой именно тариф нам подходит",
    "думаем в девятый",
    "в девятом классе",
    "9 класс",
    "в 9-й класс",
    "ребёнок в девятом",
    "идём в десятый",
    "в первый раз к вам обращаюсь",
    "второй ребёнок уже учится",
    "хотим в 11 класс",
    "перешли в восьмой класс",
    "нужен десятый",
    "планируем одиннадцатый",
    "сын заканчивает девятый",
]

print("GRADE DETECTION (grade_numbers):")
for t in texts:
    print(f"  {t!r} -> {sorted(grade_numbers(t))}")

print("\nMODEL-LIKE QUERIES WITHOUT GRADE PARAM:")
r = KnowledgeRetriever()
for q in [
    "цены 9 класс",
    "стоимость тарифов для 9 класса",
    "тарифы девятый класс",
    "направления и цены",
    "Базовый с ГИА 9 класс",
    "распишите цены для девятого класса",
    "сколько стоит обучение в девятом классе",
    "сколько будет стоить каждое направление распишите пожалуйста",
]:
    raw = r.search_school_knowledge(query=q)
    prices = [(x.get("name"), x.get("price")) for x in raw["records"]]
    print(f"  {q!r} -> records={len(raw['records'])} price_found={raw['verified_price_found']} "
          f"available_grades={raw.get('available_grades')} {prices}")
