import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.knowledge.retriever import KnowledgeRetriever
from app.agent.runtime import project_school_knowledge, CATALOG_PUBLIC_FIELDS

print("PUBLIC FIELDS:", CATALOG_PUBLIC_FIELDS)
raw = KnowledgeRetriever().search_school_knowledge("сколько стоит 9 класс", grade=9)
proj = project_school_knowledge(raw)
print(json.dumps(proj, ensure_ascii=False, indent=2))
