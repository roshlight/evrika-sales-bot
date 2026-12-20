"""Read and fingerprint supplied knowledge materials; never rewrite the source."""
import hashlib
import json
from collections import Counter
from statistics import median
from raglab.core import ROOT, SOURCE, load_chunks, write_json


def main():
    files = []
    for folder in (SOURCE, ROOT / 'edpalm_research'):
        for path in sorted(folder.rglob('*')):
            if path.suffix not in ('.json', '.jsonl', '.md') or not path.is_file():
                continue
            raw = path.read_bytes()
            text = raw.decode('utf-8-sig')
            if path.suffix == '.json':
                json.loads(text)
            elif path.suffix == '.jsonl':
                for line in text.splitlines():
                    if line.strip():
                        json.loads(line)
            files.append({'path': path.relative_to(ROOT).as_posix(), 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'retrieval_source': path == SOURCE / 'rag_chunks.jsonl'})
    chunks = load_chunks(True)
    sources = json.loads((SOURCE / 'sources.json').read_text(encoding='utf-8'))
    source_ids = {s['source_id'] for s in sources}
    broken = [(c['id'], s['source_id']) for c in chunks for s in c['sources'] if s['source_id'] not in source_ids]
    commercial = json.loads((SOURCE / 'commercial_data.json').read_text(encoding='utf-8'))
    report = dict(files=files, total_chunks=len(chunks), semantic_chunks=len(load_chunks()), excluded_ids=[c['id'] for c in chunks if c['retrieval_mode'] != 'semantic'], unique_ids=len({c['id'] for c in chunks}), exact_duplicate_texts=len(chunks)-len({c['text'] for c in chunks}), characters={'min': min(len(c['text']) for c in chunks), 'median': median(len(c['text']) for c in chunks), 'max': max(len(c['text']) for c in chunks)}, evidence_status=dict(Counter(c['evidence_status'] for c in chunks)), broken_source_links=broken, source_records=len(sources), scoped_grades={c['id']:c['scope']['grades'] for c in chunks if c['scope']['grades']}, scoped_markets={c['id']:c['scope']['markets'] for c in chunks if len(c['scope']['markets'])<2}, active_price_offers=len(commercial['offers']), disallowed_price_observations=sum(not o['quote_eligible'] for o in commercial['observations']))
    write_json(ROOT / 'reports/source_audit.json', report)
    print('Parsed and fingerprinted', len(files), 'knowledge materials; eligible chunks', report['semantic_chunks'], 'broken links', len(broken))


if __name__ == '__main__':
    main()
