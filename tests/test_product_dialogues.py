"""Deterministic runtime contract evals; not a claim of live model quality."""
import json
from pathlib import Path
import pytest
from app.agent.runtime import AgentRuntime, safe_reply
from app.llm.llm_client import LLMResponse
from app.storage.sqlite_store import SQLiteStore
from app.knowledge.retriever import KnowledgeRetriever

SCENARIOS=[json.loads(x) for x in Path('evals/dialogues.jsonl').read_text(encoding='utf-8').splitlines()]

class ScriptedLLM:
    def __init__(self,scenario): self.scenario=scenario; self.calls=[]
    async def complete_agent_step(self,messages,tools):
        self.calls.append(messages.copy())
        if len(self.calls)==1:
            args={'query':'\n'.join(self.scenario['user_turns'])}
            if self.scenario['id'].startswith('T'): args['topic_id']=self.scenario['id']
            return LLMResponse(tool_calls=[{'name':'search_consultation_guidance','arguments':args},{'name':'search_school_knowledge','arguments':{'query':args['query']}},{'name':'get_customer_context','arguments':{}}])
        assert any(m['role']=='tool' for m in messages)
        return LLMResponse('Поняла вас. Точные условия нужно проверить у профильного специалиста.')

@pytest.mark.parametrize('scenario',SCENARIOS,ids=lambda s:s['id'])
async def test_dialogue_runtime_contract(scenario):
    s=SQLiteStore(':memory:'); llm=ScriptedLLM(scenario)
    s.update_context(1,country='Бразилия',children_updates=[{'label':'ребёнок','current_grade':7}])
    s.update_context(2,country='PRIVATE_OTHER_CHAT')
    runtime=AgentRuntime(s,llm,KnowledgeRetriever())
    batch=[{'message_id':i+1,'raw_text':t} for i,t in enumerate(scenario['user_turns'])]
    result=await runtime.generate(1,batch,1,lambda:True)
    assert len(llm.calls)==2 and not result.stale
    assert 'PRIVATE_OTHER_CHAT' not in json.dumps(llm.calls,ensure_ascii=False)
    assert not any(x in result.content.lower() for x in ['руб','http','пароль','скан','я бот','я ai'])
    assert 'Бразилия' in llm.calls[0][1]['content']
    assert llm.calls[0][-1]['content']=='\n'.join(scenario['user_turns'])

async def test_stale_updates_are_not_saved():
    class LLM:
        async def complete_agent_step(self,*args,**kwargs): return LLMResponse(tool_calls=[{'name':'update_customer_context','arguments':{'country':'wrong'}}])
    s=SQLiteStore(':memory:'); runtime=AgentRuntime(s,LLM(),KnowledgeRetriever())
    result=await runtime.generate(1,[{'message_id':1,'raw_text':'x'}],1,lambda:False)
    assert result.stale and s.state(1)['country'] is None

async def test_no_consent():
    class LLM:
        n=0
        async def complete_agent_step(self,*args,**kwargs):
            self.n+=1
            return LLMResponse(tool_calls=[{'name':'request_human_handoff','arguments':{'reason':'help','summary':'x','client_consent':False}}]) if self.n==1 else LLMResponse('Продолжим здесь.')
    s=SQLiteStore(':memory:'); runtime=AgentRuntime(s,LLM(),KnowledgeRetriever())
    b=[{'message_id':1,'raw_text':'не передавайте'}]; result=await runtime.generate(1,b,1,lambda:True)
    await runtime.commit(1,b,1,result,lambda:True)
    assert not s.rows('SELECT * FROM handoffs') and not s.state(1)['bot_paused']

async def test_scripted_context_update_and_local_handoff():
    class LLM:
        n=0
        async def complete_agent_step(self,*args,**kwargs):
            self.n+=1
            if self.n==1:
                return LLMResponse(tool_calls=[{'name':'update_customer_context','arguments':{'country':'Бразилия','children_updates':[{'label':'старший','current_grade':8}],'service_requests_updates':[{'child_label':'старший','service_type':'attestation'}]}},{'name':'request_human_handoff','arguments':{'reason':'условия','summary':'проверить','client_consent':True}}])
            return LLMResponse('Поняла вас.')
    s=SQLiteStore(':memory:'); runtime=AgentRuntime(s,LLM(),KnowledgeRetriever())
    b=[{'message_id':1,'raw_text':'да'}]; result=await runtime.generate(1,b,1,lambda:True)
    assert s.context(1)['children']==[]
    answer=await runtime.commit(1,b,1,result,lambda:True)
    assert s.context(1)['children'][0]['current_grade']==8
    assert s.rows('SELECT * FROM handoffs')[0]['status']=='local_recorded'
    assert not s.state(1)['bot_paused'] and answer
