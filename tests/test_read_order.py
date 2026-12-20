import asyncio
from types import SimpleNamespace as NS

from telethon.tl.types import InputPeerUser

from app.agent.conversation import ConversationManager
from app.agent.runtime import AgentResult
from app.config import Config
from app.storage.sqlite_store import SQLiteStore
from app.telegram.transport import TelegramTransport


class Client:
    def __init__(self, events, fail_read=False):
        self.events = events
        self.fail_read = fail_read
        self.peer = InputPeerUser(1, 2)

    async def get_input_entity(self, chat_id):
        return self.peer

    async def send_read_acknowledge(self, peer, max_id):
        if self.fail_read:
            raise RuntimeError('read failed')
        self.events.append(('read', max_id))

    def action(self, peer, kind):
        client = self

        class Action:
            async def __aenter__(self):
                client.events.append(('typing', 'enter'))

            async def __aexit__(self, *args):
                client.events.append(('typing', 'exit'))

        return Action()

    async def send_message(self, peer, text):
        self.events.append(('send', text))


class Runtime:
    def __init__(self, events, on_generate=None):
        self.events = events
        self.on_generate = on_generate

    async def generate(self, chat_id, batch, revision, current):
        self.events.append(('generate', [item['message_id'] for item in batch]))
        if self.on_generate:
            await self.on_generate()
        return AgentResult('reply')

    async def commit(self, chat_id, batch, revision, result, current):
        return result.content


def event(message_id, text='hello'):
    async def get_input_chat():
        return InputPeerUser(1, 2)

    return NS(chat_id=1, id=message_id, raw_text=text, is_private=True, out=False,
              sender=None, get_input_chat=get_input_chat)


async def run_transport(client, runtime=None, **config_values):
    events = client.events
    config_values.setdefault('debounce_seconds', 0)
    config_values.setdefault('first_read_delay_seconds', 0)
    config_values.setdefault('active_read_delay_seconds', 0)
    config_values.setdefault('typing_per_chunk_max_seconds', 0)
    transport = TelegramTransport(Config(**config_values))
    transport.client = client
    transport.store = SQLiteStore(':memory:')
    runtime = runtime or Runtime(events)
    transport.manager = ConversationManager(
        transport.store, runtime, transport.send_message, transport.config,
        transport.typing_action, transport.read_acknowledge)
    await transport.on_message(event(1))
    return transport


async def drain(transport):
    await asyncio.wait_for(asyncio.gather(*transport.manager.tasks.values()), 2)


async def test_read_precedes_typing_and_generation():
    events = []
    transport = await run_transport(Client(events), debounce_seconds=.05, read_delay_seconds=0)
    await transport.on_message(event(3))
    await transport.on_message(event(2))
    await asyncio.sleep(.01)
    assert [item for item in events if item[0]=='read']
    await drain(transport)
    names=[item[0] for item in events]
    assert names[:3] == ['read','read','read']
    assert names[3:] == ['generate','typing','send','typing']
    assert events[:3] == [('read', 1), ('read', 3), ('read', 2)]
    assert set(events[3][1]) == {1, 2, 3}
    assert not transport.store.buffered(1)


async def test_read_failure_does_not_block_reply():
    events = []
    transport = await run_transport(Client(events, fail_read=True), read_delay_seconds=0)
    await drain(transport)
    assert [item[0] for item in events] == ['generate', 'typing', 'send', 'typing']


async def test_message_during_read_is_preserved_for_next_batch():
    events = []
    read_started = asyncio.Event()
    release_read = asyncio.Event()

    class SlowClient(Client):
        async def send_read_acknowledge(self, peer, max_id):
            read_started.set()
            await release_read.wait()
            await super().send_read_acknowledge(peer, max_id)

    client = SlowClient(events)
    transport = await run_transport(client, debounce_seconds=.05, read_delay_seconds=0)
    await asyncio.wait_for(read_started.wait(), 2)
    worker = transport.manager.tasks[1]
    await transport.on_message(event(2, 'new'))
    release_read.set()
    await asyncio.sleep(.01)
    assert events[0] == ('read', 1)
    assert transport.manager.tasks[1] is worker
    await drain(transport)
    assert [item for item in events if item[0] == 'read'] == [('read', 1), ('read', 2)]
    assert [item for item in events if item[0] == 'generate'] == [('generate', [1, 2])]
    assert ('generate', [1, 2]) in events
    assert events.count(('send', 'reply')) == 1
    assert not transport.store.buffered(1)


async def test_each_generation_retry_reads_its_actual_batch():
    events = []
    runtime = Runtime(events)
    transport = await run_transport(Client(events), runtime, read_delay_seconds=0)

    async def new_input():
        runtime.on_generate = None
        await transport.on_message(event(2, 'new'))

    runtime.on_generate = new_input
    await drain(transport)
    assert [item for item in events if item[0] in ('read', 'generate', 'send')] == [
        ('read', 1), ('generate', [1]), ('read', 2), ('generate', [1, 2]), ('send', 'reply')]
