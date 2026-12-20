import asyncio
import json

from app.config import Config
from app.llm.llm_client import LLMClient, LLMResponse


class _Choice:
    def __init__(self, content, finish_reason):
        self.message = type('M', (), {'content': content, 'tool_calls': None})()
        self.finish_reason = finish_reason


class _Response:
    def __init__(self, content, finish_reason):
        self.choices = [_Choice(content, finish_reason)]
        self.usage = type('U', (), {'prompt_tokens': 10, 'completion_tokens': 5})()


class _Completions:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


class _Chat:
    def __init__(self, responses):
        self.completions = _Completions(responses)


class _Client:
    def __init__(self, responses):
        self.chat = _Chat(responses)

    async def close(self):
        return None


def test_truncated_answer_is_retried_once_with_larger_budget():
    client = _Client([_Response('обрезанный текст', 'length'), _Response('полный ответ', 'stop')])
    llm = LLMClient(config=Config(api_key='x', max_completion_tokens=900), client=client)
    result = asyncio.run(llm.complete_agent_step([{'role': 'user', 'content': 'hi'}]))
    assert result.content == 'полный ответ'
    budgets = [call['max_completion_tokens'] for call in client.chat.completions.calls]
    assert budgets == [900, 1800]

def test_truncated_answer_never_returns_partial_prose():
    client = _Client([_Response('обрезанный', 'length'), _Response('снова обрезанный', 'length')])
    llm = LLMClient(config=Config(api_key='x', max_completion_tokens=900), client=client)
    result = asyncio.run(llm.complete_agent_step([{'role': 'user', 'content': 'hi'}]))
    assert 'обрезанный' not in result.content
    assert result.content


def test_truncated_tool_call_is_not_executed():
    client = _Client([_Response('', 'length'), _Response('', 'length')])
    llm = LLMClient(config=Config(api_key='x'), client=client)
    result = asyncio.run(llm.complete_agent_step(
        [{'role': 'user', 'content': 'hi'}], tools=[{'type': 'function', 'function': {'name': 'x'}}]))
    assert result.tool_calls == []
    assert len(client.chat.completions.calls) == 2
    assert client.chat.completions.calls[0]['max_completion_tokens'] == 1200
