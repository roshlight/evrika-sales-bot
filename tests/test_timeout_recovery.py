import asyncio

from app.agent.conversation import ConversationManager
from app.agent.runtime import AgentResult
from app.config import Config
from app.storage.sqlite_store import SQLiteStore


class EventuallyRuntime:
    def __init__(self, success_after=2): self.calls=0; self.success_after=success_after; self.entered=asyncio.Event()
    async def generate(self, chat, batch, revision, current):
        self.calls+=1; self.entered.set()
        if self.calls < self.success_after: await asyncio.sleep(.05)
        return AgentResult('ответ')
    async def commit(self, chat, batch, revision, result, current): return result.content


def setup(runtime, **overrides):
    store=SQLiteStore(':memory:'); sent=[]
    async def send(chat,text): sent.append(text)
    options=dict(debounce_seconds=0,generation_timeout_seconds=.02,max_generation_attempts=1,
                 background_retry_attempts=2,background_retry_seconds=.005,
                 slow_notice_seconds=.003,hold_notice_cooldown_seconds=30)
    options.update(overrides)
    config=Config(**options)
    manager=ConversationManager(store,runtime,send,config)
    async def fast_retry_pause(chat,revision,current,seconds):
        if seconds > 1: return current()
        await asyncio.sleep(seconds)
        return current()
    manager._retry_pause=fast_retry_pause
    return store,sent,manager


async def test_notice_once_and_not_in_turn_history_or_processed():
    runtime=EventuallyRuntime(2); store,sent,manager=setup(runtime)
    await manager.enqueue(1,1,'вопрос'); await asyncio.wait_for(runtime.entered.wait(),1)
    await asyncio.sleep(.008)
    assert any('Секунду' in x or 'Немного времени' in x or 'Сейчас уточню' in x for x in sent)
    assert not store.rows('SELECT * FROM conversation_turns')
    assert store.buffered(1) and store.rows('SELECT status FROM incoming_messages')[0]['status']=='buffered'
    await asyncio.wait_for(asyncio.gather(*manager.tasks.values()),2)
    assert len([x for x in sent if 'Секунду' in x or 'Немного времени' in x or 'Сейчас уточню' in x])==1


async def test_background_retry_eventually_sends_answer():
    runtime=EventuallyRuntime(2); store,sent,manager=setup(runtime)
    await manager.enqueue(1,1,'вопрос'); await asyncio.wait_for(asyncio.gather(*manager.tasks.values()),2)
    assert runtime.calls==2 and 'ответ' in sent and not store.buffered(1)


async def test_notice_cooldown_is_persisted_between_batches():
    class SlowRuntime(EventuallyRuntime):
        async def generate(self, chat, batch, revision, current):
            self.calls+=1
            await asyncio.sleep(.01)
            return AgentResult('ответ')
    runtime=SlowRuntime(1); store,sent,manager=setup(runtime,generation_timeout_seconds=.1)
    manager.config.slow_notice_seconds=.003
    await manager.enqueue(1,1,'первый'); await asyncio.wait_for(asyncio.gather(*manager.tasks.values()),2)
    first=len([x for x in sent if x!='ответ'])
    await manager.enqueue(1,2,'второй'); await asyncio.wait_for(asyncio.gather(*manager.tasks.values()),2)
    assert store.state(1)['hold_notice_at'] is not None
    assert len([x for x in sent if x!='ответ'])==first
