# -*- coding: utf-8 -*-
"""Адресная проверка восстановления после HTTP 503 (задание V2.3.4, §2)."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, r'D:\myClaude\telegram-agent-club — копия')

from app.agent.conversation import ConversationManager
from app.agent.runtime import AgentResult
from app.config import Config
from app.storage.sqlite_store import SQLiteStore


class HttpError(Exception):
    def __init__(self, status):
        self.status_code = status
        super().__init__(f'HTTP {status}')


def make_manager(store, runtime, sent, **overrides):
    options = dict(
        debounce_seconds=0, max_buffer_seconds=0,
        generation_timeout_seconds=1.0,
        max_generation_attempts=2, background_retry_attempts=0,
        slow_notice_seconds=10, typing_per_chunk_max_seconds=0,
    )
    options.update(overrides)
    config = Config(**options)

    async def send(chat_id, text):
        sent.append(text)

    manager = ConversationManager(store, runtime, send, config)

    async def fast_pause(chat_id, revision, current, seconds):
        await asyncio.sleep(min(seconds, 0.01))
        return current()

    manager._retry_pause = fast_pause
    return manager


async def finish(manager):
    await asyncio.wait_for(asyncio.gather(*manager.tasks.values()), 5)


# --- Сценарий A: 503 на первой попытке, успех на второй. Ответ доходит. ---
class RecoverOnceRuntime:
    supports_preparation_cache = True

    def __init__(self):
        self.calls = 0
        self.caches = []

    async def generate(self, chat_id, batch, revision, current, *, preparation_cache=None):
        self.calls += 1
        self.caches.append(preparation_cache)
        preparation_cache['prepared'] = True
        if self.calls == 1:
            raise HttpError(503)
        return AgentResult('С возвращением! Учёба на платформе идёт в удобном темпе.')

    async def commit(self, chat_id, batch, revision, result, current):
        return result.content


async def scenario_a():
    store = SQLiteStore(':memory:')
    runtime = RecoverOnceRuntime()
    sent = []
    manager = make_manager(store, runtime, sent)
    await manager.enqueue(1, 1, 'Здравствуйте!')
    await finish(manager)
    assert runtime.calls == 2, runtime.calls
    assert runtime.caches[0] is runtime.caches[1] and runtime.caches[1]['prepared']
    assert sent == ['С возвращением! Учёба на платформе идёт в удобном темпе.'], sent
    assert not store.buffered(1)
    print('PASS A: 503 -> retry with preparation_cache -> answer delivered, buffer empty')


# --- Сценарий B: обе попытки 503. Уведомление о сбое, вопрос остаётся в буфере. ---
class Always503Runtime:
    def __init__(self):
        self.calls = 0

    async def generate(self, chat_id, batch, revision, current):
        self.calls += 1
        raise HttpError(503)

    async def commit(self, chat_id, batch, revision, result, current):
        raise AssertionError('commit must not run')


async def scenario_b():
    store = SQLiteStore(':memory:')
    runtime = Always503Runtime()
    sent = []
    manager = make_manager(store, runtime, sent)
    await manager.enqueue(1, 1, 'Сколько стоит обучение?')
    await finish(manager)
    assert runtime.calls == 2, runtime.calls
    assert len(sent) == 1 and 'вопрос сохранён' in sent[0].lower(), sent
    assert store.buffered(1) and store.buffered(1)[0]['raw_text'] == 'Сколько стоит обучение?'
    assert store.rows('SELECT status FROM incoming_messages')[0]['status'] == 'buffered'
    print('PASS B: two 503s -> transient-failure notice, customer question preserved in buffer')


# --- Сценарий C: продолжение после следующего входящего сообщения. ---
async def scenario_c():
    store = SQLiteStore(':memory:')
    runtime = Always503Runtime()
    sent = []
    manager = make_manager(store, runtime, sent)
    await manager.enqueue(1, 1, 'Сколько стоит обучение?')
    await finish(manager)
    # Клиент пишет ещё: буфер объединяется, генерация теперь успешна.
    runtime2 = RecoverOnceRuntime()
    manager.runtime = runtime2
    await manager.enqueue(1, 2, 'Ну что, есть ответ?')
    await finish(manager)
    # RecoverOnceRuntime fails once per runtime instance: the resumed turn
    # retries transient 503 and delivers the answer over the combined buffer.
    assert runtime2.calls == 2, runtime2.calls
    assert sent[-1] == 'С возвращением! Учёба на платформе идёт в удобном темпе.'
    assert not store.buffered(1)
    combined = store.history(1)
    assert [m['role'] for m in combined][-2:] == ['user', 'assistant']
    print('PASS C: next incoming message regenerates over the combined buffer and delivers')


# --- Сценарий D: не-временная ошибка (400) по-прежнему не ретраится как 503. ---
class BadRequestRuntime:
    def __init__(self):
        self.calls = 0

    async def generate(self, chat_id, batch, revision, current):
        self.calls += 1
        raise HttpError(400)

    async def commit(self, chat_id, batch, revision, result, current):
        return result.content


async def scenario_d():
    store = SQLiteStore(':memory:')
    runtime = BadRequestRuntime()
    sent = []
    manager = make_manager(store, runtime, sent)
    await manager.enqueue(1, 1, 'вопрос')
    await finish(manager)
    assert runtime.calls == 1, runtime.calls
    # A permanent 4xx is not retried and the question stays buffered (existing
    # worker behaviour: no silent data loss).
    assert store.buffered(1)
    print('PASS D: non-transient 400 does not consume the retry budget')


asyncio.run(scenario_a())
asyncio.run(scenario_b())
asyncio.run(scenario_c())
asyncio.run(scenario_d())
print('ALL 503 RECOVERY CHECKS PASSED')
