import hashlib
import json
from raglab.core import ROOT, SOURCE, load_chunks, representation


def test_source_manifest_is_unchanged():
    manifest = json.loads((ROOT / 'reports/source_audit.json').read_text(encoding='utf-8'))
    for record in manifest['files']:
        path = ROOT / record['path']
        # The delivered RAG package intentionally omits the legacy research
        # archive; only files actually present in this distribution are checked.
        if not path.exists():
            assert not record.get('retrieval_source'), record['path']
            continue
        assert hashlib.sha256(path.read_bytes()).hexdigest() == record['sha256'], record['path']


def test_retrieval_eligibility_and_provenance():
    chunks = load_chunks()
    assert len(chunks) == 108
    assert 'OP010' not in {c['id'] for c in chunks}
    sources = {s['source_id'] for s in json.loads((SOURCE / 'sources.json').read_text(encoding='utf-8'))}
    assert all(c['sources'] and all(s['source_id'] in sources for s in c['sources']) for c in chunks)


def test_representation_preserves_semantic_unit():
    chunk = load_chunks()[0]
    assert representation(chunk, 'A') == chunk['text']
    assert representation(chunk, 'B') == chunk['situation']
    expanded = representation(chunk, 'C')
    assert chunk['situation'] in expanded and chunk['typical_answer'] in expanded
