import json
import math

import numpy as np
import pytest

from raglab.metrics import ranking_metrics, summarize
from raglab.search import SearchEngine, applicable, abstention_features, should_abstain, tokenize
from scripts.benchmark_retrieval import (choose_configuration, load_evaluations,
                                         run_benchmark, tune_threshold)


def chunk(cid, text, scope=None):
    return dict(id=cid, text=text, situation=text, typical_answer=text,
                title=text, tags=[], scope=scope or {})


class FakeClient:
    def __init__(self):
        self.calls = []

    def embed(self, texts, model):
        self.calls.append((texts, model))
        return np.array([[1., 0.]], dtype=np.float32), dict(api_ms=0., cache_hit=False, tokens=2, requests=1, errors=0)


@pytest.fixture
def engine():
    chunks = [chunk('a', 'Учёба школа', {'grades': []}),
              chunk('b', 'Школа учёба', {'grades': [9]}),
              chunk('c', 'Тариф оплата', {'grades': [1]})]
    client = FakeClient()
    vectors = np.array([[1., 0.], [1., 0.], [0., 1.]], dtype=np.float32)
    result = SearchEngine(chunks=chunks, client=client, fts_path=':memory:', index_loader=lambda m, v: (chunks, vectors))
    yield result
    result.close()


def test_unicode_fts_punctuation_and_deterministic_ties(engine):
    assert tokenize('УЧЁБА, école!') == ['учеба', 'école']
    result = engine.search('учеба OR "* (', method='fts', k=8)
    assert [r['id'] for r in result['results']] == ['a', 'b']
    assert not engine.client.calls
    assert result['query_vector'] is None
    assert result['timing']['cache_source'] == 'not_applicable'


def test_filters_preserve_universal_and_apply_before_topk(engine):
    for method in ('fts', 'vector', 'hybrid'):
        result = engine.search('школа', method=method, filters={'grade': 1}, k=8)
        assert 'a' in [r['id'] for r in result['results']]
        assert 'b' not in [r['id'] for r in result['results']]
    assert applicable(chunk('x', '', {'markets': ['RU', 'INTL'], 'academic_year': 'any'}), {'market': 'RU', 'grade': 7, 'academic_year': '2026'})
    assert not applicable(chunk('x', '', {'countries': ['RU']}), {'country': 'KZ'})
    with pytest.raises(ValueError, match='Unknown applicability'):
        engine.search('школа', method='fts', filters={'guess': 'x'})


def test_cosine_rrf_query_cache_across_variants(engine):
    vector = engine.search('учеба', method='vector', variant='A', k=3)
    assert [r['id'] for r in vector['results']] == ['a', 'b', 'c']
    assert [r['cosine'] for r in vector['results']] == [1., 1., 0.]
    hybrid = engine.search('учеба', method='hybrid', variant='B', k=3)
    assert hybrid['results'][0]['score'] == pytest.approx(2 / 61)
    assert hybrid['timing']['cache_source'] == 'memory'
    assert len(engine.client.calls) == 1
    engine.search('учеба', context='другой контекст', method='vector')
    assert len(engine.client.calls) == 2


def test_empty_queries_no_embeddings_and_invalid_dimension(engine):
    assert engine.search('  ', method='hybrid')['results'] == []
    assert not engine.client.calls
    engine._query_vectors[('text-embedding-3-small', 'x')] = (np.array([1., 0., 0.]), ())
    with pytest.raises(ValueError, match='dimensions'):
        engine.search('x', method='vector')


@pytest.mark.parametrize('method', ['vector', 'hybrid'])
@pytest.mark.parametrize('persistent_hit', [False, True])
def test_provider_identity_drift_rejected_even_with_matching_dimensions(method, persistent_hit):
    chunks = [chunk('a', 'школа')]
    calls = []

    class IdentityClient:
        def embed(self, texts, model):
            calls.append(texts)
            return np.array([[1., 0.]]), dict(response_models=['provider-v1'], cache_hit=persistent_hit, api_ms=0.)

    engine = SearchEngine(chunks=chunks, client=IdentityClient(), fts_path=':memory:',
                          index_loader=lambda m, v: (chunks, np.array([[1., 0.]])),
                          identity_loader=lambda m, v: ['provider-v1' if v == 'A' else 'provider-v2'])
    try:
        engine.search('школа', method=method, variant='A')
        _, cached_meta = engine._embed('школа', 'text-embedding-3-small')
        assert cached_meta['response_models'] == ['provider-v1']
        assert cached_meta['cache_source'] == 'memory'
        with pytest.raises(ValueError, match='provider model identities differ'):
            engine.search('школа', method=method, variant='B')
        assert len(calls) == 1
        with pytest.raises(ValueError, match='provider model identities differ'):
            engine.search('новый вопрос', method=method, variant='B')
        assert len(calls) == 2
    finally:
        engine.close()


