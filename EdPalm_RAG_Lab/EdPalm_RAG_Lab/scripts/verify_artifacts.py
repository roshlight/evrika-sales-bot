"""Acceptance checks across the measured lab artifacts; no external requests."""
import json
from pathlib import Path
import sqlite3
import numpy as np
from raglab.core import ROOT, load_index, models, write_json
from raglab.visualization import load_projection


def main():
    required = ['README.md','requirements.txt','.env.example','scripts/build_index.py','scripts/benchmark_retrieval.py','scripts/visualize_embeddings.py','evals/retrieval_queries.jsonl','reports/benchmark_results.json','reports/benchmark_results.csv','reports/retrieval_report.md','reports/chunk_quality_report.md','reports/embedding_maps/index.html','reports/reproducibility.json']
    missing = [p for p in required if not (ROOT/p).is_file()]
    if missing:
        raise ValueError('Missing artifacts: '+', '.join(missing))
    checks=[]
    for model in models():
        for variant in 'ABC':
            chunks,vectors=load_index(model,variant)
            assert len(chunks)==108 and 'OP010' not in [c['id'] for c in chunks]
            assert np.allclose(np.linalg.norm(vectors,axis=1),1,atol=1e-6)
            projection=load_projection(model,variant)
            assert np.asarray(projection['pca']).shape==(108,2)
            assert np.asarray(projection['umap']).shape==(108,2)
            assert np.isfinite(projection['pca']).all() and np.isfinite(projection['umap']).all()
            checks.append({'model':model,'variant':variant,'shape':list(vectors.shape),'projection_current':True})
    benchmark=json.loads((ROOT/'reports/benchmark_results.json').read_text(encoding='utf-8'))
    assert len(benchmark['summaries'])==120
    assert benchmark['selected']['selected_on']=='tune'
    assert benchmark['reproducibility']['stable']
    repeat=json.loads((ROOT/'reports/reproducibility.json').read_text(encoding='utf-8'))
    assert repeat['stable'] and repeat['api_requests']==0
    # Check exact local secret is absent from output artifacts without printing it.
    from dotenv import dotenv_values
    secret=dotenv_values(ROOT/'.env').get('EMBEDDING_API_KEY','')
    leaks=[]
    paths=[ROOT/'README.md',ROOT/'.env.example']
    for folder in ('reports','evals','static'):
        paths.extend(p for p in (ROOT/folder).rglob('*') if p.suffix in ('.md','.json','.jsonl','.csv','.html','.js','.txt'))
    if secret:
        for path in paths:
            if secret in path.read_text(encoding='utf-8-sig'):
                leaks.append(path.relative_to(ROOT).as_posix())
    assert not leaks, 'Secret found in output artifacts'
    write_json(ROOT/'reports/acceptance_checks.json',{'status':'passed','indexes':checks,'summaries':len(benchmark['summaries']),'required_artifacts':required,'secret_leaks':len(leaks),'fresh_process_reproducibility':repeat['stable']})
    print('Artifacts verified: 6 indexes, 12 projections, 120 summary rows, no key in published local artifacts.')


if __name__=='__main__':
    main()
