import asyncio
from types import SimpleNamespace as NS

import pytest
from telethon.tl.types import InputPeerUser

from app.agent.conversation import ConversationManager
from app.agent.runtime import AgentResult
from app.config import Config
from app.storage.sqlite_store import SQLiteStore
from app.telegram.transport import TelegramTransport


class FakeClient:
    def __init__(self,known=None,dialogs=()):
        self.known=known or {}; self.dialogs=dialogs
        self.sent=[]; self.read=[]; self.typing=[]; self.dialog_reads=0
        self.fail_enter=False; self.fail_exit=False; self.fail_read=False; self.fail_send=False

    async def get_input_entity(self,chat):
        if chat not in self.known: raise ValueError('Unknown numeric peer')
        return self.known[chat]

    async def iter_dialogs(self):
        self.dialog_reads+=1
        for chat,peer in self.dialogs: yield NS(id=chat,input_entity=peer)

    def check(self,peer):
        if not isinstance(peer,InputPeerUser): raise ValueError('Numeric peer unsupported')

    async def send_message(self,peer,text):
        self.check(peer)
        if self.fail_send: raise ValueError('Send failed')
        self.sent.append((peer,text))

    async def send_read_acknowledge(self,peer,max_id):
        self.check(peer)
        if self.fail_read: raise ValueError('Read failed')
        self.read.append((peer,max_id))

    def action(self,peer,kind):
        self.check(peer); client=self
        class Action:
            async def __aenter__(self):
                if client.fail_enter: raise ValueError('Typing entry failed')
                client.typing.append((peer,kind))
            async def __aexit__(self,*args):
                if client.fail_exit: raise ValueError('Typing exit failed')
        return Action()


class FakeRuntime:
    def __init__(self): self.chats=[]
    async def generate(self,chat,batch,revision,is_current):
        self.chats.append(chat)
        return AgentResult('reply')
    async def commit(self,chat,batch,revision,result,is_current): return result.content


def setup(client):
    t=TelegramTransport(Config(debounce_seconds=0,read_delay_seconds=0,first_read_delay_seconds=0,active_read_delay_seconds=0,typing_per_chunk_max_seconds=0))
    t.client=client; t.store=SQLiteStore(':memory:'); runtime=FakeRuntime()
    t.manager=ConversationManager(t.store,runtime,t.send_message,t.config,t.typing_action,t.read_acknowledge)
    return t,runtime


def event(chat,peer):
    async def get_input_chat(): return peer
    return NS(chat_id=chat,id=1,raw_text='hello',is_private=True,out=False,sender=None,get_input_chat=get_input_chat)


async def drain(t):
    await asyncio.wait_for(asyncio.gather(*t.manager.tasks.values()),2)


@pytest.mark.parametrize('known',[False,True])
async def test_event_peer_available_before_worker(known):
    peer=InputPeerUser(42,12345); client=FakeClient({42:peer} if known else {})
    if not known:
        with pytest.raises(ValueError): await client.get_input_entity(42)
    t,runtime=setup(client)
    await t.on_message(event(42,peer)); await drain(t)
    assert runtime.chats==[42]
    assert client.sent==[(peer,'reply')] and client.read==[(peer,1)]
    assert client.typing==[(peer,'typing')] and client.dialog_reads==0
    assert t.store.history(42)[-1]['content']=='reply'
    assert t.store.rows('SELECT chat_id FROM incoming_messages')==[{'chat_id':42}]


@pytest.mark.parametrize('recovery',[False,True])
async def test_missing_event_peer_and_restart_resolve_dialogs(recovery):
    peer=InputPeerUser(43,67890); client=FakeClient(dialogs=[(43,peer)])
    t,runtime=setup(client)
    if recovery:
        t.store.add_incoming(43,1,'pending'); t.manager.recover()
    else: await t.on_message(event(43,None))
    await drain(t)
    assert runtime.chats==[43] and client.sent==[(peer,'reply')]
    assert client.dialog_reads==1


@pytest.mark.parametrize('failure',['fail_enter','fail_exit','fail_read'])
async def test_optional_indicators_do_not_stop_reply(failure):
    peer=InputPeerUser(44,123); client=FakeClient(); setattr(client,failure,True)
    t,runtime=setup(client)
    await t.on_message(event(44,peer)); await drain(t)
    assert runtime.chats==[44] and client.sent==[(peer,'reply')]
    assert t.store.history(44)[-1]['content']=='reply'


async def test_unresolvable_peer_still_generates_but_records_send_error():
    t,runtime=setup(FakeClient())
    await t.on_message(event(45,None)); await drain(t)
    assert runtime.chats==[45] and not t.client.sent
    assert t.store.rows('SELECT delivery_status FROM conversation_turns')==[{'delivery_status':'uncertain'}]
    assert not t.store.history(45)


async def test_typing_does_not_swallow_body_or_send_exception():
    peer=InputPeerUser(46,456); client=FakeClient({46:peer}); client.fail_exit=True
    t,_=setup(client)
    with pytest.raises(RuntimeError,match='body failure'):
        async with t.typing_action(46): raise RuntimeError('body failure')
    client.fail_send=True
    with pytest.raises(ValueError,match='Send failed'):
        async with t.typing_action(46): await t.send_message(46,'reply')
