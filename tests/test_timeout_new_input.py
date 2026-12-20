import asyncio

import pytest

from app.agent.conversation import ConversationManager
from app.agent.runtime import AgentResult
from app.config import Config
from app.storage.sqlite_store import SQLiteStore


class TimeoutRuntime:
    def __init__(self):
        self.calls = []
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.second_entered = asyncio.Event()
        self.release_second = asyncio.Event()
        self.timeout_count = 1

    async def generate(self, chat, batch, revision, current):
        texts = [message['raw_text'] for message in batch]
        self.calls.append(texts)
        if len(self.calls) <= self.timeout_count:
            if len(self.calls) == 1:
                self.entered.set()
                await self.release.wait()
            else:
                self.second_entered.set()
                await self.release_second.wait()
            raise TimeoutError()
        return AgentResult('|'.join(texts))

    async def commit(self, chat, batch, revision, result, current):
        return result.content


def setup(timeout_count=1, **config_options):
    store = SQLiteStore(':memory:')
    runtime = TimeoutRuntime()
    runtime.timeout_count = timeout_count
    sent = []

    async def send(chat, text):
        sent.append((chat, text))

    config = Config(debounce_seconds=.005, max_buffer_seconds=.03,
                    generation_timeout_seconds=1, max_generation_attempts=2,
                    background_retry_attempts=0, **config_options)
    manager = ConversationManager(store, runtime, send, config)
    return store, runtime, sent, manager


async def start_timeout(manager, runtime):
    await manager.enqueue(1, 1, 'old-1')
    await asyncio.wait_for(runtime.entered.wait(), 2)
    await manager.enqueue(1, 2, 'old-2')
    await manager.enqueue(1, 3, 'new-3')
    runtime.release.set()


async def finish(manager):
    await asyncio.wait_for(asyncio.gather(*manager.tasks.values()), 5)


async def test_timeout_with_new_input_continues_latest_combined_batch_once():
    store, runtime, sent, manager = setup()
    await start_timeout(manager, runtime)
    await finish(manager)

    assert runtime.calls == [['old-1'], ['old-1', 'old-2', 'new-3']]
    assert sent == [(1, 'old-1|old-2|new-3')]
    assert not store.buffered(1)


async def test_timeout_without_new_input_is_not_retried():
    store, runtime, sent, manager = setup()
    await manager.enqueue(1, 1, 'unchanged')
    await asyncio.wait_for(runtime.entered.wait(), 2)
    runtime.release.set()
    await finish(manager)

    assert runtime.calls == [['unchanged'], ['unchanged']]
    assert sent == [(1, 'unchanged')]
    assert not store.buffered(1)


async def test_second_timeout_after_new_input_stops_and_preserves_all_messages():
    store, runtime, sent, manager = setup(timeout_count=2)
    await start_timeout(manager, runtime)
    await asyncio.wait_for(runtime.second_entered.wait(), 2)
    await manager.enqueue(1, 4, 'new-4')
    runtime.release_second.set()
    await finish(manager)

    assert runtime.calls == [['old-1'], ['old-1', 'old-2', 'new-3'], ['old-1', 'old-2', 'new-3', 'new-4']]
    assert sent == [(1, 'old-1|old-2|new-3|new-4')]
    assert not store.buffered(1)


@pytest.mark.parametrize('stop', ['pause', 'shutdown', 'cancel'])
async def test_timeout_does_not_continue_after_worker_stop(stop):
    store, runtime, sent, manager = setup()
    await manager.enqueue(1, 1, 'old-1')
    await asyncio.wait_for(runtime.entered.wait(), 2)
    await manager.enqueue(1, 2, 'new-2')
    if stop == 'pause':
        store.pause(1, True)
    elif stop == 'shutdown':
        await manager.shutdown()
    else:
        manager.tasks[1].cancel()
    runtime.release.set()
    if stop != 'shutdown':
        if stop == 'cancel':
            with pytest.raises(asyncio.CancelledError):
                await manager.tasks[1]
        else:
            await finish(manager)

    assert len(runtime.calls) == 1
    assert sent == []
    assert [m['raw_text'] for m in store.buffered(1)] == ['old-1', 'new-2']
