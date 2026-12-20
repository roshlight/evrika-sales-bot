import json
from pathlib import Path
import csv

import pytest
import asyncio

from app.agent.runtime import safe_reply
from app.agent.tools import TOOLS
from app.knowledge.retriever import KnowledgeRetriever
from app.storage.sqlite_store import SQLiteStore
from app.agent.runtime import AgentRuntime
from app.llm.llm_client import LLMResponse


@pytest.mark.parametrize('topic', [f'T{i:02}' for i in range(1, 28)])
def test_generated_topics(topic):
    data=json.loads((Path('knowledge/skills/topics')/f'{topic}.json').read_text(encoding='utf8'))
    assert data['id']==topic and data['provenance']['current_product_terms_verified'] is False

def test_generated_totals_titles_and_size():
    topics=[json.loads(p.read_text(encoding='utf8')) for p in sorted(Path('knowledge/skills/topics').glob('T*.json'))]
    assert sum(len(t['sections']) for t in topics)==405
    assert sum(len(t['dialogue_stages']) for t in topics)==108
    assert sum(len(t['new_variants']) for t in topics)==208
    assert sum(len(t['renewal_variants']) for t in topics)==216
    source_rows=[row for row in csv.reader(Path('SOURCE_MATERIALS/parsed_sheets/20_Tipy_obrasheniy.csv').open(encoding='utf-8-sig',newline='')) if row and any(cell.strip() for cell in row)][1:]
    source_titles={row[0]:row[1] for row in source_rows}
    assert all(t['title']==source_titles[t['id']] and t['title']!='Тема '+t['id'][1:] for t in topics)
    assert all(len(t['renewal_variants'])==8 for t in topics)
    assert all(len(t['new_variants'])==(0 if t['id']=='T03' else 8) for t in topics)
    stage=KnowledgeRetriever().load_sales_skill(['new_discovery'])[0]
    assert len(json.dumps(stage,ensure_ascii=False))<6000

@pytest.mark.parametrize('customer_type,other', [('new','renewal_variants'),('renewal','new_variants')])
def test_skill_customer_type_filter(customer_type,other):
    skill=KnowledgeRetriever().load_sales_skill(['T01'],customer_type=customer_type)[0]
    own='new_variants' if customer_type=='new' else 'renewal_variants'
    assert len(skill[own])==8 and other not in skill


def test_router_filters_and_stage_from_saved_context():
    r=KnowledgeRetriever()
    assert r.select_base_stage_skill({'lead_temperature':'support','customer_type':'renewal'})=='support_guard'
    assert r.select_base_stage_skill({'customer_type':'renewal'})=='renewal_discovery'
    assert r.select_base_stage_skill({'customer_type':'new','children':[{'current_grade':4}]})=='new_recommendation'
    loaded=r.load_sales_skill(['new_discovery','renewal_discovery','T27','nonsense'],customer_type='new')
    assert [x['id'] for x in loaded]==['new_discovery','T27']
    assert all('price' not in json.dumps(x).lower() for x in loaded)


def test_qualification_migrates_and_persists():
    store=SQLiteStore(':memory:')
    store.update_context(9,qualification_updates={'goal':'math','timeline':'soon'})
    assert store.context(9)['qualification']=={'goal':'math','timeline':'soon'}


def test_tool_and_internal_code_filters():
    assert all(t['function']['name'] not in ('load_sales_skill','search_consultation_guidance') for t in TOOLS)
    reply=safe_reply('S01 E33 D01 T01 P0001')
    assert not any(code in reply for code in ('S01','E33','D01','T01','P0001'))


def test_runtime_read_tool_result_reaches_model_before_final_answer():
    class LLM:
        def __init__(self): self.calls=0; self.messages=None
        async def complete_agent_step(self,messages,tools):
            self.calls+=1
            self.messages=messages
            if self.calls==1:
                return LLMResponse(content='Here is the answer.',tool_calls=[{'id':'x','name':'search_school_knowledge','arguments':{'query':'оплата обучения'}}])
            return LLMResponse(content='final')
    class Retriever:
        def search(self, query, **kwargs):
            return [{'id':'R001','chunk':{'text':'Оплата и образовательные услуги','title':'Услуги'},'provenance':{'sources':['S01']}}]
    store=SQLiteStore(':memory:'); llm=LLM(); r=AgentRuntime(store,llm,Retriever(),catalog_path=Path('reports/commercial/candidate_catalog.json'))
    result=asyncio.run(r.generate(404,[{'raw_text':'расскажите про оплату обучения','message_id':1}],1,lambda:True))
    # Prose written before a read tool returns is not final: retrieved evidence must reach the model.
    assert result.content=='final' and llm.calls==2
    assert 'Оплата и образовательные услуги' in llm.messages[-1]['content']
