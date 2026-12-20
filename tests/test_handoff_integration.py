from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.config import Config
from app.agent.runtime import AgentRuntime, AgentResult
from app.agent.tools import HandoffNotSentError
from app.agent.conversation import ConversationManager
from app.storage.sqlite_store import SQLiteStore
from app.telegram.transport import TelegramTransport


def config(**kwargs):
    return Config(handoff_enabled=True, handoff_chat_id='939470249',
                  handoff_username='@roshlight', **kwargs)


def result(**kwargs):
    return AgentResult('draft', handoffs=[dict(reason='оформление',
        summary='Этап: готов к покупке. Ребёнок: 7 класс. Вариант: обучение. Цена: неизвестна. Вопрос: условия. Следующий шаг: оформление.',
        client_consent=True, **kwargs)])


def test_config_normalization_and_env(monkeypatch):
    import app.config as module
    monkeypatch.setattr(module, 'load_dotenv', lambda: None)
    monkeypatch.setenv('HANDOFF_ENABLED', 'true')
    monkeypatch.setenv('HANDOFF_CHAT_ID', '939470249')
    monkeypatch.setenv('HANDOFF_USERNAME', '@roshlight')
    c = Config.from_env()
    assert c.handoff_chat_id == 939470249 and type(c.handoff_chat_id) is int
    assert c.handoff_username == 'roshlight'
    assert 939470249 in c.blocked_chat_ids


async def test_verified_manager_plaintext_and_mismatch():
    transport = TelegramTransport(config())
    entity = SimpleNamespace(id=939470249)
    transport.client = SimpleNamespace(get_entity=AsyncMock(return_value=entity),
        get_input_entity=AsyncMock(return_value='resolved'), send_message=AsyncMock())
    await transport.notify_manager(939470249, '[untrusted](https://example.com)')
    transport.client.send_message.assert_awaited_once_with('resolved', '[untrusted](https://example.com)', parse_mode=None, link_preview=False)
    transport.client.get_entity.assert_awaited_once_with('roshlight')
    entity.id = 42
    transport.config.handoff_username='other_manager'
    with pytest.raises(HandoffNotSentError):
        await transport.notify_manager(939470249, 'x')
    assert transport.client.send_message.await_count == 1


async def test_success_ack_pause_duplicate_actual_contact():
    store = SQLiteStore(':memory:')
    notify = AsyncMock(return_value='notified')
    runtime = AgentRuntime(store, None, None, config(), notify)
    store.update_context(123, handoff_consent=True)
    batch = [{'message_id': 1}]
    staged = result()
    staged.handoffs.append(dict(staged.handoffs[0], reason='другая формулировка'))
    reply = await runtime.commit(123, batch, 1, staged, lambda: True)
    await runtime.commit(123, batch, 1, result(), lambda: True)
    assert notify.await_count == 1
    recipient, summary = notify.call_args.args
    assert recipient == 939470249 and type(recipient) is int
    assert 'tg://user?id=123' in summary and 'Этап: готов к покупке' in summary
    assert '@roshlight' in reply and 'Передала' in reply and 'оформления' in reply
    assert store.state(123)['bot_paused']


@pytest.mark.parametrize('consent', [False, 'true', 1, None])
async def test_consent_must_be_actual_true(consent):
    store = SQLiteStore(':memory:'); notify = AsyncMock(return_value='notified')
    runtime = AgentRuntime(store, None, None, config(), notify)
    r = result(); r.handoffs[0]['client_consent'] = consent
    await runtime.commit(123, [{'message_id': 1}], 1, r, lambda: True)
    assert not notify.called and not store.state(123)['bot_paused']


@pytest.mark.parametrize('field,value', [('reason',' '), ('summary',''), ('summary','x'*2501)])
async def test_invalid_summary_or_reason(field, value):
    store = SQLiteStore(':memory:'); notify = AsyncMock()
    runtime = AgentRuntime(store, None, None, config(), notify)
    r = result(); r.handoffs[0][field] = value
    await runtime.commit(123, [{'message_id': 1}], 1, r, lambda: True)
    assert not notify.called and not store.state(123)['bot_paused']


