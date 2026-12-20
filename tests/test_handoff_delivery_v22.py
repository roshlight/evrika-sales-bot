import asyncio
import json
from pathlib import Path
import pytest

from app.agent.handoff_privacy import redact_sensitive_text, sanitize_unconfirmed_handoff_reply
from app.agent.runtime import AgentResult, AgentRuntime
from app.config import Config
from app.storage.sqlite_store import SQLiteStore
from app.telegram.transport import TelegramTransport


def _runtime(store, notify, file_sender=None, tmp_path=None):
    runtime = AgentRuntime(
        store,
        None,
        None,
        Config(handoff_enabled=True, handoff_chat_id=77),
        notify,
        file_sender=file_sender,
    )
    if tmp_path is not None:
        runtime._transcript_dir = Path(tmp_path)
    return runtime


def _result(**proposal):
    return AgentResult(
        'Продолжим здесь.',
        handoffs=[{
            'reason': 'проверка условий',
            'summary': 'Ситуация без секретов.',
            'client_consent': True,
            **proposal,
        }],
    )


def test_refusal_never_creates_handoff_or_ack():
    async def run():
        store = SQLiteStore(':memory:')
        notify_calls = []

        async def notify(*args):
            notify_calls.append(args)
            return 'notified'

        runtime = _runtime(store, notify)
        result = AgentResult(
            'Я не буду передавать запрос специалисту, продолжу здесь.',
            handoff_proposal={'requested': True, 'client_consent': False},
        )
        result.updates.append({'handoff_consent': False})
        answer = await runtime.commit(1, [{'message_id': 10, 'raw_text': 'Не передавайте'}], 1, result, lambda: True)
        assert not notify_calls
        assert not store.rows('SELECT * FROM handoffs')
        assert result.confirmed_handoff_ack is None
        assert 'передавать' in answer

    asyncio.run(run())


def test_batch_message_ids_are_the_idempotency_key_and_file_retry_is_only_file(tmp_path):
    async def run():
        store = SQLiteStore(':memory:')
        card_calls = []
        file_calls = []
        file_attempts = 0

        async def notify(*args):
            card_calls.append(args)
            return 'notified'

        async def send_file(*args, **kwargs):
            nonlocal file_attempts
            file_attempts += 1
            file_calls.append((args, kwargs))
            return 'failed' if file_attempts == 1 else 'sent'

        runtime = _runtime(store, notify, send_file, tmp_path)
        store.update_context(1, handoff_consent=True)
        batch = [
            {'message_id': 10, 'raw_text': 'Передайте запрос.'},
            {'message_id': 11, 'raw_text': 'И приложите историю.'},
        ]
        first = await runtime.commit(1, batch, 1, _result(), lambda: True)
        second = await runtime.commit(1, batch, 1, _result(reason='изменённая формулировка'), lambda: True)
        assert len(card_calls) == 1
        assert len(file_calls) == 2
        assert card_calls[0][0] == 77
        assert first == second
        row = store.rows('SELECT status,card_status,file_status,source_message_ids FROM handoffs')[0]
        assert row['status'] == 'notified'
        assert row['card_status'] == 'notified'
        assert row['file_status'] == 'sent'
        assert row['source_message_ids'] == '[10, 11]'

    asyncio.run(run())


def test_transcript_excludes_pending_draft_and_redacts_sensitive_batch(tmp_path):
    async def run():
        store = SQLiteStore(':memory:')
        store.add_incoming(1, 20, 'код 123456')
        store.begin_delivery(1, 1, [{'message_id': 20, 'raw_text': 'draft'}], 'UNSENT DRAFT')
        sent = store.begin_delivery(1, 2, [{'message_id': 19, 'raw_text': 'старый'}], 'готовый ответ')
        store.complete_delivery(sent, 1, 2, [{'message_id': 19, 'raw_text': 'старый'}], 'sent', 1)
        paths = []

        async def notify(*args):
            return 'notified'

        async def send_file(chat_id, path, **kwargs):
            paths.append(path)
            return 'sent'

        runtime = _runtime(store, notify, send_file, tmp_path)
        store.update_context(1, handoff_consent=True)
        await runtime.commit(
            1,
            [{'message_id': 20, 'raw_text': 'код 123456 и номер карты 4111 1111 1111 1111'}],
            3,
            _result(),
            lambda: True,
        )
        text = Path(paths[0]).read_text(encoding='utf-8')
        assert 'UNSENT DRAFT' not in text
        assert '123456' not in text
        assert '4111' not in text
        assert 'код [скрыто]' in text

    asyncio.run(run())


