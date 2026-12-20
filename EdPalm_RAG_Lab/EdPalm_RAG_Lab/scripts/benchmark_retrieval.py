"""Sequential, split-safe retrieval benchmark; run with python -m scripts.benchmark_retrieval.

API activity only occurs when the operator runs this entrypoint. Each measurement
is one search, never a batch estimate. Query vectors are reused across variants.

Predeclared tune selection: maximize complete required-group coverage, then group
novelty nDCG, eligible no-answer balanced accuracy, document precision, then prefer
smaller K; configuration ID breaks remaining ties. Standard document Recall and
binary nDCG are also reported, but do not replace the group selection objective.
Event-only/policy-only cases remain auditable but never tune abstention thresholds
or enter factual no-answer denominators.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from raglab import core
from raglab.metrics import ABSTENTION_EXCLUSIONS, abstention_eligible, ranking_metrics, summarize
from raglab.search import (MISSING_FACT_PATTERNS, NO_ANSWER_RULE_VERSION, RRF_CONSTANT,
                           TOKENIZER_VERSION, SearchEngine, abstention_features,
                           should_abstain)

KS = (1, 3, 5, 8)
VARIANTS = ('A', 'B', 'C')
METRIC_DEFINITIONS = {
    'document_recall': 'Unique relevant retrieved IDs / all relevant IDs; recall is an alias.',
    'binary_ndcg': 'Binary document DCG / ideal DCG for min(K, relevant ID count); ndcg is an alias.',
    'document_relevance': 'Union of expected_ids, alternative_ids and required_groups; supporting alternatives need not establish answer sufficiency.',
    'group_recall': 'Fraction of required_groups covered; multipart_coverage is an alias. Explicit empty groups stay empty.',
    'group_novelty_ndcg': 'Gain 1 only when a rank covers a previously uncovered required group; ideal has min(K, group count) unit gains. Overlapping groups can make this upper-bound ideal unattainable.',
    'complete_coverage': 'All nonempty required_groups covered.',
    'no_answer_population': 'Exclude sufficiency event_only/policy_only from tuning, all confusion counts and all denominators.',
}


def stable_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def load_evaluations(path, known_ids=None, expected_count=180):
    records = [json.loads(line) for line in Path(path).read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    if expected_count is not None and len(records) != expected_count:
        raise ValueError(f'Expected {expected_count} evaluation records, got {len(records)}')
    seen, group_splits = set(), {}
    required = {'id', 'group_id', 'split', 'query', 'context', 'filters', 'expected_ids',
                'alternative_ids', 'required_groups', 'answerable', 'category', 'sufficiency', 'label_status', 'origin'}
    for r in records:
        if required - set(r):
            raise ValueError(f'Missing evaluation fields: {sorted(required - set(r))}')
        if r['id'] in seen:
            raise ValueError('Duplicate evaluation ID: ' + r['id'])
        seen.add(r['id'])
        if r['split'] not in ('tune', 'heldout') or not isinstance(r['answerable'], bool):
            raise ValueError('Invalid split or answerability')
        if not isinstance(r['query'], str) or not r['query'].strip() or not isinstance(r['context'], str) or not isinstance(r['filters'], dict):
            raise ValueError('Invalid query/context/filters')
        previous = group_splits.setdefault(r['group_id'], r['split'])
        if previous != r['split']:
            raise ValueError('Paraphrase group leaks between tune and heldout: ' + r['group_id'])
        groups = r['required_groups']
        if not isinstance(groups, list) or any(not isinstance(g, list) or not g for g in groups):
            raise ValueError('required_groups must be nonempty lists of interchangeable IDs')
        ids = set(r['expected_ids']) | set(r['alternative_ids']) | {cid for g in groups for cid in g}
        if known_ids is not None and ids - set(known_ids):
            raise ValueError('Unknown gold chunk IDs: ' + ', '.join(sorted(ids - set(known_ids))))
        if r['answerable'] and not ids:
            raise ValueError('Answerable case has no gold IDs')
    if {r['split'] for r in records} != {'tune', 'heldout'}:
        raise ValueError('Both tune and heldout splits are required')
    return sorted(records, key=lambda r: r['id'])


def configurations(model_names):
    # Five methods per variant: FTS, small/large vector, small/large hybrid.
    return [dict(model=None, method='fts', variant=v) for v in VARIANTS] + [
        dict(model=m, method=method, variant=v)
        for m in model_names for method in ('vector', 'hybrid') for v in VARIANTS]


def config_id(config):
    return '__'.join((config['method'], config['model'] or 'lexical', config['variant']))


def tune_threshold(rows):
    """Optimize balanced no-answer accuracy on tune only, deterministic ties.

    Compare a cosine/BM25 threshold alone against the same threshold plus the
    predefined missing-fact markers. No pattern or feature is learned from labels.
    """
    if not rows or any(r.get('split') != 'tune' for r in rows):
        raise ValueError('Threshold tuning accepts only tune rows')
    rows = [r for r in rows if abstention_eligible(r)]
    if not rows:
        raise ValueError('No eligible factual tune rows for abstention tuning')
    values = sorted({float(r['features']['confidence']) for r in rows if r['features']['confidence'] is not None})
    thresholds = [values[0] - max(1, abs(values[0]))] if values else [0.0]
    thresholds += [(a + b) / 2 for a, b in zip(values, values[1:])]
    if values:
        thresholds.append(values[-1] + max(1, abs(values[-1])))
    best = None
    for use_markers in (False, True):
        for threshold in thresholds:
            rule = dict(threshold=threshold, use_missing_fact_markers=use_markers)
            scored = [dict(r, abstain=should_abstain(r['features'], rule)) for r in rows]
            metrics = summarize(scored)
            key = (metrics['no_answer_balanced_accuracy'] or 0,
                   metrics['no_answer_f1'] or 0,
                   metrics['answerable_acceptance'] or 0, not use_markers, -threshold)
            if best is None or key > best[0]:
                best = (key, rule, metrics)
    return dict(best[1], objective='tune_no_answer_balanced_accuracy',
                tune_balanced_accuracy=best[2]['no_answer_balanced_accuracy'],
                rule_version=NO_ANSWER_RULE_VERSION)


def distribution(values):
    values = list(values)
    if not values:
        return dict(n=0, mean=None, p50=None, p95=None, p99=None, min=None, max=None)
    a = np.asarray(values, dtype=float)
    return dict(n=len(values), mean=float(a.mean()), p50=float(np.percentile(a, 50)),
                p95=float(np.percentile(a, 95)), p99=float(np.percentile(a, 99)),
                min=float(a.min()), max=float(a.max()))


def latency_summary(rows):
    # Rows at K values share one observed max-K retrieval. Deduplicate by query.
    unique = {r['id']: r for r in rows}.values()
    unique = list(unique)
    return {source: {field: distribution(r['timing'][field] for r in unique
                                        if source == 'all' or r['timing']['cache_source'] == source)
                     for field in ('api_ms', 'local_ms', 'total_ms')}
            for source in ('all', 'api', 'persistent', 'memory', 'not_applicable')}


def evaluate_config(engine, records, config):
    rows = []
    for record in records:
        response = engine.search(record['query'], context=record.get('context', ''),
                                 model=config['model'] or 'text-embedding-3-small',
                                 variant=config['variant'], method=config['method'], k=max(KS),
                                 filters=record.get('filters'))
        features = abstention_features(record, response, config['method'])
        ranking = [{key: item[key] for key in ('id', 'score', 'cosine', 'lexical_score')}
                   for item in response['results']]
        for k in KS:
            rows.append(dict(id=record['id'], group_id=record['group_id'], split=record['split'],
                             category=record['category'], answerable=record['answerable'],
                             sufficiency=record['sufficiency'],
                             config_id=config_id(config), k=k, features=features,
                             ranking=ranking[:k],
                             metrics=ranking_metrics(record, response['results'], k),
                             timing=response['timing'], usage=response.get('usage', {}),
                             abstain=False))
    return rows


def choose_configuration(tune_rows):
    if any(r['split'] != 'tune' for r in tune_rows):
        raise ValueError('Configuration selection accepts only tune rows')
    choices = []
    for cid in sorted({r['config_id'] for r in tune_rows}):
        for k in KS:
            summary = summarize(r for r in tune_rows if r['config_id'] == cid and r['k'] == k)
            # Fixed objective: first complete evidence coverage, then group novelty,
            # no-answer balanced accuracy, precision, smaller context size.
            key = (summary['complete_coverage'] or 0, summary['group_novelty_ndcg'] or 0,
                   summary['no_answer_balanced_accuracy'] or 0, summary['precision'] or 0, -k)
            choices.append((key, cid, k))
    if not choices:
        raise ValueError('No tune configurations')
    choices.sort(key=lambda x: (tuple(-v for v in x[0]), x[1]))
    key, cid, k = choices[0]
    return dict(config_id=cid, k=k, objective=['complete_coverage', 'group_novelty_ndcg', 'no_answer_balanced_accuracy', 'precision', 'smaller_k'],
                objective_values=list(key), selected_on='tune')


def artifact_hashes(engine, configs, eval_path):
    indexes = {}
    for config in configs:
        if config['model']:
            chunks, vectors = engine._index(config['model'], config['variant'])
            indexes[config['model'] + '__' + config['variant']] = stable_hash({
                'ids': [c['id'] for c in chunks], 'shape': list(vectors.shape),
                'vectors_sha256': hashlib.sha256(vectors.tobytes()).hexdigest()})
    code_paths = ('raglab/search.py', 'raglab/metrics.py', 'raglab/core.py', 'scripts/benchmark_retrieval.py')
    return dict(evaluations=file_hash(eval_path), corpus=stable_hash(engine.chunks),
                fts=engine.fingerprint, indexes=indexes,
                code={p: file_hash(core.ROOT / p) for p in code_paths})


def write_csv(path, summaries):
    fields = ['split', 'config_id', 'model', 'method', 'variant', 'k']
    fields += sorted({key for row in summaries for key, value in row.items()
                      if key not in fields and not isinstance(value, (dict, list))})
    with Path(path).open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(summaries)


def run_benchmark(eval_path, output_dir, model_names=None, expected_count=180, engine=None):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    engine = engine or SearchEngine()
    records = load_evaluations(eval_path, engine.by_id, expected_count)
    configs = configurations(core.models() if model_names is None else model_names)
    # Preload all local indexes before query latency measurement.
    hashes = artifact_hashes(engine, configs, eval_path)
    hashes['splits'] = {split: stable_hash([r for r in records if r['split'] == split]) for split in ('tune', 'heldout')}
    hashes['groups'] = stable_hash(sorted((r['id'], r['group_id'], r['split']) for r in records))
    tune_rows, thresholds = [], {}
    tune = [r for r in records if r['split'] == 'tune']
    for config in configs:
        print(f"[benchmark] split=tune config={config_id(config)} queries={len(tune)}", flush=True)
        rows = evaluate_config(engine, tune, config)
        thresholds[config_id(config)] = {}
        for k in KS:
            threshold = tune_threshold([r for r in rows if r['k'] == k])
            thresholds[config_id(config)][str(k)] = threshold
            for row in rows:
                if row['k'] == k:
                    row['abstain'] = should_abstain(row['features'], threshold)
        tune_rows.extend(rows)
    selected = choose_configuration(tune_rows)
    frozen = dict(version=2, frozen_at=datetime.now(timezone.utc).isoformat(), hashes=hashes,
                  metric_definitions=METRIC_DEFINITIONS,
                  abstention_exclusions=sorted(ABSTENTION_EXCLUSIONS),
                  configurations=configs, ks=list(KS), thresholds=thresholds, selected=selected,
                  missing_fact_patterns=list(MISSING_FACT_PATTERNS), rrf_constant=RRF_CONSTANT,
                  tokenizer=TOKENIZER_VERSION, selection_split='tune',
                  limitations=['Synthetic provisional labels require human review.',
                               'Cosine/BM25 and fixed lexical markers do not establish answer sufficiency.',
                               'Unknown metadata remains eligible; applicability metrics only test explicit restrictions.',
                               'Single K=8 search is sliced for K=1/3/5/8; latency is measured once per query/configuration.'])
    frozen['config_hash'] = stable_hash({k: v for k, v in frozen.items() if k != 'frozen_at'})
    frozen_path = output_dir / 'frozen_config.json'
    core.write_json(frozen_path, frozen)
    frozen_bytes_hash = file_hash(frozen_path)
    # Freeze on disk before the first heldout search, then use the saved config.
    frozen = json.loads(frozen_path.read_text(encoding='utf-8'))
    heldout_rows = []
    heldout = [r for r in records if r['split'] == 'heldout']
    for config in frozen['configurations']:
        print(f"[benchmark] split=heldout config={config_id(config)} queries={len(heldout)}", flush=True)
        rows = evaluate_config(engine, heldout, config)
        for row in rows:
            row['abstain'] = should_abstain(row['features'], frozen['thresholds'][row['config_id']][str(row['k'])])
        heldout_rows.extend(rows)
    all_rows = tune_rows + heldout_rows
    # Repeat every exact query/config using cached vectors; compare IDs and scores,
    # excluding timing, usage and cache flags. No new model request is needed.
    repeat_failures, repeat_rows = [], []
    original = {(r['config_id'], r['id'], r['k']): r for r in all_rows}
    for config in configs:
        print(f"[benchmark] split=tune+heldout phase=cached_repeat config={config_id(config)} queries={len(records)}", flush=True)
        repeats = evaluate_config(engine, records, config)
        repeat_rows.extend(repeats)
        for row in repeats:
            before = original[(row['config_id'], row['id'], row['k'])]
            if row['ranking'] != before['ranking']:
                repeat_failures.append(dict(config_id=row['config_id'], id=row['id'], k=row['k'], error='ranking_changed'))
            if config['model'] and row['usage'].get('requests', 0):
                repeat_failures.append(dict(config_id=row['config_id'], id=row['id'], k=row['k'], error='repeat_used_api'))
    summaries = []
    for split in ('tune', 'heldout'):
        for config in configs:
            for k in KS:
                rows = [r for r in all_rows if r['split'] == split and r['config_id'] == config_id(config) and r['k'] == k]
                summary = dict(split=split, config_id=config_id(config), **config, k=k, **summarize(rows))
                summary['latency'] = latency_summary(rows)
                summary['categories'] = {category: summarize([r for r in rows if r['category'] == category]) for category in sorted({r['category'] for r in rows})}
                summary['local_ms_p50'] = summary['latency']['all']['local_ms']['p50']
                summary['total_ms_p95'] = summary['latency']['all']['total_ms']['p95']
                summaries.append(summary)
    errors = []
    for row in all_rows:
        reasons = []
        if row['answerable'] and not row['metrics']['complete_coverage']:
            reasons.append('incomplete_evidence')
        if abstention_eligible(row) and row['abstain'] == row['answerable']:
            reasons.append('false_abstention' if row['answerable'] else 'unsupported_answer_acceptance')
        if row['metrics']['applicability_errors']:
            reasons.append('applicability')
        if reasons:
            errors.append(dict(row, reasons=reasons))
    unique_observations = [r for r in all_rows if r['k'] == max(KS)]
    result = dict(version=2, frozen_config=frozen_path.name, frozen_config_sha256=frozen_bytes_hash,
                  metric_definitions=METRIC_DEFINITIONS,
                  cost=None, cost_reason='Confirmed provider tariff unavailable; cost cannot be calculated from usage tokens.',
                  config_hash=frozen['config_hash'], hashes=hashes, selected=selected,
                  environment=dict(python=sys.version, numpy=np.__version__, sqlite=sqlite3.sqlite_version, platform=platform.platform()),
                  summaries=summaries, per_query=all_rows,
                  api_usage={field: sum(r['usage'].get(field, 0) for r in unique_observations) for field in ('requests', 'tokens', 'errors')},
                  reproducibility=dict(stable=not repeat_failures, comparisons=len(repeat_rows), failures=repeat_failures,
                                       repeat_latency={config_id(c): latency_summary([r for r in repeat_rows if r['config_id'] == config_id(c)]) for c in configs}),
                  limitations=frozen['limitations'])
    if file_hash(frozen_path) != frozen_bytes_hash:
        raise RuntimeError('Frozen configuration changed during heldout evaluation')
    core.write_json(output_dir / 'benchmark_results.json', result)
    write_csv(output_dir / 'benchmark_results.csv', summaries)
    core.write_json(output_dir / 'per_query_errors.json', errors)
    with (output_dir / 'per_query_errors.jsonl').open('w', encoding='utf-8') as stream:
        for row in errors:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    if repeat_failures:
        raise RuntimeError('Cached retrieval reproducibility failed; see benchmark_results.json')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evals', type=Path, default=core.ROOT / 'evals' / 'retrieval_queries.jsonl')
    parser.add_argument('--output', type=Path, default=core.ROOT / 'reports')
    parser.add_argument('--models', nargs='+', default=None)
    parser.add_argument('--expected-count', type=int, default=180)
    args = parser.parse_args()
    result = run_benchmark(args.evals, args.output, args.models, args.expected_count)
    print(json.dumps(dict(selected=result['selected'], api_usage=result['api_usage'], stable=result['reproducibility']['stable']), ensure_ascii=False))


if __name__ == '__main__':
    main()
