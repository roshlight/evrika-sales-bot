import pytest

from app.agent.runtime import AgentRuntime, AgentResult
from app.config import Config
from app.storage.sqlite_store import SQLiteStore


@pytest.mark.parametrize('fields',[{'lead_temperature':'bright'},{'lead_urgency':'urgent'},{'lead_score':11},{'lead_score':True}])
def test_lead_fields_are_validated(fields):
    store=SQLiteStore(':memory:')
    with pytest.raises(ValueError): store.update_context(1,**fields)


def test_support_is_distinct_valid_temperature():
    store=SQLiteStore(':memory:'); store.update_context(1,lead_temperature='support',lead_score=0,lead_urgency='normal')
    assert store.state(1)['lead_temperature']=='support'


async def test_handoff_card_contains_lead_score_temperature_and_urgency():
    store=SQLiteStore(':memory:'); store.update_context(1,lead_temperature='hot',lead_score=8,lead_urgency='high',lead_notes='срочно')
    calls=[]
    async def notify(recipient,card): calls.append(card); return 'notified'
    runtime=AgentRuntime(store,None,None,Config(handoff_enabled=True,handoff_chat_id=77),notify)
    result=AgentResult('draft',handoffs=[{'reason':'help','summary':'short','client_consent':True}])
    store.update_context(1, handoff_consent=True)
    await runtime.commit(1,[{'message_id':1}],1,result,lambda:True)
    assert all(text in calls[0] for text in ('hot','8','high','Оценка лида'))
