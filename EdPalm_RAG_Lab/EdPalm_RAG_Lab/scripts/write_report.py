"""Render measured benchmark results; never generates synthetic metrics."""
import json
from collections import defaultdict
import numpy as np
from raglab.core import ROOT, write_json


def read(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))


def pct(value):
    return '—' if value is None else f'{100*value:.1f}%'


def main():
    result = read('reports/benchmark_results.json')
    records = [json.loads(x) for x in (ROOT / 'evals/retrieval_queries.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
    by_id = {r['id']: r for r in records}
    selected = result['selected']
    cid, k = selected['config_id'], selected['k']
    summaries = result['summaries']
    chosen = next(s for s in summaries if s['split']=='heldout' and s['config_id']==cid and s['k']==k)
    build = read('reports/index_build.json')
    rebuild = read('reports/index_rebuild.json')
    ledger = [json.loads(x) for x in (ROOT / 'reports/api_usage.jsonl').read_text(encoding='utf-8').splitlines() if x]
    lines = ['# EdPalm RAG Lab — фактический эксперимент', '',
             f'Конфигурация выбрана только на tune: **{cid}, Top-K={k}**. Правило выбора и пороги записаны в `frozen_config.json` до первого поиска heldout. Итоговый heldout ниже используется для проверки, не для перенастройки.', '',
             '## Данные и границы', '',
             '108 semantic-чанков, шесть независимых индексов. OP010 и все служебные документы исключены. 180 синтетических предварительно размеченных запросов: 117 tune / 63 heldout. Разметку необходимо проверить человеку; это не независимая реальная клиентская выборка. 15 event/policy-only не входят в оценку фактологического отказа. На heldout 41 отвечаемый и 15 фактологически не полностью отвечаемых запросов.', '',
             'Варианты: A — ситуация+ответ; B — ситуация; C — ситуация+формулировки из заголовка/тегов+ответ. C не использует eval-данные. FTS5 — простой unicode61 baseline без русского стемминга; гибрид — RRF с константой 60 и полными ранжированными списками.', '',
             'Recall по смысловым группам и полнота учитывают OR внутри группы и AND между группами. Полезный ограничивающий документ может считаться релевантным, но не подтверждает неизвестный факт. Результаты поиска не измеряют качество генерации или продажи.', '',
             '## Сравнение на heldout при K=5', '',
             '| Метод | Модель | Вариант | Hit@5 | Покрытие групп@5 | Полнота@5 | MRR@5 | Отказ F1 |',
             '|---|---|---|---:|---:|---:|---:|---:|']
    for s in summaries:
        if s['split']=='heldout' and s['k']==5:
            lines.append(f"| {s['method']} | {s['model'] or '—'} | {s['variant']} | {pct(s['hit'])} | {pct(s['group_recall'])} | {pct(s['complete_coverage'])} | {s['mrr']:.3f} | {pct(s['no_answer_f1'])} |")
    lines += ['', '## Модели, представления и эффект гибрида', '',
              'Следующие разницы — описательные результаты при фиксированном K=5. Они не используются для изменения уже замороженной конфигурации.', '',
              '| Модель | Вариант | Vector: полнота | Hybrid: полнота | Hybrid − vector, п.п. |', '|---|---|---:|---:|---:|']
    for model in sorted({s['model'] for s in summaries if s['model']}):
        for variant in 'ABC':
            vector = next(s for s in summaries if s['split']=='heldout' and s['k']==5 and s['model']==model and s['variant']==variant and s['method']=='vector')
            hybrid = next(s for s in summaries if s['split']=='heldout' and s['k']==5 and s['model']==model and s['variant']==variant and s['method']=='hybrid')
            lines.append(f"| {model} | {variant} | {pct(vector['complete_coverage'])} | {pct(hybrid['complete_coverage'])} | {100*(hybrid['complete_coverage']-vector['complete_coverage']):+.1f} |")
    lines += ['', 'При одинаковом методе и представлении сравнивайте полноту и ошибки по запросам. Одна дополнительная успешная задача из 41 отвечаемой меняет показатель примерно на 2,44 п.п.; небольшие различия не доказывают устойчивого превосходства модели.', '',
              '## Выбранная конфигурация и K', '', '| K | Tune: полнота | Heldout: полнота | Heldout: precision | Heldout: покрытие групп |', '|---:|---:|---:|---:|---:|']
    for kk in (1,3,5,8):
        t = next(s for s in summaries if s['split']=='tune' and s['config_id']==cid and s['k']==kk)
        h = next(s for s in summaries if s['split']=='heldout' and s['config_id']==cid and s['k']==kk)
        lines.append(f"| {kk} | {pct(t['complete_coverage'])} | {pct(h['complete_coverage'])} | {pct(h['precision'])} | {pct(h['group_recall'])} |")
    lines += ['', f"Для выбранного K={k}: полнота heldout {pct(chosen['complete_coverage'])}, Hit {pct(chosen['hit'])}, принятие отвечаемых {pct(chosen['answerable_acceptance'])}, recall отказа {pct(chosen['no_answer_recall'])}. Матрица отказа: `{chosen['no_answer_confusion']}`.", '',
              'Выбор K приоритетно максимизирует полноту доказательств; это может давать больший контекст. Проверка влияния лишнего контекста на генератор и стоимость генерации остаётся отдельным экспериментом.', '',
              '## Скорость, индексация и usage', '', '| Модель | Вариант | Сборка, с | Токены | API запросы |', '|---|---|---:|---:|---:|']
    for b in build:
        lines.append(f"| {b['model']} | {b['variant']} | {b['elapsed_ms']/1000:.2f} | {b['tokens']} | {b['requests']} |")
    lines += ['', '| Модель | Холодные одиночные API вызовы в benchmark | p50, мс | p95, мс |', '|---|---:|---:|---:|']
    for model in sorted({s['model'] for s in summaries if s['model']}):
        values = [r['timing']['api_ms'] for r in result['per_query'] if r['k']==8 and model in r['config_id'] and r['timing']['cache_source']=='api']
        lines.append(f"| {model} | {len(values)} | {np.percentile(values,50):.1f} | {np.percentile(values,95):.1f} |" if values else f'| {model} | 0 | — | — |')
    local = [r['timing']['local_ms'] for r in result['per_query'] if r['k']==k and r['config_id']==cid]
    lines += ['', f'Локальная часть выбранной конфигурации: p50={np.percentile(local,50):.3f} мс, p95={np.percentile(local,95):.3f} мс. Включает токенизацию, кэш/SQLite и ранжирование; API выделен отдельно. Первый query embedding переиспользуется между A/B/C и vector/hybrid, поэтому нулевой API latency на кэшированных конфигурациях не означает бесплатного холодного запроса.', '',
              f"Benchmark usage: `{result['api_usage']}`. Полный журнал текущего запуска стенда: {len(ledger)} попыток, {sum(bool(r['error']) for r in ledger)} ошибок, {sum(r.get('tokens') or 0 for r in ledger)} usage-токенов. Денежная стоимость **не рассчитана**: подтверждённый тариф провайдера отсутствует; цена OpenAI автоматически не подставляется.", '',
              f"Повторная сборка: {sum(r['reused'] for r in rebuild)} векторов переиспользовано, {sum(r['recomputed'] for r in rebuild)} пересчитано, {sum(r['requests'] for r in rebuild)} API вызовов. Повтор рангов: stable={result['reproducibility']['stable']}, {result['reproducibility']['comparisons']} сравнений.", '',
              '## Проблемные запросы выбранной конфигурации', '']
    failures = [r for r in result['per_query'] if r['split']=='heldout' and r['config_id']==cid and r['k']==k and r.get('sufficiency') not in ('event_only','policy_only') and ((r['answerable'] and not r['metrics']['complete_coverage']) or r['abstain']==r['answerable'])]
    for r in failures:
        q = by_id[r['id']]
        lines.append(f"- **{r['id']}**: {q['query']} Контекст: {q['context'] or 'нет'}. Ожидаемые группы: `{q['required_groups']}`; найдено: `{[x['id'] for x in r['ranking']]}`; отказ={r['abstain']}, answerable={r['answerable']}.")
    if not failures:
        lines.append('На этой небольшой предварительной выборке ошибок по выбранным критериям нет; это не доказательство отсутствия ошибок в эксплуатации.')
    lines += ['', '## Применимость и редактура', '',
              f"Ошибок по явным структурированным фильтрам выбранной конфигурации: {chosen['applicability_errors']}. Этот показатель не проверяет смысловую путаницу внутри ответов: тарифы и виды аттестации часто не размечены отдельными полями. Универсальные чанки остаются кандидатами. Страна не превращается в рынок автоматически.", '',
              'Измеренные смысловые соседи, потенциальные дубли, выбросы и чрезмерно общие чанки перечислены в `chunk_quality_report.md`; координаты PCA/UMAP не использовались для их определения. Сходство не является основанием автоматически удалять чанк.', '',
              '## Рекомендация для следующей интеграции', '',
              f'Кандидат для пилотной интеграции — **{cid}, K={k}**, выбранный на настройке. Прежде чем использовать отказ как автономное решение, проверьте его ошибки и предварительные метки: высокий cosine сам по себе не доказывает наличие подтверждённого ответа. Передавайте генератору ограничения, источники и scope каждого найденного чанка; цены и внешние действия должны обслуживаться отдельными подтверждёнными компонентами.', '',
              'Окончательный выбор между моделями по качеству, цене и скорости нельзя сводить к одной метрике. Таблица фиксирует результаты именно этого синтетического корпуса; тариф API неизвестен. Для финального производственного решения нужна экспертная разметка и независимые обезличенные реальные обращения. Telegram-бот данным стендом не создан и не изменён.', '']
    (ROOT / 'reports/retrieval_report.md').write_text('\n'.join(lines), encoding='utf-8')
    write_json(ROOT / 'reports/cost_summary.json', {'cost': None, 'reason':'Provider price not confirmed','attempts':len(ledger),'errors':sum(bool(r['error']) for r in ledger),'tokens':sum(r.get('tokens') or 0 for r in ledger)})
    print('Wrote reports/retrieval_report.md')


if __name__ == '__main__':
    main()
