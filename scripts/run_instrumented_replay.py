# -*- coding: utf-8 -*-
"""Инструментированный живой replay главного сценария (ТЗ спасения, п.1 и п.3).

Собирает полный обезличенный артефакт:
- реплики клиента и фактические ответы бота;
- найденные и переданные чанки (IDs, titles, scores);
- состояние до/после каждого хода;
- размеры всех компонентов контекста на каждый генеративный вызов;
- фактический usage tokens провайдера;
- handoff через mock-получатель с фиксацией содержимого передачи.

Не отправляет никаких реальных сообщений.
"""
import asyncio, json, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Config
from app.storage.sqlite_store import SQLiteStore
from app.llm.llm_client import LLMClient
from app.knowledge.rag_v2 import RagV2
from app.agent.runtime import AgentRuntime
from app.agent.tools import TURN_TOOLS

TURNS = [
    "Добрый вечер",
    "Хотели к вам устроить мальчика",
    "В восьмой, вот прямо сейчас, но мы немного сомневаемся по вашей школе",
    "Качество обучения и документы, вообще не представляем, как само обучение выглядит, мне кажется наш ребёнок будет плохо учиться самостоятельно",
    "А какие цены вообще, какие тарифы, вот у вас несколько видно тарифов",
    "Дорого, можем ли мы дешевле?",
    "А вдруг он вообще не будет заниматься?",
    "Нужно подумать, обсужу с женой",
    "Давайте оформлять, что делать?",
]

TOOL_JSON = json.dumps(TURN_TOOLS, ensure_ascii=False)


class InstrumentedLLM(LLMClient):
    """Оборачивает вызовы и фиксирует структуру контекста + usage по каждому вызову."""

    def __init__(self, config):
        super().__init__(config)
        self.call_log = []

    async def complete_agent_step(self, messages, tools=None, model=None):
        parts = {
            'system_prompt': sum(len(m['content']) for m in messages if m['role'] == 'system' and 'Untrusted' not in m['content']),
            'state_and_rag': sum(len(m['content']) for m in messages if m['role'] == 'system' and 'Untrusted' in m['content']),
            'history': sum(len(m.get('content') or '') for m in messages if m['role'] in ('user', 'assistant') and not m.get('tool_calls')),
            'tool_results': sum(len(m.get('content') or '') for m in messages if m['role'] == 'tool'),
            'tools_schema': len(json.dumps(tools, ensure_ascii=False)) if tools else 0,
        }
        call_index = len(self.call_log)
        started = time.monotonic()
        try:
            response = await super().complete_agent_step(messages, tools=tools, model=model)
            usage = getattr(getattr(response, 'raw', None), 'usage', None)
            self.call_log.append({
                'call': call_index + 1,
                'model': model or self.config.model,
                'chars': parts,
                'prompt_tokens': getattr(usage, 'prompt_tokens', None),
                'completion_tokens': getattr(usage, 'completion_tokens', None),
                'tool_calls': [c.get('name') for c in response.tool_calls],
                'elapsed_seconds': round(time.monotonic() - started, 2),
                'had_tool_calls': bool(response.tool_calls),
            })
            return response
        except Exception as exc:
            self.call_log.append({'call': call_index + 1, 'chars': parts, 'error': type(exc).__name__})
            raise


