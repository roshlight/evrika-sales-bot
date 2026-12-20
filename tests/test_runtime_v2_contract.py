"""Focused contract tests for the V2 single-call, structured-state runtime."""
import json

from app.agent.runtime import AgentRuntime
from app.llm.llm_client import LLMResponse
from app.storage.sqlite_store import SQLiteStore


class V2Retriever:
    def __init__(self):
        self.catalog_calls = []

    def search(self, query, **kwargs):
        self.catalog_calls.append(kwargs)
        return [{'id': 'R001', 'chunk': {'text': 'Проверенный справочный текст', 'title': 'Знание'},
                 'provenance': {'sources': ['S01'], 'evidence_status': 'verified'}}]


class FinalLLM:
    def __init__(self, response=None):
        self.response = response or LLMResponse(content='Здравствуйте! Чем могу помочь?')
        self.calls = []

    async def complete_agent_step(self, messages, tools=None):
        self.calls.append((messages, tools))
        return self.response


async def test_ordinary_turn_is_one_call_with_compact_structured_state():
    store = SQLiteStore(':memory:')
    store.update_context(101, customer_type='new', country='CA',
                        qualification_updates={'goal': 'math'})
    store.update_context(101, children_updates=[{'label': 'child-1', 'current_grade': 6}])
    llm, retriever = FinalLLM(), V2Retriever()

    result = await AgentRuntime(store, llm, retriever).generate(
        101, [{'message_id': 1, 'raw_text': 'Спасибо большое!'}], 1, lambda: True)

    assert result.content == 'Здравствуйте! Чем могу помочь?'
    assert len(llm.calls) == 1
    assert not result.updates and not result.handoffs
    state_message = llm.calls[0][0][1]['content']
    payload = json.loads(state_message.split(': ', 1)[1])
    assert payload['customer_state']['country'] == 'CA'
    assert payload['customer_state'].get('goal') == 'math'
    assert payload['customer_state']['children'][0]['current_grade'] == 6
    assert payload['retrieved_school_knowledge'] == []
    assert payload['retrieval_status'] == 'skipped'
    assert retriever.catalog_calls == []


async def test_model_structured_updates_are_staged_not_persisted_by_generate():
    store = SQLiteStore(':memory:')
    llm = FinalLLM(LLMResponse(
        content='Для какого класса нужна подготовка?',
        tool_calls=[{'name': 'update_customer_context', 'arguments': {
            'qualification_updates': {'goal': 'exam preparation'}}}],
    ))
    result = await AgentRuntime(store, llm, V2Retriever()).generate(
        102, [{'message_id': 2, 'raw_text': 'Нужна подготовка к экзамену'}], 1, lambda: True)

    assert len(llm.calls) == 1
    assert result.content == 'Для какого класса нужна подготовка?'
    assert result.updates == [{'qualification_updates': {'goal': 'exam preparation'}}]
    assert store.context(102)['qualification'] == {}
