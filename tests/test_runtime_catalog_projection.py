"""Offline integration regressions for catalog fact projection and answer flow."""
from copy import deepcopy
import json

import pytest

from app.agent.runtime import AgentRuntime, project_school_knowledge, safe_reply
from app.knowledge.retriever import KnowledgeRetriever
from app.llm.llm_client import LLMResponse
from app.storage.sqlite_store import SQLiteStore

SOURCE = 'https://www.edpalm-school.online/'


def conflict_result():
    return KnowledgeRetriever().search_school_knowledge('Базовый с ГИА', grade=9)


def test_projection_exposes_max_duplicate_price_without_raw_evidence():
    original=conflict_result()
    before=deepcopy(original)
    result=project_school_knowledge(original)
    assert original == before
    assert result['verified_fact_found'] and result['verified_price_found']
    record=result['records'][0]
    assert record['price']==1600 and record['price_status']=='temporary_duplicate_max'
    assert record['duplicate_source_count']==2 and record['price_resolution_warning']
    assert record['price_resolution_warning'] in record['use_limits']
    assert record['description'] and record['source_url']==SOURCE
    assert record['retrieved_at'] and record['use_limits']
    assert record['academic_year'] is None
    assert record['approval_scope']=='user_authorized_public_website'
    serialized=json.dumps(result,ensure_ascii=False)
    for omitted in ('"evidence"','observed_price','"quote"','card_id','panel_id','tab_id','source_sha256','1200'):
        assert omitted not in serialized
    assert len(serialized)<len(json.dumps(original,ensure_ascii=False))
    assert {e['observed_price'] for e in original['records'][0]['evidence']}=={1200,1600}


def test_projection_recomputes_temporary_duplicate_max_from_provenance():
    value=conflict_result()
    value['verified_price_found']=True
    value['records'][0]['price']=1200
    result=project_school_knowledge(value)
    assert result['verified_price_found']
    assert result['records'][0]['price'] == 1600


def test_projection_preserves_known_from_price_currency_and_period():
    value=KnowledgeRetriever().search_school_knowledge('Классный',grade=3)
    result=project_school_knowledge(value)
    assert result['verified_price_found']
    record=result['records'][0]
    assert (record['price'],record['price_qualifier'],record['currency'],record['payment_period'])==(920,'from','USD','annual')


def test_safe_reply_does_not_censor_prices_or_urls_for_legacy_callers():
    text=f'Цена $1600 в год. Источник: {SOURCE}'
    assert safe_reply(text,verified=False)==text
    assert safe_reply(text,verified_price=False,allowed_urls=set(),allowed_price_values={1})==text


class CatalogLLM:
    def __init__(self, answer, query='Базовый с ГИА', grade=9):
        self.answer,self.query,self.grade=answer,query,grade
        self.messages=[]

    async def complete_agent_step(self,messages,tools):
        self.messages.append(deepcopy(messages))
        if len(self.messages)==1:
            return LLMResponse(tool_calls=[{'name':'search_school_knowledge','arguments':{'query':self.query,'grade':self.grade}}])
        return LLMResponse(self.answer)


@pytest.mark.parametrize('answer',[
    ('Базовый с ГИА: цена по источникам расходится, нужно уточнение.'),
    (f'Базовый с ГИА — $1600 в год. Подробнее: {SOURCE}'),
])
async def test_runtime_receives_deterministic_duplicate_max_without_raw_evidence(answer):
    store=SQLiteStore(':memory:')
    llm=CatalogLLM(answer)
    retriever=KnowledgeRetriever()
    original=deepcopy(retriever.catalog)
    result=await AgentRuntime(store,llm,retriever).generate(
        1,[{'message_id':1,'raw_text':'Базовый с ГИА для 9 класса'}],1,lambda:True)
    assert result.content==answer
    tool_messages=[m for m in llm.messages[-1] if m['role']=='tool']
    assert len(tool_messages)==1
    payload=json.loads(tool_messages[0]['content'])
    assert payload['verified_price_found'] and payload['records'][0]['price'] == 1600
    assert payload['records'][0]['price_status']=='temporary_duplicate_max'
    assert payload['records'][0]['price_resolution_warning']
    assert all('evidence' not in r for r in payload['records'])
    assert '1200' not in tool_messages[0]['content'] and '1600' in tool_messages[0]['content']
    assert retriever.catalog==original


