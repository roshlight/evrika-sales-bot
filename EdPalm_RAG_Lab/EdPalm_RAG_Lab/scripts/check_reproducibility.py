"""Reproduce saved rankings in a fresh engine without permitting any API call."""
import hashlib
import json
from raglab.core import ROOT, EmbeddingClient, write_json
from raglab.search import SearchEngine


class CacheOnlyClient(EmbeddingClient):
    def _request(self, texts, model):
        raise RuntimeError('Reproducibility verification requires existing cached embeddings')


def main():
    report = json.loads((ROOT / 'reports/benchmark_results.json').read_text(encoding='utf-8'))
    records = {r['id']:r for r in (json.loads(line) for line in (ROOT/'evals/retrieval_queries.jsonl').read_text(encoding='utf-8').splitlines() if line.strip())}
    engine = SearchEngine(client=CacheOnlyClient())
    failures = []
    comparisons = 0
    max_score_delta = 0.0
    for row in report['per_query']:
        if row['k'] != 8:
            continue
        method, model, variant = row['config_id'].split('__')
        query = records[row['id']]
        response = engine.search(query['query'], query['context'], model=model if model!='lexical' else 'text-embedding-3-small', variant=variant, method=method, k=8, filters=query['filters'])
        expected = row['ranking']
        actual = response['results']
        comparisons += 1
        if [x['id'] for x in expected] != [x['id'] for x in actual]:
            failures.append({'id':row['id'],'config_id':row['config_id'],'reason':'rank_changed'})
        else:
            delta = max((abs(x['score']-y['score']) for x,y in zip(expected,actual)), default=0)
            max_score_delta=max(max_score_delta,delta)
            if delta>1e-6:
                failures.append({'id':row['id'],'config_id':row['config_id'],'reason':'score_changed','delta':delta})
    current_code = {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in report['hashes']['code']}
    result = {'stable':not failures,'comparisons_at_k8':comparisons,'api_requests':0,'failures':failures,'max_score_delta':max_score_delta,'current_code_hashes':current_code,'original_code_hashes':report['hashes']['code'],'note':'Fresh process, persistent cache only. Thresholds and selected configuration remain unchanged. Code identity guards can change without changing ranking.'}
    write_json(ROOT/'reports/reproducibility.json',result)
    print('Stable:',not failures,'comparisons:',comparisons,'API requests: 0','max delta:',max_score_delta)
    if failures:
        raise SystemExit(1)


if __name__=='__main__':
    main()
