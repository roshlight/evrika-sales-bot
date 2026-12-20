import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.knowledge.retriever import KnowledgeRetriever
from app.agent.runtime import project_school_knowledge

r = KnowledgeRetriever()

queries = [
    ("А сколько будет стоить каждое направление распишите пожалуйста", None),
    ("А сколько будет стоить каждое направление распишите пожалуйста", 9),
    ("распишите что вы знаете какие цены у вас есть вообще", 9),
    ("сколько стоит 9 класс", 9),
]

for q, grade in queries:
    raw = r.search_school_knowledge(query=q, grade=grade)
    proj = project_school_knowledge(raw)
    print('=' * 70)
    print('QUERY:', q, '| grade param:', grade)
    print('verified_fact_found:', raw['verified_fact_found'], '| price_found:', raw['verified_price_found'])
    print('records:', len(raw['records']))
    for rec in proj['records']:
        print('   ', json.dumps({k: rec.get(k) for k in ('name', 'grades', 'price', 'price_status')}, ensure_ascii=False))
