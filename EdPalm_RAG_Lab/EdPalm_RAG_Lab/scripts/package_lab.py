"""Create a reproducible archive without secrets or query caches."""
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from raglab.core import ROOT

ARCHIVE=ROOT/'EdPalm_RAG_Lab.zip'
INCLUDE_FILES=['README.md','ARCHITECTURE.md','requirements.txt','requirements-lock.txt','.env.example','raglab','scripts','tests','evals','static','reports','indexes','edpalm_rag_v1/edpalm_rag_v1']
EXCLUDE_PARTS={'.env','.venv','__pycache__','.pytest_cache','embedding_cache.sqlite3','ui_reviews.sqlite3'}
EXCLUDE_NAMES={'embedding_cache.sqlite3','ui_reviews.sqlite3'}


def files():
    out=[]
    for entry in INCLUDE_FILES:
        p=ROOT/entry
        if p.is_file(): out.append(p)
        elif p.is_dir(): out.extend(x for x in p.rglob('*') if x.is_file())
    return sorted({p for p in out if not any(part in EXCLUDE_PARTS for part in p.parts) and p.name not in EXCLUDE_NAMES and '.pyc' not in p.suffixes})


def main():
    selected=files()
    expected=['text-embedding-3-large__A.sqlite3','text-embedding-3-large__B.sqlite3','text-embedding-3-large__C.sqlite3','text-embedding-3-small__A.sqlite3','text-embedding-3-small__B.sqlite3','text-embedding-3-small__C.sqlite3']
    indexes={p.name for p in (ROOT/'indexes').glob('text-embedding-3-*__?.sqlite3')}
    if set(expected)!=indexes: raise ValueError('Expected exactly six embedding index files')
    forbidden=[p for p in selected if p.name=='.env' or p.name in EXCLUDE_NAMES]
    if forbidden: raise ValueError('Secret/cache included')
    archive_temp=ARCHIVE.with_suffix('.zip.tmp')
    manifest=[]
    with ZipFile(archive_temp,'w',ZIP_DEFLATED,compresslevel=6) as z:
        for path in selected:
            rel=Path('EdPalm_RAG_Lab')/path.relative_to(ROOT)
            raw=path.read_bytes()
            z.writestr(rel.as_posix(),raw)
            manifest.append({'path':rel.as_posix(),'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
        inventory={'name':'EdPalm_RAG_Lab','files':manifest,'excluded':['.env','indexes/embedding_cache.sqlite3','reports/ui_reviews.sqlite3','.venv','__pycache__'],'embedding_indexes':expected,'total_files':len(manifest)}
        z.writestr('EdPalm_RAG_Lab/archive_manifest.json',json.dumps(inventory,ensure_ascii=False,indent=2).encode())
    archive_temp.replace(ARCHIVE)
    print(json.dumps({'archive':str(ARCHIVE),'bytes':ARCHIVE.stat().st_size,'files':len(manifest),'embedding_indexes':len(indexes),'excluded_secrets':True},ensure_ascii=False))


if __name__=='__main__': main()
