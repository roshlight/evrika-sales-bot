from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

from app.agent.runtime import AgentRuntime, AgentResult
from app.config import Config
from app.storage.sqlite_store import SQLiteStore
from app.telegram.transport import TelegramTransport


class PeerFloodError(Exception): pass


async def test_peer_flood_sends_card_to_saved_messages_and_marks_fallback():
    transport=TelegramTransport(Config(handoff_enabled=True,handoff_chat_id=77,handoff_username='manager'))
    entity=NS(id=77); calls=[]
    async def get_entity(name): return entity
    async def get_input_entity(value): return 'verified-peer'
    async def send(peer,text,**kwargs):
        calls.append((peer,text))
        if peer=='verified-peer': raise PeerFloodError()
    transport.client=NS(get_entity=get_entity,get_input_entity=get_input_entity,send_message=send)
    assert await transport.notify_manager(77,'карточка')=='saved_fallback'
    assert [peer for peer,_ in calls]==['verified-peer','me']
    assert 'Резервный канал' in calls[1][1]


async def test_saved_fallback_does_not_pause_or_claim_notification():
    store=SQLiteStore(':memory:'); notify=AsyncMock(return_value='saved_fallback')
    config=Config(handoff_enabled=True,handoff_chat_id=77,handoff_username='roshlight')
    runtime=AgentRuntime(store,None,None,config,notify)
    result=AgentResult('draft',handoffs=[{'reason':'help','summary':'short','client_consent':True}])
    store.update_context(1, handoff_consent=True)
    reply=await runtime.commit(1,[{'message_id':1}],1,result,lambda:True)
    assert store.rows('SELECT status FROM handoffs')==[{'status':'saved_fallback'}]
    assert not store.state(1)['bot_paused'] and 'уведом' in reply
    # No hardcoded fallback contact: an unconfirmed route must not surface a
    # username the operator did not confirm for this outcome.
    assert '@roshlight' not in reply
    assert 'Передала' not in reply


async def test_unspecified_notifier_status_remains_uncertain_without_pause():
    store=SQLiteStore(':memory:'); runtime=AgentRuntime(store,None,None,Config(handoff_enabled=True,handoff_chat_id=77),AsyncMock(return_value=None))
    result=AgentResult('draft',handoffs=[{'reason':'help','summary':'short','client_consent':True}])
    store.update_context(1, handoff_consent=True)
    await runtime.commit(1,[{'message_id':1}],1,result,lambda:True)
    assert store.rows('SELECT status FROM handoffs')==[{'status':'uncertain'}] and not store.state(1)['bot_paused']