def test_transport_send_file_is_awaited_and_has_explicit_status():
    async def run():
        from types import SimpleNamespace
        from unittest.mock import AsyncMock

        transport = TelegramTransport(Config(handoff_enabled=True, handoff_chat_id=77))
        transport._manager_config_key = (77, None)
        transport._verified_manager_peer = 'verified-peer'
        transport.client = SimpleNamespace(send_file=AsyncMock())
        status = await transport.send_file(77, 'synthetic-transcript.md')
        assert status == 'sent'
        transport.client.send_file.assert_awaited_once_with(
            'verified-peer',
            'synthetic-transcript.md',
            caption='История обращения EdPalm',
            force_document=True,
        )

    asyncio.run(run())


@pytest.mark.parametrize('text,secret', [
    ('sk-' + 'a' * 20, 'sk-' + 'a' * 20),
    ('pk-' + 'b' * 20, 'pk-' + 'b' * 20),
    ('AIza' + 'c' * 24, 'AIza' + 'c' * 24),
    ('ghp_' + 'd' * 20, 'ghp_' + 'd' * 20),
    ('xoxb-' + 'e' * 20, 'xoxb-' + 'e' * 20),
    ('Bearer abc.def_token+123==', 'abc.def_token+123=='),
    ('api_key=abcdefgh12345678', 'abcdefgh12345678'),
    ('hash: ' + 'a' * 64, 'a' * 64),
    ('пароль от личного кабинета: qwerty123', 'qwerty123'),
    ('мой пароль для входа — MyPass!99', 'MyPass!99'),
    ('password is secret123', 'secret123'),
    ('пароль от личного кабинета qwerty123', 'qwerty123'),
    ('код из SMS 482910', '482910'),
    ('код из смс: 4829', '4829'),
    ('код подтверждения — 918273', '918273'),
    ('пришёл код 5544', '5544'),
    ('одноразовый код 123456', '123456'),
    ('OTP A65B21', 'A65B21'),
    ('CVV 321', '321'),
    ('CVC: 987', '987'),
    ('телефон +7 (999) 123-45-67', '123-45-67'),
    ('телефон +44 20 7946 0958', '7946'),
    ('email synthetic@example.test', 'synthetic@example.test'),
    ('карта 4111-1111-1111-1111', '4111'),
    ('паспорт серия 4510 номер 123456', '123456'),
    ('паспорт 45 10 123456', '123456'),
    ('свидетельство о рождении IV-АБ №123456', '123456'),
])
def test_shared_redactor_covers_audit_examples(text, secret):
    cleaned = redact_sensitive_text(text)
    assert secret not in cleaned
    assert '[скрыто]' in cleaned
    assert redact_sensitive_text(cleaned) == cleaned


@pytest.mark.parametrize('claim', [
    'Подключаю менеджера.', 'Подключаю специалиста.', 'Сейчас подключу менеджера.',
    'Менеджер уже подключён.', 'Специалист подключён.', 'Поговорите с ним здесь.',
    'Обсудите с ним здесь.', 'Он ответит вам в этом чате.', 'Менеджер скоро напишет вам.',
    'Передала ваш запрос менеджеру.', 'Передаю ваш запрос менеджеру.',
    'Уведомила менеджера.', 'Отправила заявку менеджеру.', 'Связалась с менеджером.',
])
def test_unconfirmed_transfer_claims_removed(claim):
    assert sanitize_unconfirmed_handoff_reply(claim) == 'Продолжу помогать здесь; если нужно подключить менеджера, подтвердите, пожалуйста.'
    assert sanitize_unconfirmed_handoff_reply('Материалы доступны онлайн. ' + claim) == 'Материалы доступны онлайн.'


