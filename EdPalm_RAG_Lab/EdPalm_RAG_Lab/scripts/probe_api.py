import time
import numpy as np
from raglab.core import EmbeddingClient, ROOT, models, now, write_json


def main():
    client = EmbeddingClient()
    results = []
    for model in models():
        result = {'model': model, 'checked_at': now(), 'base_url': client.base}
        try:
            text = 'Как устроено обучение в онлайн-школе?'
            a, first = client.embed([text], model, use_cache=False)
            b, batch = client.embed([text, 'Можно ли пройти пробный урок?'], model, use_cache=False)
            c, repeat = client.embed([text], model, use_cache=False)
            if a.shape != c.shape or b.shape != (2, a.shape[1]):
                raise ValueError('Single/batch/repeat dimensions differ')
            result.update(status='passed', dimension=a.shape[1], batch_size=b.shape[0], finite=bool(np.isfinite(b).all()), repeat_cosine=float(a[0] @ c[0]), batch_cosine=float(a[0] @ b[0]), max_repeat_delta=float(np.abs(a-c).max()), calls=[first,batch,repeat])
            actual = sorted({name for call in (first, batch, repeat) for name in call['response_models']})
            result.update(response_models=actual, model_alias=actual != [model])
            if result['repeat_cosine'] < .999 or result['batch_cosine'] < .999:
                result['status'] = 'incompatible'
            if len(actual) != 1:
                result['status'] = 'incompatible'
        except Exception as exc:
            result.update(status='failed', error=type(exc).__name__)
        results.append(result)
        print(model, result['status'], 'dimension', result.get('dimension'))
    write_json(ROOT / 'reports/api_probe.json', results)
    if any(r['status'] != 'passed' for r in results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
