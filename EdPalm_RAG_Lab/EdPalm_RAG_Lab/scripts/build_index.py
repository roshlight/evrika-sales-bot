import argparse
import json
from raglab.core import ROOT, EmbeddingClient, build_index, models, write_json


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--report', default='index_build.json')
    args = p.parse_args()
    client = EmbeddingClient()
    probe = ROOT / 'reports/api_probe.json'
    records = json.loads(probe.read_text(encoding='utf-8')) if probe.exists() else []
    if not isinstance(records, list) or len(records) != len(models()) or {r.get('model') for r in records} != set(models()) or any(r.get('status') != 'passed' or r.get('base_url') != client.base or type(r.get('dimension')) is not int or r['dimension'] < 1 for r in records):
        raise SystemExit('Run python -m scripts.probe_api successfully first')
    dimensions = {r['model']: r['dimension'] for r in records}
    results = []
    for model in models():
        for variant in 'ABC':
            result = build_index(model, variant, client)
            if result['dimension'] != dimensions[model]:
                raise RuntimeError('Index dimension differs from validated API probe')
            results.append(result)
            print(model, variant, 'rows', result['count'], 'updated', result['recomputed'], flush=True)
            write_json(ROOT / 'reports' / args.report, results)


if __name__ == '__main__':
    main()