async def test_runtime_known_price_and_source_url_remain_allowed():
    answer=f'Классный для 3 класса — от $920 в год. {SOURCE}'
    llm=CatalogLLM(answer,query='Классный',grade=3)
    result=await AgentRuntime(SQLiteStore(':memory:'),llm,KnowledgeRetriever()).generate(
        1,[{'message_id':1,'raw_text':'Классный для 3 класса'}],1,lambda:True)
    assert result.content==answer


async def test_runtime_passes_model_answer_without_price_permission_state():
    runtime=AgentRuntime(SQLiteStore(':memory:'),CatalogLLM('Цена от $920.',query='Классный',grade=3),KnowledgeRetriever())
    first=await runtime.generate(1,[{'message_id':1,'raw_text':'Классный для 3 класса'}],1,lambda:True)
    assert first.content=='Цена от $920.'
    runtime.llm=CatalogLLM('Цена $1600.')
    second=await runtime.generate(1,[{'message_id':2,'raw_text':'Базовый с ГИА 9 класс'}],2,lambda:True)
    assert second.content=='Цена $1600.'


@pytest.mark.parametrize('answer,query,grade',[
    ('Price: 3000 USD per year.','Персональный',6),
    ('Price: $3000 per year.','Персональный',6),
    ('Персональный — 3500 USD в год.','цена',6),
    ('Персональный — $3000 в год.','цена',6),
    ('Классный — $1100 в год.','цена',6),
    ('Классный — 1100 USD в год.','цена',6),
    ('Классный — $9999 в год.','Классный',7),
    ('Классный — 3000 USD в год.','Классный',7),
])
async def test_model_answer_is_not_censored_by_conflicts_or_lookup_scope(answer,query,grade):
    llm=CatalogLLM(answer,query,grade)
    result=await AgentRuntime(SQLiteStore(':memory:'),llm,KnowledgeRetriever()).generate(
        1,[{'message_id':1,'raw_text':query}],1,lambda:True)
    assert result.content==answer
    if query=='цена':
        payload=json.loads(next(m['content'] for m in llm.messages[-1] if m['role']=='tool'))
        assert payload['verified_price_found']
        assert 'price_claims_allowed_this_turn' not in payload
        assert 'Do not state any monetary amount' not in payload['instruction']


@pytest.mark.parametrize('answer,query,grade',[
    ('Классный — $1100 в год.','Классный',7),
    ('Классный — 1 100 USD в год.','Классный',7),
    ('Классный — от $920 в год.','Классный',3),
    ('Классный — от 920 USD в год.','Классный',3),
    (f'Публичные цены расходятся, нужно уточнение. Описание: {SOURCE}','цена',6),
])
async def test_known_amounts_or_conflict_description_source_allowed(answer,query,grade):
    llm=CatalogLLM(answer,query,grade)
    result=await AgentRuntime(SQLiteStore(':memory:'),llm,KnowledgeRetriever()).generate(
        1,[{'message_id':1,'raw_text':query}],1,lambda:True)
    assert result.content==answer


async def test_mixed_grade_nine_known_prices_pass_and_conflicts_remain_explicit():
    answer='Для 9 класса: без ГИА известна цена $360 в год, персональный с ГИА — $3500. Цены базового и классного с ГИА в источниках расходятся; их нужно уточнить.'
    llm=CatalogLLM(answer,query='тарифы',grade=9)
    result=await AgentRuntime(SQLiteStore(':memory:'),llm,KnowledgeRetriever()).generate(
        1,[{'message_id':1,'raw_text':'Сколько стоят тарифы 9 класса?'}],1,lambda:True)
    assert result.content==answer
    payload=json.loads(next(m['content'] for m in llm.messages[-1] if m['role']=='tool'))
    records={r['name']:r for r in payload['records']}
    assert records['Базовый с ГИА']['price'] == 1600
    assert records['Базовый с ГИА']['price_status']=='temporary_duplicate_max'
    assert records['Классный с ГИА']['price'] == 1900
    assert records['Классный с ГИА']['price_status']=='temporary_duplicate_max'
    assert records['Базовый без ГИА']['price']==360
    assert records['Персональный с ГИА']['price']==3500