@pytest.mark.parametrize('identities', [None, [], ['one', 'two'], ['']])
def test_default_loader_requires_valid_query_identity(monkeypatch, identities):
    from raglab import core
    chunks = [chunk('a', 'школа')]
    monkeypatch.setattr(core, 'load_index', lambda m, v: (chunks, np.array([[1., 0.]])))
    manifest_calls = []

    def manifest(model, variant):
        manifest_calls.append((model, variant))
        return ['provider-v1']

    monkeypatch.setattr(core, 'index_response_models', manifest)

    class Client:
        def embed(self, texts, model):
            return np.array([[1., 0.]]), dict(response_models=identities, cache_hit=True)

    engine = SearchEngine(chunks=chunks, client=Client(), fts_path=':memory:')
    try:
        with pytest.raises(ValueError, match='Query response model identity'):
            engine.search('школа', method='vector')
        assert manifest_calls == [('text-embedding-3-small', 'A')]
        assert not engine._query_vectors
    finally:
        engine.close()


def test_group_alternatives_novelty_and_multipart():
    record = dict(required_groups=[['a', 'a2'], ['b']], alternative_ids=['a2'], filters={})
    results = [dict(id=cid, chunk={}) for cid in ['a2', 'a', 'x', 'b']]
    metrics = ranking_metrics(record, results, 3)
    assert metrics['group_recall'] == .5
    assert metrics['document_recall'] == pytest.approx(2 / 3)
    assert metrics['recall'] == metrics['document_recall']
    assert metrics['precision'] == pytest.approx(2 / 3)
    assert metrics['mrr'] == 1
    assert metrics['group_novelty_ndcg'] == pytest.approx(1 / (1 + 1 / math.log2(3)))
    assert metrics['binary_ndcg'] == pytest.approx((1 + 1 / math.log2(3)) / (1 + 1 / math.log2(3) + .5))
    assert metrics['ndcg'] == metrics['binary_ndcg']
    assert metrics['complete_coverage'] == 0
    assert ranking_metrics(record, results, 4)['complete_coverage'] == 1
    simple = dict(expected_ids=['a'], alternative_ids=['a2'])
    assert ranking_metrics(simple, [dict(id='a2')], 1)['group_recall'] == 1
    assert ranking_metrics(simple, [dict(id='a2')], 1)['document_recall'] == .5


def test_no_answer_is_separate_from_limitation_retrieval():
    record = dict(expected_ids=['policy'], alternative_ids=[])
    metrics = ranking_metrics(record, [dict(id='policy')], 1)
    summary = summarize([dict(answerable=False, abstain=True, metrics=metrics)])
    assert summary['hit'] is None
    assert summary['limitation_hit'] == 1
    assert summary['no_answer_f1'] == 1


def test_empty_required_groups_do_not_turn_limitations_into_answers():
    metrics = ranking_metrics(dict(required_groups=[], expected_ids=[], alternative_ids=['limit']), [dict(id='limit')], 1)
    assert metrics['document_recall'] == metrics['binary_ndcg'] == 1
    assert metrics['gold_groups'] == 0
    assert metrics['group_recall'] == metrics['complete_coverage'] == 0
    summary = summarize([dict(answerable=False, abstain=True, metrics=metrics)])
    assert summary['limitation_hit'] == 1


def test_event_policy_exclusion_from_all_abstention_denominators_and_tuning():
    metrics = ranking_metrics(dict(required_groups=[['a']]), [dict(id='a')], 1)
    base = [dict(split='tune', sufficiency='confirmed', answerable=answerable,
                 abstain=not answerable, metrics=metrics,
                 features=dict(confidence=confidence, empty=False, missing_fact_marker=False))
            for answerable, confidence in [(True, .8), (False, .2)]]
    excluded = [dict(base[0], answerable=False, abstain=False, sufficiency=s,
                     features=dict(confidence=100., empty=False, missing_fact_marker=True))
                for s in ('event_only', 'policy_only')]
    summary = summarize(base + excluded)
    assert summary['count'] == 4
    assert summary['abstention_eligible_count'] == 2
    assert summary['abstention_excluded_count'] == 2
    assert summary['event_only_count'] == summary['policy_only_count'] == 1
    assert summary['no_answer_accuracy'] == summary['no_answer_f1'] == 1
    assert summary['no_answer_confusion'] == dict(tp=1, fp=0, fn=0, tn=1)
    assert tune_threshold(base) == tune_threshold(base + excluded)
    assert summarize(excluded)['no_answer_accuracy'] is None
    with pytest.raises(ValueError, match='No eligible'):
        tune_threshold(excluded)


