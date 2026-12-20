"""Generate offline maps/diagnostics from existing indexes only. No API calls."""
import argparse
import json

from raglab.core import ROOT, models
from raglab.visualization import build_projection, write_standalone


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', choices=models(), action='append')
    parser.add_argument('--variant', choices=['A', 'B', 'C'], action='append')
    parser.add_argument('--output', default=str(ROOT / 'reports' / 'embedding_maps' / 'index.html'))
    args = parser.parse_args()
    datasets, reports, missing = [], [], []
    for model in args.model or models():
        for variant in args.variant or ['A', 'B', 'C']:
            try:
                data, report = build_projection(model, variant)
            except (FileNotFoundError, ValueError) as exc:
                missing.append({'model': model, 'variant': variant, 'error': str(exc)})
                print(f'{model}/{variant}: unavailable ({exc})')
                continue
            datasets.append(data)
            reports.append(report)
            print(f'{model}/{variant}: {len(data["chunks"])} points, actual PCA + UMAP, seed {data["seed"]}')
    target = ROOT / 'reports'
    target.mkdir(parents=True, exist_ok=True)
    (target / 'embedding_quality.json').write_text(json.dumps({'indexes': reports, 'missing': missing}, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = ['# Embedding geometry quality report', '',
             'All distances and candidate flags use cosine in the original embedding space. '
             'PCA/UMAP are visual aids and are not used for neighbor measurements. '
             'Heuristic flags require human review; no source changes or deletions were made.', '']
    for report in reports:
        lines += [f'## {report["model"]} / {report["variant"]}', '',
                  f'{report["count"]} chunks; {report["dimension"]} dimensions. '
                  f'Near-duplicate pairs (cosine ≥ .95): {len(report["near_duplicates"])}. '
                  f'Exact text duplicate groups: {len(report["exact_text_duplicates"])}.', '', report['caveat'], '']
        for key, label in [('outlier_candidate', 'Outliers'), ('broad_chunk_candidate', 'Broad/common chunks'), ('cross_topic_candidate', 'Cross-topic neighborhoods')]:
            lines += [f'### {label}', '']
            candidates = [row for row in report['chunks'] if row[key]]
            for row in candidates:
                neighbors = ', '.join(f'{neighbor["id"]}: {neighbor["cosine"]:.4f}' for neighbor in row['neighbors'])
                lines.append(f'- {row["id"]}: mean top-5={row["mean_top5_cosine"]:.4f}; appearances={row["top5_occurrences"]}; neighbors {neighbors}')
            if not candidates:
                lines.append('No candidates under the stated thresholds.')
            lines.append('')
    if missing:
        lines += ['## Unavailable indexes', ''] + [f'- {row["model"]}/{row["variant"]}: {row["error"]}' for row in missing]
    (target / 'chunk_quality_report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    if not datasets:
        raise SystemExit('No built indexes available; no map generated. Build indexes first.')
    print(f'Saved standalone map: {write_standalone(datasets, args.output)}')
    if missing:
        raise SystemExit('Partial map generated; some requested indexes are unavailable (see quality report).')


if __name__ == '__main__':
    main()
