import asyncio
import time

from app.agent.conversation import ConversationManager
from app.agent.runtime import AgentResult
from app.config import Config
from app.storage.sqlite_store import SQLiteStore


class PhaseRuntime:
    def __init__(self,events): self.events=events; self.typing=False
    async def generate(self,chat,batch,revision,current):
        assert not self.typing
        self.events.append('generate'); return AgentResult('reply')
    async def commit(self,chat,batch,revision,result,current): return result.content


async def test_read_first_fast_active_and_duplicate_id_deduped():
    events=[]; runtime=PhaseRuntime(events); reads=[]
    async def read(chat,batch): reads.append((batch[0]['message_id'],time.monotonic())); events.append('read')
    class Typing:
        def __call__(self,*args,**kwargs): return self
        async def __aenter__(self): runtime.typing=True; events.append('typing')
        async def __aexit__(self,*args): runtime.typing=False
    async def send(chat,text): assert runtime.typing; events.append('send')
    store=SQLiteStore(':memory:'); manager=ConversationManager(store,runtime,send,Config(debounce_seconds=0,first_read_delay_seconds=.08,active_read_delay_seconds=.002,typing_per_chunk_max_seconds=0),Typing(),read)
    start=time.monotonic(); await manager.enqueue(1,1,'one'); await manager.tasks[1]
    first_elapsed=reads[0][1]-start
    start=time.monotonic(); await manager.enqueue(1,2,'two'); await manager.enqueue(1,2,'duplicate'); await manager.tasks[1]
    active_elapsed=reads[1][1]-start
    assert first_elapsed >= .07 and active_elapsed < first_elapsed
    assert events.index('read') < events.index('generate') < events.index('typing') < events.index('send')
    assert len(reads)==2