def test_tuning_rejects_heldout_and_selects_threshold():
    metrics = ranking_metrics(dict(expected_ids=['a']), [dict(id='a')], 1)
    rows = [dict(split='tune', answerable=answerable, metrics=metrics,
                 features=dict(confidence=confidence, empty=False, missing_fact_marker=False))
            for answerable, confidence in [(True, .8), (True, .7), (False, .2), (False, .3)]]
    rule = tune_threshold(rows)
    assert .3 < rule['threshold'] < .7
    assert all(should_abstain(r['features'], rule) != r['answerable'] for r in rows)
    with pytest.raises(ValueError, match='tune'):
        tune_threshold([dict(rows[0], split='heldout')])
    with pytest.raises(ValueError, match='tune'):
        choose_configuration([dict(rows[0], split='heldout')])


def eval_record(cid, split, query='учеба', answerable=True):
    return dict(id=cid, group_id=cid, split=split, query=query, context='', filters={},
                expected_ids=['a'] if answerable else [], alternative_ids=[],
                required_groups=[['a']] if answerable else [], answerable=answerable,
                category='ordinary' if answerable else 'unknown', sufficiency='test',
                label_status='provisional_human_review', origin='synthetic')


def test_split_leakage_rejected(tmp_path):
    records = [eval_record('one', 'tune'), dict(eval_record('two', 'heldout'), group_id='one')]
    path = tmp_path / 'eval.jsonl'
    path.write_text('\n'.join(json.dumps(r) for r in records), encoding='utf-8')
    with pytest.raises(ValueError, match='leaks'):
        load_evaluations(path, expected_count=2)


def test_benchmark_freezes_before_heldout_and_repeats_stably(tmp_path, engine, capsys):
    records = [eval_record('one', 'tune'), eval_record('two', 'tune', 'точная цена', False),
               eval_record('three', 'heldout'), eval_record('four', 'heldout', 'точная цена', False),
               dict(eval_record('five', 'heldout', answerable=False), sufficiency='event_only'),
               dict(eval_record('six', 'heldout', answerable=False), sufficiency='policy_only')]
    path = tmp_path / 'eval.jsonl'
    path.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in records), encoding='utf-8')
    original_search = engine.search
    count = 0

    def observe(*args, **kwargs):
        nonlocal count
        count += 1
        # 9 configurations * 2 tune queries precede any heldout search.
        if count > 18:
            assert (tmp_path / 'out' / 'frozen_config.json').exists()
        return original_search(*args, **kwargs)

    engine.search = observe
    result = run_benchmark(path, tmp_path / 'out', ['fake'], expected_count=6, engine=engine)
    assert result['reproducibility']['stable']
    assert len(result['summaries']) == 9 * 2 * 4
    assert result['selected']['selected_on'] == 'tune'
    assert len(engine.client.calls) == 2  # Reused across variants and heldout paraphrases.
    assert result['api_usage']['requests'] == 2
    assert result['cost'] is None
    assert 'tariff unavailable' in result['cost_reason']
    assert result['selected']['objective'][1] == 'group_novelty_ndcg'
    assert all('sufficiency' in r for r in result['per_query'])
    assert all(r['abstention_excluded_count'] == 2 for r in result['summaries'] if r['split'] == 'heldout')
    errors = json.loads((tmp_path / 'out' / 'per_query_errors.json').read_text(encoding='utf-8'))
    assert not any(r['sufficiency'] in ('event_only', 'policy_only') and 'unsupported_answer_acceptance' in r['reasons'] for r in errors)
    progress = capsys.readouterr().out
    assert 'split=tune config=' in progress and 'split=heldout config=' in progress
    assert (tmp_path / 'out' / 'benchmark_results.csv').exists()
    assert (tmp_path / 'out' / 'per_query_errors.json').exists()
