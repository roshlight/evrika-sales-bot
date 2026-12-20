import copy
import json
import subprocess
import sys
from collections import Counter

import pytest

from scripts import prepare_evals as ev


def test_frozen_artifacts_reproduce_byte_for_byte():
    first = ev.build()
    second = ev.build()
    assert first == second
    assert 'retrieval_queries.jsonl' in first
    assert 'queries.jsonl' not in first
    for name, content in first.items():
        assert (ev.EVALS / name).read_bytes() == content, name
    manifest = json.loads(first['manifest.json'])
    assert manifest['queries_path'] == 'evals/retrieval_queries.jsonl'
    assert manifest['queries_sha256'] == ev.digest(first['retrieval_queries.jsonl'])


def test_check_cli_succeeds_without_modifying_artifacts():
    paths = [ev.EVALS / name for name in ev.build()]
    before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths}
    result = subprocess.run(
        [sys.executable, '-X', 'utf8', '-m', 'scripts.prepare_evals', '--check'],
        cwd=ev.ROOT, capture_output=True, text=True, encoding='utf-8', timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['status'] == 'validated'
    assert before == {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths}


def test_check_rejects_changed_artifact_without_repairing_it(tmp_path, monkeypatch):
    artifacts = ev.build()
    for name, content in artifacts.items():
        (tmp_path / name).write_bytes(content)
    target = tmp_path / ev.QUERIES_FILENAME
    changed = target.read_bytes() + b'\n'
    target.write_bytes(changed)
    # Isolate only the output location; use real compiled corpus artifacts.
    monkeypatch.setattr(ev, 'EVALS', tmp_path)
    monkeypatch.setattr(ev, 'build', lambda: artifacts)
    monkeypatch.setattr(sys, 'argv', ['prepare_evals', '--check'])
    with pytest.raises(ValueError, match='Frozen artifact differs'):
        ev.main()
    assert target.read_bytes() == changed


def test_split_leakage_rejected_even_when_split_counts_are_preserved():
    rows = ev.read_jsonl(ev.EVALS / ev.QUERIES_FILENAME)
    chunks = {row['id']: row for row in ev.read_jsonl(ev.SOURCE / 'rag_chunks.jsonl')}
    controls = ev.read_jsonl(ev.SOURCE / 'evaluation_cases.jsonl')
    authored = ev.read_tsv(ev.EVALS / 'authored.tsv')
    ev.validate(rows, chunks, controls, authored)
    bad = copy.deepcopy(rows)
    sizes = Counter(row['group_id'] for row in bad)
    tune = next(row for row in bad if row['split'] == 'tune' and sizes[row['group_id']] > 1)
    heldout = next(row for row in bad if row['split'] == 'heldout' and sizes[row['group_id']] > 1)
    tune['split'], heldout['split'] = heldout['split'], tune['split']
    assert Counter(row['split'] for row in bad) == Counter(row['split'] for row in rows)
    with pytest.raises(ValueError, match='Paraphrase group leakage'):
        ev.validate(bad, chunks, controls, authored)