@pytest.mark.parametrize('offer', [
    'Могу передать ваш запрос менеджеру — подключить его?',
    'Хотите, передам вопрос консультанту?',
    'Я не буду передавать запрос специалисту, продолжу здесь.',
])
def test_transfer_offers_and_refusals_preserved(offer):
    assert sanitize_unconfirmed_handoff_reply(offer) == offer


@pytest.mark.parametrize('status,k', [('uncertain', 0), ('uncertain', 1), ('failed', 1)])
def test_history_contains_only_confirmed_delivery_prefix(status, k):
    store = SQLiteStore(':memory:')
    try:
        store.add_incoming(1, 1, 'Вопрос ' + 'я' * 600)
        batch = store.buffered(1)
        turn = store.begin_delivery(1, 1, batch, 'sent\n\nunsent', ['sent', 'unsent'])
        assert store.full_history(1) == []
        store.complete_delivery(turn, 1, 1, batch, status, k)
        expected = [{'role': 'user', 'content': batch[0]['raw_text']}, {'role': 'assistant', 'content': 'sent'}] if k else []
        assert store.history(1) == expected
        assert [{'role': r['role'], 'content': r['content']} for r in store.full_history(1)] == expected
        assert store.buffered(1) == []  # uncertain suffix cannot be retried blindly
    finally:
        store.close()


def test_operator_resume_selected_chat(tmp_path, capsys):
    from scripts.handoff_operator import main
    db = str(tmp_path / 'operator.sqlite3')
    store = SQLiteStore(db)
    store.pause(1, True, 'handoff')
    store.pause(2, True, 'handoff')
    store.close()
    main(['--database', db, '--chat-id', '1', '--resume', '--json'])
    assert json.loads(capsys.readouterr().out) == {'chat_id': 1, 'bot_paused': False}
    store = SQLiteStore(db)
    assert not store.state(1)['bot_paused']
    assert store.state(1)['pause_reason'] is None
    assert store.state(2)['bot_paused']
    store.close()


@pytest.mark.parametrize('file_status', ['failed', 'not_configured'])
def test_operator_retry_cli_sends_only_file(tmp_path, capsys, file_status):
    from scripts.handoff_operator import main
    from unittest.mock import AsyncMock
    db = str(tmp_path / 'operator.sqlite3')
    path = tmp_path / 'transcript.md'
    path.write_text('SYNTHETIC PRIVATE BODY', encoding='utf-8')
    store = SQLiteStore(db)
    store.handoff(1, 'chosen', 'reason', True, 'summary', 'notified', card_status='notified', file_status=file_status, transcript_path=str(path))
    store.pause(1, True, 'handoff')
    store.close()
    sender = AsyncMock(return_value='sent')
    args = ['--database', db, '--chat-id', '1', '--handoff-key', 'chosen', '--retry-file', '--json']
    main(args, config=Config(handoff_enabled=True, handoff_chat_id=77), file_sender=sender)
    sender.assert_awaited_once_with(77, str(path), fallback=False)
    output = capsys.readouterr().out
    assert 'SYNTHETIC PRIVATE BODY' not in output
    assert json.loads(output)[0]['file_status'] == 'sent'
    main(args, config=Config(handoff_enabled=True, handoff_chat_id=77), file_sender=sender)
    assert sender.await_count == 1
    store = SQLiteStore(db)
    row = store.rows('SELECT * FROM handoffs')[0]
    assert row['card_status'] == row['status'] == 'notified'
    assert store.state(1)['bot_paused']
    store.close()


