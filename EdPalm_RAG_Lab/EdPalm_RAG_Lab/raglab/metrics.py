"""Group-aware ranking metrics, independent of the abstention decision."""
from __future__ import annotations

import math

from raglab.search import applicable

ABSTENTION_EXCLUSIONS = frozenset({'event_only', 'policy_only'})


def abstention_eligible(row):
    return row.get('sufficiency') not in ABSTENTION_EXCLUSIONS


def relevance_groups(record):
    """Each required group is one information need; IDs inside it substitute.

    Legacy single-part labels without required_groups treat expected/alternative
    IDs as one set of acceptable answers. Multipart labels must declare groups.
    """
    groups = [set(g) for g in record.get('required_groups', []) if g]
    if 'required_groups' not in record:
        ids = set(record.get('expected_ids', [])) | set(record.get('alternative_ids', []))
        groups = [ids] if ids else []
    return groups


def ranking_metrics(record, results, k):
    groups = relevance_groups(record)
    relevant = set().union(*groups) if groups else set()
    # Alternative IDs remain relevant for precision/MRR even with explicit groups;
    # group coverage requires the explicit substitution mapping in required_groups.
    relevant |= set(record.get('expected_ids', [])) | set(record.get('alternative_ids', []))
    ids = [r['id'] for r in results[:k]]
    seen_ids, covered = set(), set()
    hits, gains = [], []
    for cid in ids:
        fresh = cid not in seen_ids
        hit = fresh and cid in relevant
        newly = {i for i, group in enumerate(groups) if cid in group} - covered if fresh else set()
        hits.append(int(hit))
        # Cap gain at 1 to keep ideal DCG and nDCG bounded when groups overlap.
        gains.append(int(bool(newly)))
        covered.update(newly)
        seen_ids.add(cid)
    dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains))
    # Group novelty uses a theoretical one-new-group-per-rank ideal. This is
    # deliberately labeled separately from conventional binary document nDCG.
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(groups))))
    document_recall = sum(hits) / len(relevant) if relevant else 0.0
    document_dcg = sum(h / math.log2(i + 2) for i, h in enumerate(hits))
    document_ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    binary_ndcg = document_dcg / document_ideal if document_ideal else 0.0
    invalid = sum(not applicable(r.get('chunk', {}), record.get('filters')) for r in results[:k])
    return dict(hit=float(any(hits)), precision=sum(hits) / k,
                recall=document_recall, document_recall=document_recall,
                group_recall=len(covered) / len(groups) if groups else 0.0,
                mrr=next((1 / (i + 1) for i, h in enumerate(hits) if h), 0.0),
                ndcg=binary_ndcg, binary_ndcg=binary_ndcg,
                group_novelty_ndcg=dcg / ideal if ideal else 0.0,
                multipart_coverage=len(covered) / len(groups) if groups else 0.0,
                complete_coverage=float(bool(groups) and len(covered) == len(groups)),
                applicability_errors=invalid, applicability_error_rate=invalid / len(ids) if ids else 0.0,
                gold_groups=len(groups), relevant_documents=len(relevant), retrieved=len(ids))


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else None


def summarize(rows):
    """Ranking averages use answerable cases; limitation retrieval is separate."""
    rows = list(rows)
    eligible = [r for r in rows if abstention_eligible(r)]
    answerable = [r for r in eligible if r['answerable']]
    unanswerable = [r for r in eligible if not r['answerable']]
    metrics = ('hit', 'precision', 'recall', 'document_recall', 'group_recall', 'mrr',
               'ndcg', 'binary_ndcg', 'group_novelty_ndcg', 'multipart_coverage', 'complete_coverage')
    result = {key: mean(r['metrics'][key] for r in answerable) for key in metrics}
    result.update(count=len(rows), answerable_count=len(answerable), no_answer_count=len(unanswerable),
                  abstention_eligible_count=len(eligible),
                  abstention_excluded_count=len(rows) - len(eligible),
                  event_only_count=sum(r.get('sufficiency') == 'event_only' for r in rows),
                  policy_only_count=sum(r.get('sufficiency') == 'policy_only' for r in rows),
                  limitation_hit=mean(r['metrics']['hit'] for r in unanswerable if r['metrics']['relevant_documents']),
                  multipart_complete=mean(r['metrics']['complete_coverage'] for r in answerable if r['metrics']['gold_groups'] > 1),
                  applicability_errors=sum(r['metrics']['applicability_errors'] for r in rows),
                  applicability_error_rate=mean(r['metrics']['applicability_error_rate'] for r in rows))
    tp = sum(r['abstain'] for r in unanswerable)
    fp = sum(r['abstain'] for r in answerable)
    fn = len(unanswerable) - tp
    tn = len(answerable) - fp
    result.update(no_answer_precision=tp / (tp + fp) if tp + fp else None,
                  no_answer_recall=tp / (tp + fn) if tp + fn else None,
                  no_answer_f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
                  answerable_acceptance=tn / len(answerable) if answerable else None,
                  no_answer_accuracy=(tp + tn) / len(eligible) if eligible else None,
                  no_answer_confusion=dict(tp=tp, fp=fp, fn=fn, tn=tn))
    rates = [v for v in (result['no_answer_recall'], result['answerable_acceptance']) if v is not None]
    result['no_answer_balanced_accuracy'] = mean(rates)
    return result