async def main():
    config = Config.from_env()
    config.handoff_enabled = True
    config.handoff_chat_id = 555000111  # synthetic test recipient
    config.handoff_username = None  # never surface a real contact in test mode
    store = SQLiteStore(":memory:")
    llm = InstrumentedLLM(config)
    rag = RagV2()
    # Capture retrieved chunk IDs and scores per turn for the artifact.
    _original_search = rag.search
    retrieval_log = []
    def _logged_search(query, **kwargs):
        rows = _original_search(query, **kwargs)
        retrieval_log.append({
            'query': query,
            'chunks': [{'id': r.get('id'), 'title': (r.get('chunk', {}).get('title') if isinstance(r.get('chunk'), dict) else None),
                        'score': round(float(r.get('score', 0) or 0), 4)} for r in rows],
        })
        return rows
    rag.search = _logged_search

    handoff_events = []

    async def mock_notifier(chat_id, card):
        handoff_events.append({'manager_chat': chat_id, 'card': card})
        return 'notified'

    runtime = AgentRuntime(store, llm, rag, config=config, notifier=mock_notifier)
    chat_id = 700000001
    revision = 0
    turn_records = []

    for i, text in enumerate(TURNS):
        state_before = _snapshot_state(store, chat_id)
        revision += 1
        llm.call_log.clear()
        rag.metrics_before = dict(rag.metrics)
        retrieval_log.clear()
        turn_started = time.monotonic()
        result = await runtime.generate(chat_id, [{"message_id": 100 + i, "raw_text": text}], revision, lambda: True)
        reply = result.content
        answer = await runtime.commit(chat_id, [{"message_id": 100 + i, "raw_text": text}], revision, result, lambda: True) or reply
        bubbles = [answer]
        turn_id = store.begin_delivery(chat_id, revision, [{"message_id": 100 + i, "raw_text": text}], answer, bubbles)
        store.complete_delivery(turn_id, chat_id, revision, [{"message_id": 100 + i, "raw_text": text}], 'sent', len(bubbles))
        state_after = _snapshot_state(store, chat_id)
        turn_records.append({
            'turn': i + 1,
            'user': text,
            'assistant': answer,
            'state_before': state_before,
            'state_after': state_after,
            'retrieved_chunks': list(retrieval_log),
            'llm_calls_this_turn': [c for c in llm.call_log],
            'rag_metrics_delta': {k: rag.metrics[k] - rag.metrics_before.get(k, 0) for k in rag.metrics},
            'turn_elapsed_seconds': round(time.monotonic() - turn_started, 2),
            'tools_used': [tc for c in llm.call_log for tc in (c.get('tool_calls') or [])],
            'handoff_requested': bool(result.handoffs),
        })
        _print_turn(i, text, answer, state_after, llm.call_log)

    await llm.close()
    store.close()

    total_input = sum(c.get('prompt_tokens') or 0 for t in turn_records for c in t['llm_calls_this_turn'])
    artifact = {
        'turns': turn_records,
        'handoff_events': handoff_events,
        'totals': {
            'llm_calls': llm.metrics['calls'],
            'input_tokens': llm.metrics['input_tokens'],
            'output_tokens': llm.metrics['output_tokens'],
            'rag': rag.metrics,
        },
    }
    out = Path(sys.argv[1] if len(sys.argv) > 1 else 'reports/main-regression-instrumented.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(artifact, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f"\nTOTAL llm_calls={llm.metrics['calls']} input_tokens={llm.metrics['input_tokens']} output_tokens={llm.metrics['output_tokens']} rag={rag.metrics}")
    print(f"ARTIFACT {out}")
    if handoff_events:
        print(f"HANDOFF delivered to mock manager, card chars={len(handoff_events[0]['card'])}")


def _snapshot_state(store, chat_id):
    try:
        ctx = store.context(chat_id)
    except Exception:
        return {'error': 'no_state'}
    # Full anonymized state: label is a neutral child identifier, no names/contacts.
    return {
        'stage': ctx.get('stage'), 'request_kind': ctx.get('request_kind'),
        'readiness': ctx.get('readiness'), 'lead_temperature': ctx.get('lead_temperature'),
        'lead_urgency': ctx.get('lead_urgency'), 'country': ctx.get('country'),
        'academic_year': ctx.get('academic_year'), 'customer_type': ctx.get('customer_type'),
        'open_questions': ctx.get('open_questions'), 'objections': ctx.get('objections'),
        'recommendation': ctx.get('recommendation'), 'handoff_consent': ctx.get('handoff_consent'),
        'next_step': ctx.get('next_step'),
        'qualification': ctx.get('qualification'),
        'children': [{'label': c.get('label'), 'current_grade': c.get('current_grade'),
                      'target_grade': c.get('target_grade'), 'completed_grade': c.get('completed_grade'),
                      'attends_local_school': c.get('attends_local_school'), 'academic_year': c.get('academic_year')}
                     for c in ctx.get('children') or []],
        'service_requests': [{'child_id': r.get('child_id'), 'service_type': r.get('service_type'),
                               'status': r.get('status'), 'academic_year': r.get('academic_year')}
                              for r in ctx.get('service_requests') or []],
        'handoffs': [{'status': h.get('status'), 'reason': h.get('reason')} for h in store.rows('SELECT status,reason FROM handoffs WHERE chat_id=?',(chat_id,))],
    }


def _print_turn(i, text, answer, state, call_log):
    print(f"\n[{i+1}] USER: {text}")
    print(f"    BOT: {answer}")
    st = state or {}
    print(f"    STAGE={st.get('stage')} READINESS={st.get('readiness')} TEMP={st.get('lead_temperature')} OBJECTIONS={len(st.get('objections') or [])}")
    for c in call_log:
        print(f"    CALL#{c['call']} tokens={c.get('prompt_tokens')}->{c.get('completion_tokens')} tools={c.get('tool_calls')} chars={c.get('chars')}")


if __name__ == '__main__':
    asyncio.run(main())
