from unittest.mock import AsyncMock

import pytest

from app.agent.runtime import AgentResult, AgentRuntime
from app.agent.tools import HandoffNotSentError
from app.config import Config
from app.storage.sqlite_store import SQLiteStore


class FakeRPCError(Exception):
    code = 403


@pytest.mark.parametrize('definite', [False, True])
@pytest.mark.parametrize('code', [403, 'SECRET_CODE', True, None])
async def test_notification_diagnostic_metadata_only(caplog, definite, code):
    secret = 'SECRET_EXCEPTION_TEXT'
    rpc = FakeRPCError(secret)
    rpc.code = code
    error = rpc
    if definite:
        error = HandoffNotSentError('SECRET_WRAPPER_TEXT')
        error.__cause__ = rpc
    store = SQLiteStore(':memory:')
    try:
        notifier = AsyncMock(side_effect=error)
        runtime = AgentRuntime(store, None, None,
            Config(handoff_enabled=True, handoff_chat_id=456), notifier)
        staged = AgentResult('draft', handoffs=[{
            'reason': 'PRIVATE_REASON', 'summary': 'PRIVATE_SUMMARY',
            'client_consent': True,
        }])
        store.update_context(123, handoff_consent=True)
        await runtime.commit(123, [{'message_id': 1}], 1, staged, lambda: True)
        row = store.rows('SELECT handoff_key, status FROM handoffs')[0]
        assert row['status'] == ('failed' if definite else 'uncertain')
        assert not store.state(123)['bot_paused']
        assert staged.confirmed_handoff_ack is None
        notifier.assert_awaited_once()
        records = [r for r in caplog.records if r.name == 'app.agent.runtime']
        assert len(records) == 1
        record = records[0]
        message = record.getMessage()
        expected_code = 403 if type(code) is int else None
        assert f'handoff_key={row["handoff_key"]}' in message
        if definite:
            assert 'notification not_sent' in message
            assert 'exception_class=HandoffNotSentError rpc_code=None' in message
            assert f'cause_class=FakeRPCError cause_rpc_code={expected_code}' in message
        else:
            assert 'notification uncertain' in message
            assert f'exception_class=FakeRPCError rpc_code={expected_code}' in message
            assert 'cause_class=None cause_rpc_code=None' in message
        assert record.exc_info is None and record.stack_info is None
        for value in (secret, 'SECRET_WRAPPER_TEXT', 'SECRET_CODE',
                      'PRIVATE_SUMMARY', 'PRIVATE_REASON', 'tg://user', 'chat_id='):
            assert value not in message
    finally:
        store.close()
