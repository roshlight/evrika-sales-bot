import asyncio

from app.agent.conversation import ConversationManager
from app.agent.runtime import AgentResult
from app.config import Config
from app.storage.sqlite_store import SQLiteStore


class Runtime:
    async def generate(self, chat, batch, revision, current):
        return AgentResult(('Первый абзац '+('а'*80))+'\n\n'+('Второй абзац '+('б'*80))+'\n\n'+('Третий абзац '+('в'*80)))
    async def commit(self, chat, batch, revision, result, current): return result.content


def setup(send, runtime=None):
    store=SQLiteStore(':memory:')
    manager=ConversationManager(store,runtime or Runtime(),send,Config(debounce_seconds=0,typing_per_chunk_max_seconds=0,max_bubbles=3))
    return store,manager


async def drain(manager): await asyncio.wait_for(asyncio.gather(*manager.tasks.values()),2)


async def test_all_bubbles_delivered_and_chunk_count_persisted():
    sent=[]
    async def send(chat,text): sent.append(text)
    store,manager=setup(send); await manager.enqueue(1,1,'вопрос'); await drain(manager)
    row=store.rows("SELECT sent_chunks,fragments_json FROM conversation_turns WHERE role='assistant' AND delivery_status='sent'")[0]
    assert len(sent)==row['sent_chunks']==3 and len(__import__('json').loads(row['fragments_json']))==3


async def test_new_input_interrupts_tail_without_resending_prefix():
    class ChangingRuntime(Runtime):
        def __init__(self): self.calls=0
        async def generate(self,chat,batch,revision,current):
            self.calls+=1
            if self.calls==1: return AgentResult(('Первый абзац '+('а'*80))+'\n\n'+('Второй абзац '+('б'*80))+'\n\n'+('Третий абзац '+('в'*80)))
            return AgentResult('Ответ на новое сообщение')
    sent=[]; manager_ref={}
    async def send(chat,text):
        sent.append(text)
        if len(sent)==1: await manager_ref['manager'].enqueue(chat,2,'новый вопрос')
    store,manager=setup(send,ChangingRuntime()); manager_ref['manager']=manager
    await manager.enqueue(1,1,'первый'); await drain(manager)
    assert sent[0].startswith('Первый абзац') and sent==[sent[0],'Ответ на новое сообщение']
    assert store.rows("SELECT sent_chunks,delivery_status FROM conversation_turns WHERE role='assistant' AND delivery_status='sent'")[0] == {'sent_chunks':1,'delivery_status':'sent'}
    assert not store.buffered(1)


async def test_second_bubble_error_marks_uncertain_after_one_sent():
    sent=[]
    async def send(chat,text):
        if text.startswith('Второй абзац'): raise RuntimeError('send failed')
        sent.append(text)
    store,manager=setup(send); await manager.enqueue(1,1,'вопрос'); await drain(manager)
    row=store.rows("SELECT sent_chunks,delivery_status FROM conversation_turns WHERE delivery_status='uncertain'")[0]
    assert len(sent)==1 and sent[0].startswith('Первый абзац') and row=={'sent_chunks':1,'delivery_status':'uncertain'}
    assert store.rows("SELECT content FROM conversation_turns WHERE delivery_status='uncertain'")[0]['content']==sent[0]


async def test_confirmed_handoff_is_one_bubble():
    class HandoffRuntime(Runtime):
        async def generate(self,chat,batch,revision,current):
            return AgentResult(('Длинный ответ '+('x'*220)),handoffs=[{'reason':'transfer'}],confirmed_handoff_ack='Подтверждённый ответ')
    sent=[]
    async def send(chat,text): sent.append(text)
    store,manager=setup(send,HandoffRuntime()); await manager.enqueue(1,1,'вопрос'); await drain(manager)
    assert sent==['Подтверждённый ответ']