@pytest.mark.parametrize('card,file', [('notified', 'uncertain'), ('notified', 'sent'), ('failed', 'failed'), ('pending', 'not_configured')])
def test_operator_retry_skips_ineligible_handoffs(tmp_path, card, file):
    from scripts.handoff_operator import retry_handoff_file_delivery
    from unittest.mock import AsyncMock
    store = SQLiteStore(':memory:')
    store.handoff(1, 'key', 'reason', True, 'summary', card, card_status=card, file_status=file)
    sender = AsyncMock(return_value='sent')
    asyncio.run(retry_handoff_file_delivery(store, Config(handoff_enabled=True, handoff_chat_id=77), 1, file_sender=sender))
    sender.assert_not_awaited()
    assert store.rows('SELECT file_status FROM handoffs')[0]['file_status'] == file
    store.close()


def test_export_redacts_state_and_preserves_long_delivered_history():
    from scripts.export_chat_history import export_chat_markdown
    store = SQLiteStore(':memory:')
    try:
        text = 'описание ' * 90 + 'код из SMS 482910'
        store.add_incoming(1, 1, text)
        batch = store.buffered(1)
        turn = store.begin_delivery(1, 1, batch, 'Доставлено')
        store.complete_delivery(turn, 1, 1, batch, 'sent')
        store.update_context(1, country='api_key=abcdefgh12345678')
        exported = export_chat_markdown(store, 1)
        assert 'описание ' * 90 in exported
        assert '482910' not in exported
        assert 'abcdefgh12345678' not in exported
        assert store.full_history(1)[0]['content'] == text
    finally:
        store.close()


def test_operator_live_route_uses_existing_transport_without_sending_card(tmp_path, monkeypatch):
    from scripts.handoff_operator import retry_handoff_file_delivery
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock
    import telethon
    import app.telegram.transport as transport_module

    store = SQLiteStore(':memory:')
    path = tmp_path / 'transcript.md'
    path.write_text('synthetic', encoding='utf-8')
    store.handoff(1, 'key', 'reason', True, 'summary', 'saved_fallback', card_status='saved_fallback', file_status='failed', transcript_path=str(path))
    client = SimpleNamespace(connect=AsyncMock(), is_user_authorized=AsyncMock(return_value=True))
    transport = SimpleNamespace(lock=SimpleNamespace(acquire=Mock()), _manager_peer=AsyncMock(), send_file=AsyncMock(return_value='saved_fallback'), shutdown=AsyncMock())
    monkeypatch.setattr(telethon, 'TelegramClient', Mock(return_value=client))
    monkeypatch.setattr(transport_module, 'TelegramTransport', Mock(return_value=transport))
    asyncio.run(retry_handoff_file_delivery(store, Config(handoff_enabled=True, handoff_chat_id=77), 1, 'key'))
    transport.lock.acquire.assert_called_once()
    client.connect.assert_awaited_once()
    transport._manager_peer.assert_awaited_once_with(77)
    transport.send_file.assert_awaited_once_with(77, str(path), fallback=True)
    transport.shutdown.assert_awaited_once()
    assert store.rows('SELECT card_status,file_status FROM handoffs') == [{'card_status': 'saved_fallback', 'file_status': 'saved_fallback'}]
    store.close()


def test_operator_retry_failure_is_uncertain_and_not_repeated(tmp_path):
    from scripts.handoff_operator import retry_handoff_file_delivery
    from unittest.mock import AsyncMock
    store = SQLiteStore(':memory:')
    path = tmp_path / 'transcript.md'
    path.write_text('synthetic', encoding='utf-8')
    store.handoff(1, 'key', 'reason', True, 'summary', 'notified', card_status='notified', file_status='failed', transcript_path=str(path))
    sender = AsyncMock(side_effect=TimeoutError('private error detail'))
    config = Config(handoff_enabled=True, handoff_chat_id=77)
    asyncio.run(retry_handoff_file_delivery(store, config, 1, file_sender=sender))
    asyncio.run(retry_handoff_file_delivery(store, config, 1, file_sender=sender))
    assert sender.await_count == 1
    assert store.rows('SELECT file_status FROM handoffs') == [{'file_status': 'uncertain'}]
    store.close()