async def test_narrow_lookup_replaces_conflict_scope_in_same_turn():
    class MultipleLookups:
        calls=0
        async def complete_agent_step(self,messages,tools):
            self.calls+=1
            if self.calls<=2:
                query='цена' if self.calls==1 else 'Классный'
                return LLMResponse(tool_calls=[{'name':'search_school_knowledge','arguments':{'query':query,'grade':6}}])
            return LLMResponse('Цена $1100 в год.')
    result=await AgentRuntime(SQLiteStore(':memory:'),MultipleLookups(),KnowledgeRetriever()).generate(
        1,[{'message_id':1,'raw_text':'Тарифы 6 класса'}],1,lambda:True)
    assert result.content=='Цена $1100 в год.'


async def test_conflict_lookup_after_narrow_lookup_does_not_censor_model_answer():
    class MultipleLookups:
        calls=0
        async def complete_agent_step(self,messages,tools):
            self.calls+=1
            if self.calls<=2:
                query='Классный' if self.calls==1 else 'Персональный'
                return LLMResponse(tool_calls=[{'name':'search_school_knowledge','arguments':{'query':query,'grade':6}}])
            return LLMResponse('Price: 3000 USD per year. $3500.')
    result=await AgentRuntime(SQLiteStore(':memory:'),MultipleLookups(),KnowledgeRetriever()).generate(
        1,[{'message_id':1,'raw_text':'Тарифы 6 класса'}],1,lambda:True)
    assert result.content=='Price: 3000 USD per year. $3500.'


async def test_unknown_lookup_does_not_create_price_permission_gate():
    class MultipleLookups:
        calls=0
        async def complete_agent_step(self,messages,tools):
            self.calls+=1
            if self.calls<=2:
                query='Классный' if self.calls==1 else 'unmatched tariff lookup'
                return LLMResponse(tool_calls=[{'name':'search_school_knowledge','arguments':{'query':query,'grade':6}}])
            return LLMResponse('Price: $1100.')
    result=await AgentRuntime(SQLiteStore(':memory:'),MultipleLookups(),KnowledgeRetriever()).generate(
        1,[{'message_id':1,'raw_text':'Тарифы 6 класса'}],1,lambda:True)
    assert result.content=='Price: $1100.'


async def test_invalid_lookup_arguments_do_not_create_price_permission_gate():
    class ValidThenInvalidLookup:
        calls=0
        async def complete_agent_step(self,messages,tools):
            self.calls+=1
            if self.calls==1:
                return LLMResponse(tool_calls=[{'name':'search_school_knowledge','arguments':{'query':'Классный','grade':6}}])
            if self.calls==2:
                return LLMResponse(tool_calls=[{'name':'search_school_knowledge','arguments':{'grade':6}}])
            return LLMResponse('Price: $1100.')
    result=await AgentRuntime(SQLiteStore(':memory:'),ValidThenInvalidLookup(),KnowledgeRetriever()).generate(
        1,[{'message_id':1,'raw_text':'Тарифы 6 класса'}],1,lambda:True)
    assert result.content=='Price: $1100.'


async def test_narrower_lookup_after_broad_conflict_can_answer_known_price():
    class NarrowAfterBroad:
        calls=0
        async def complete_agent_step(self,messages,tools):
            self.calls+=1
            if self.calls==1:
                query='цена'
            elif self.calls==2:
                query='Классный'
            else:
                return LLMResponse('Price: $1100.')
            return LLMResponse(tool_calls=[{'name':'search_school_knowledge','arguments':{'query':query,'grade':6}}])
    result=await AgentRuntime(SQLiteStore(':memory:'),NarrowAfterBroad(),KnowledgeRetriever()).generate(
        1,[{'message_id':1,'raw_text':'Тарифы 6 класса'}],1,lambda:True)
    assert result.content=='Price: $1100.'
