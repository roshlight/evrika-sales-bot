import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from app.agent.conversation import ConversationManager
from app.agent.runtime import AgentRuntime
from app.agent.runtime import AgentResult
from app.config import Config
from app.knowledge.retriever import KnowledgeRetriever
from app.llm.llm_client import LLMResponse
from app.storage.sqlite_store import SQLiteStore
from scripts.broadcast import main, run_broadcast


MEMORY_TABLES = ('incoming_messages', 'conversation_turns', 'service_requests',
                 'children', 'handoffs', 'chat_state')
RESET_REPLY = ('По вашему диалогу была проведена чистка: я больше о вас не помню, '
               'предыдущих сообщений в чате для меня не существует.')


@pytest.fixture
def store():
    db = SQLiteStore(':memory:')
    try:
        yield db
    finally:
        db.close()


def seed_chat(store, chat_id):
    store.update_context(chat_id, country='RU', children_updates=[{'label': 'first'}],
                         service_requests_updates=[{'child_label': 'first', 'service_type': 'school'}])
    store.add_incoming(chat_id, 1, 'История')
    batch = store.buffered(chat_id)
    turn = store.begin_delivery(chat_id, 1, batch, 'Ответ')
    store.complete_delivery(turn, chat_id, 1, batch, 'sent')
    store.handoff(chat_id, 'first', 'help', True, 'request', 'notified')
    store.pause(chat_id, True, 'help')


@pytest.mark.parametrize('phrase', [' СБРОС ДИАЛОГА ', '/reset_DIALOG', ' КаСтОм ',
                                     'ЧИСТКА ДИАЛОГА', 'EdPalm-Reset'])
async def test_reset_only_erases_this_chat_when_paused(store, phrase):
    seed_chat(store, 10)
    seed_chat(store, 11)
    other = {t: store.rows(f'SELECT * FROM {t} WHERE chat_id=11') for t in MEMORY_TABLES}
    send = AsyncMock()
    manager = ConversationManager(store, None, send, Config(reset_code_phrase='кастом'))
    manager.first[10] = manager.last[10] = manager.typing_until[10] = 1
    manager.last_read[10] = {1}
    manager.versions[10] = 4
    assert await manager.enqueue(10, 2, 'Прошу сделать сброс диалога позднее')
    assert store.state(10)['bot_paused']
    assert store.buffered(10)[0]['message_id'] == 2
    send.assert_not_awaited()
    assert not await manager.enqueue(10, 3, phrase, out=True)
    assert await manager.enqueue(10, 3, phrase)
    for table in MEMORY_TABLES:
        assert not store.rows(f'SELECT * FROM {table} WHERE chat_id=10')
        assert store.rows(f'SELECT * FROM {table} WHERE chat_id=11') == other[table]
    assert manager.versions[10] == 6
    assert all(10 not in cache for cache in [manager.first, manager.last, manager.typing_until, manager.last_read])
    send.assert_awaited_once_with(10, RESET_REPLY)


def test_store_reset_counts_and_environment(store, monkeypatch):
    monkeypatch.setenv('RESET_CODE_PHRASE', 'custom')
    assert Config.from_env().reset_code_phrase == 'custom'
    seed_chat(store, 10)
    assert store.reset_chat(10) == dict.fromkeys(MEMORY_TABLES, 1) | {'conversation_turns': 2}
    assert store.reset_chat(10) == dict.fromkeys(MEMORY_TABLES, 0)


async def test_reset_cancels_generation(store):
    began = asyncio.Event()
    cancelled = asyncio.Event()

    class Runtime:
        async def generate(self, *_):
            began.set()
            try:
                await asyncio.Future()
            finally:
                cancelled.set()

    send = AsyncMock()
    manager = ConversationManager(store, Runtime(), send, Config(debounce_seconds=0))
    await manager.enqueue(10, 1, 'Вопрос')
    await asyncio.wait_for(began.wait(), 2)
    worker = manager.tasks[10]
    await manager.enqueue(10, 2, '/reset_dialog')
    await asyncio.wait_for(asyncio.gather(worker, return_exceptions=True), 2)
    assert cancelled.is_set()
    assert not store.rows('SELECT * FROM chat_state WHERE chat_id=10')
    send.assert_awaited_once_with(10, RESET_REPLY)


async def test_reset_during_delivery_does_not_restore_deleted_history(store):
    sending = asyncio.Event()
    sent = []

    async def send(chat_id, text):
        if text != RESET_REPLY:
            sending.set()
            await asyncio.Future()
        sent.append((chat_id, text))

    class Runtime:
        async def generate(self, *_):
            return AgentResult('Старый ответ')

        async def commit(self, chat_id, batch, revision, result, current):
            return result.content

    manager = ConversationManager(store, Runtime(), send,
                                  Config(debounce_seconds=0, typing_per_chunk_max_seconds=0))
    await manager.enqueue(10, 1, 'Вопрос')
    await asyncio.wait_for(sending.wait(), 2)
    worker = manager.tasks[10]
    await manager.enqueue(10, 2, '/reset_dialog')
    await asyncio.wait_for(asyncio.gather(worker, return_exceptions=True), 2)
    assert sent == [(10, RESET_REPLY)]
    for table in MEMORY_TABLES:
        assert not store.rows(f'SELECT * FROM {table} WHERE chat_id=10')