@pytest.mark.parametrize('error,status,attempts', [(HandoffNotSentError(), 'failed', 2), (TimeoutError(), 'uncertain', 1)])
async def test_notification_failure_no_pause_no_false_ack(error, status, attempts):
    store = SQLiteStore(':memory:'); notify = AsyncMock(side_effect=error)
    runtime = AgentRuntime(store, None, None, config(), notify)
    store.update_context(123, handoff_consent=True)
    for _ in range(2):
        reply = await runtime.commit(123, [{'message_id': 1}], 1, result(), lambda: True)
        assert 'Передала' not in reply and not store.state(123)['bot_paused']
    assert notify.await_count == attempts
    assert store.rows('SELECT status FROM handoffs') == [{'status': status}]
    if status == 'uncertain':
        await runtime.commit(123, [{'message_id': 2}], 2, result(), lambda: True)
        assert notify.await_count == 1


async def test_manager_inbound_and_recovery_excluded_stranger_allowed():
    c = config(); store = SQLiteStore(':memory:')
    runtime = AgentRuntime(store, None, None, c)
    manager = ConversationManager(store, runtime, AsyncMock(), c)
    assert not manager.allowed(939470249)
    assert manager.allowed(12345)
    transport = TelegramTransport(c); transport.manager = manager
    await transport.on_message(SimpleNamespace(chat_id=939470249))
    assert not store.pending_chats()
    with pytest.raises(PermissionError):
        await runtime.generate(939470249, [], 0, lambda: True)


async def test_worker_one_notification_one_ack_then_pause():
    import asyncio
    c = config(debounce_seconds=0)
    store = SQLiteStore(':memory:'); notify = AsyncMock(return_value='notified'); send = AsyncMock()
    runtime = AgentRuntime(store, None, None, c, notify)
    store.update_context(123, handoff_consent=True)
    runtime.generate = AsyncMock(return_value=result())
    manager = ConversationManager(store, runtime, send, c)
    await manager.enqueue(123, 1, 'Да, передайте для оформления')
    await asyncio.gather(*manager.tasks.values())
    await manager.enqueue(123, 2, 'Спасибо')
    assert notify.await_count == send.await_count == 1
    assert store.state(123)['bot_paused']
    await manager.shutdown()


async def test_new_input_during_notification_gets_factual_ack_and_stays_pending():
    import asyncio
    c = config(debounce_seconds=0)
    store = SQLiteStore(':memory:'); send = AsyncMock()
    async def notify(*args):
        await manager.enqueue(123, 2, 'Спасибо, жду')
        return 'notified'
    notifier = AsyncMock(side_effect=notify)
    runtime = AgentRuntime(store, None, None, c, notifier)
    store.update_context(123, handoff_consent=True)
    staged = result(); staged.content = 'STALE GENERATED TEXT MUST NOT BE SENT'
    runtime.generate = AsyncMock(return_value=staged)
    manager = ConversationManager(store, runtime, send, c)
    await manager.enqueue(123, 1, 'Да, передайте для оформления')
    await asyncio.gather(*manager.tasks.values())
    assert notifier.await_count == send.await_count == 1
    assert send.call_args.args == (123, staged.confirmed_handoff_ack)
    assert 'Передала' in send.call_args.args[1] and '@roshlight' in send.call_args.args[1]
    assert 'STALE' not in send.call_args.args[1]
    assert store.state(123)['bot_paused']
    assert [m['message_id'] for m in store.buffered(123)] == [2]
    assert store.rows('SELECT status FROM handoffs') == [{'status':'notified'}]
    manager.recover()
    assert notifier.await_count == send.await_count == 1
    await manager.shutdown()


async def test_recovery_does_not_start_manager_worker_or_typing():
    c = config(debounce_seconds=0)
    store = SQLiteStore(':memory:')
    store.add_incoming(939470249, 1, 'manager message from earlier run')
    runtime = AgentRuntime(store, None, None, c)
    typing = AsyncMock()
    manager = ConversationManager(store, runtime, AsyncMock(), c, typing)
    manager.recover()
    manager._start(939470249)
    assert not manager.tasks and not typing.called
    assert len(store.buffered(939470249)) == 1
    await manager.shutdown()
