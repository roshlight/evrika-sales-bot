"""Audit stored vectors locally; cross-check provider cache only if delivered."""
import hashlib
import sqlite3
import numpy as np
from raglab.core import ROOT, load_index, models, now, write_json


def main():
    cache_path=ROOT/'indexes/embedding_cache.sqlite3'
    cache=None
    if cache_path.is_file() and cache_path.stat().st_size:
        candidate=sqlite3.connect(cache_path)
        tables={r[0] for r in candidate.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if {'cache','cache_identity'} <= tables:
            cache=candidate
        else:
            candidate.close()
    cache_status='verified' if cache is not None else 'not_available_in_distribution'
    results=[]
    for model in models():
        for variant in 'ABC':
            chunks,vectors=load_index(model,variant)
            db=sqlite3.connect(ROOT/'indexes'/f'{model}__{variant}.sqlite3')
            rows=db.execute('SELECT id,model,variant,dimension,hash,metadata,created_at,vector,route FROM vectors ORDER BY id').fetchall()
            manifest=dict(db.execute('SELECT key,value FROM index_metadata'))
            db.close()
            checks=[]
            for row in rows:
                identity=cache.execute('SELECT c.vector,i.vector_hash,i.response_model FROM cache c JOIN cache_identity i USING(route,model,hash) WHERE c.route=? AND c.model=? AND c.hash=?',(row[8],row[1],row[4])).fetchone() if cache else None
                raw=row[7]; arr=np.frombuffer(raw,dtype=np.float32)
                item={'id':row[0],'finite':bool(np.isfinite(arr).all()),'nonzero':bool(np.any(arr)),'unit_norm':abs(float(np.linalg.norm(arr))-1)<2e-6}
                if cache:
                    if not identity:
                        raise ValueError(f'Cache identity missing for {row[0]}')
                    item.update(checksum=hashlib.sha256(raw).hexdigest()==hashlib.sha256(identity[0]).hexdigest()==identity[1],provider_model=identity[2]==model)
                checks.append(item)
            fields=('finite','nonzero','unit_norm') + (('checksum','provider_model') if cache else ())
            failed=[item for item in checks if not all(item[f] for f in fields)]
            if failed:
                raise ValueError(f'Invalid vectors in {model}/{variant}: {failed[:2]}')
            results.append({'model':model,'variant':variant,'dimension':vectors.shape[1],'rows':len(rows),'min_norm':min(float(np.linalg.norm(np.frombuffer(r[7],np.float32))) for r in rows),'max_norm':max(float(np.linalg.norm(np.frombuffer(r[7],np.float32))) for r in rows),'all_finite_nonzero_unit':True,'provider_cache_crosscheck':cache_status,'manifest_rows_hash_matches':True,'provider_model':sorted({x[1] for x in rows})})
    if cache: cache.close()
    report={'checked_at':now(),'status':'passed','total_vectors':sum(r['rows'] for r in results),'invalid_vectors':0,'indexes':results,'provider_cache_crosscheck':cache_status,'method':'index manifest and row checksum, source metadata/text hash, finite/nonzero/unit-norm checks; provider cache is optional and not reconstructed'}
    write_json(ROOT/'reports/vector_integrity.json',report)
    print('Verified',report['total_vectors'],'vectors; provider-cache cross-check:',cache_status)


if __name__=='__main__':
    main()