def test_broadcast_cli_message_file_and_history_opt_out(tmp_path):
    path = tmp_path / 'chats.sqlite3'
    message = tmp_path / 'message.txt'
    message.write_text('Объявление', encoding='utf-8')
    store = SQLiteStore(path)
    store.pause(10)
    store.pause(11, False)
    store.close()
    sender = AsyncMock()
    report = main(['--database', str(path), '--message-file', str(message),
                   '--chat-id', '10,11', '--chat-id', '12', '--only-active',
                   '--send', '--no-record-in-history'], config=Config(handoff_chat_id=12), sender=sender)
    assert report['sent'] == [11]
    sender.assert_awaited_once_with(11, 'Объявление')
    store = SQLiteStore.open_existing(path)
    assert not store.history(11)
    store.close()


@pytest.mark.parametrize('question,recover', [
    ('Расскажи подробно про базовый и классный', False), ('А что по ценам?', True),
])
async def test_post_handoff_ack_waits_but_question_resumes_with_notified_state(store, question, recover):
    seed_chat(store, 10)
    calls = []
    reply = 'Объясню разницу между форматами.'

    class LLM:
        async def complete_agent_step(self, messages, tools):
            calls.append(messages)
            return LLMResponse('', tool_calls=[{
                'id': '1',
                'name': 'submit_turn',
                'arguments': {
                    'reply': reply,
                    'state_patch': {},
                    'handoff_proposal': {'requested': True, 'client_consent': True, 'reason': 'duplicate'},
                },
            }])

    config = Config(debounce_seconds=0, typing_per_chunk_max_seconds=0)
    notifier = AsyncMock()
    send = AsyncMock()
    runtime = AgentRuntime(store, LLM(), KnowledgeRetriever(), config, notifier)
    manager = ConversationManager(store, runtime, send, config)
    for message_id, ack in enumerate(('Спасибо', 'Спасибо, жду'), 2):
        assert await manager.enqueue(10, message_id, ack)
        assert store.state(10)['bot_paused']
    assert not manager.tasks
    send.assert_not_awaited()
    if recover:
        manager.recover()
        assert store.state(10)['bot_paused']
        assert not manager.tasks
        store.add_incoming(10, 4, question)
        manager.recover()
    else:
        assert await manager.enqueue(10, 4, question)
    await asyncio.wait_for(manager.tasks[10], 5)
    assert not store.state(10)['bot_paused']
    assert not store.buffered(10)
    assert calls[0][-1]['content'] == f'Спасибо\nСпасибо, жду\n{question}'
    payload = json.loads(calls[0][1]['content'].split(': ', 1)[1])
    assert payload['customer_state']['manager_already_notified'] is True
    send.assert_awaited_once_with(10, reply)
    notifier.assert_not_awaited()


def test_broadcast_cli_defaults_to_read_only_preview(tmp_path, capsys):
    path = tmp_path / 'тест.sqlite3'
    store = SQLiteStore(path)
    store.pause(10)
    store.add_incoming(11, 1, 'x')
    store.begin_delivery(12, 1, [], 'x')
    store.pause(98)
    store.pause(99)
    store.close()
    sender = AsyncMock()
    config = Config(handoff_chat_id=99, blocked_chat_ids={98})
    report = main(['--database', str(path), '--message', 'Объявление'], config=config, sender=sender)
    assert report == {'dry_run': True, 'target_chat_ids': [10, 11, 12], 'count': 3, 'sent': [], 'failed': []}
    assert 'Объявление' in capsys.readouterr().out
    sender.assert_not_called()
    store = SQLiteStore.open_existing(path)
    assert store.rows('SELECT delivery_status FROM conversation_turns') == [{'delivery_status': 'pending'}]
    store.close()


async def test_broadcast_send_records_only_successful_deliveries(store):
    store.pause(10)
    store.add_incoming(11, 1, 'вопрос')
    config = Config(handoff_chat_id=99, blocked_chat_ids={98})
    sender = AsyncMock(side_effect=[RuntimeError('not delivered'), None])
    report = await run_broadcast(store, config, 'Объявление', chat_ids=[10, 11, 12, 98, 99, 12],
                                 only_active=True, send=True, sender=sender)
    assert report == {'dry_run': False, 'target_chat_ids': [11, 12], 'count': 2, 'sent': [12],
                      'failed': [{'chat_id': 11, 'stage': 'send', 'error': 'RuntimeError'}]}
    assert [call.args for call in sender.await_args_list] == [(11, 'Объявление'), (12, 'Объявление')]
    assert store.history(11) == []
    assert store.history(12) == [{'role': 'assistant', 'content': 'Объявление'}]
    assert store.buffered(11)[0]['message_id'] == 1
    report = await run_broadcast(store, config, 'Следующее', chat_ids=[10, 11], send=True,
                                 sender=AsyncMock())
    assert report['sent'] == [10, 11]
    assert all(store.history(chat)[-1] == {'role': 'assistant', 'content': 'Следующее'} for chat in (10, 11))
