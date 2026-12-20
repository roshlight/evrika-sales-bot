import asyncio

from app.agent.conversation import ConversationManager
from app.agent.runtime import AgentResult
from app.config import Config
from app.storage.sqlite_store import SQLiteStore


class BlockingRuntime:
    """First generation never finishes on its own; a new message must abort it."""

    def __init__(self):
        self.calls = []
        self.entered = asyncio.Event()
        self.cancelled = 0

    async def generate(self, chat, batch, revision, current):
        texts = [message['raw_text'] for message in batch]
        self.calls.append(texts)
        if len(self.calls) == 1:
            self.entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                self.cancelled += 1
                raise
        return AgentResult('|'.join(texts))

    async def commit(self, chat, batch, revision, result, current):
        return result.content


def setup():
    store = SQLiteStore(':memory:')
    runtime = BlockingRuntime()
    sent = []

    async def send(chat, text):
        sent.append((chat, text))

    config = Config(debounce_seconds=.005, max_buffer_seconds=.03,
                    generation_timeout_seconds=30, max_generation_attempts=1,
                    background_retry_attempts=0)
    return store, runtime, sent, ConversationManager(store, runtime, send, config)


async def test_new_message_aborts_stale_generation_without_waiting_for_timeout():
    store, runtime, sent, manager = setup()
    await manager.enqueue(1, 1, 'old-1')
    await asyncio.wait_for(runtime.entered.wait(), 2)
    await manager.enqueue(1, 2, 'new-2')
    await asyncio.wait_for(asyncio.gather(*manager.tasks.values()), 5)

    assert runtime.cancelled == 1
    assert runtime.calls == [['old-1'], ['old-1', 'new-2']]
    assert sent == [(1, 'old-1|new-2')]
    assert not store.buffered(1)


async def test_shutdown_still_cancels_worker_and_preserves_buffer():
    store, runtime, sent, manager = setup()
    await manager.enqueue(1, 1, 'old-1')
    await asyncio.wait_for(runtime.entered.wait(), 2)
    await manager.shutdown()

    assert sent == []
    assert [m['raw_text'] for m in store.buffered(1)] == ['old-1']
