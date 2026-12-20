"""Check the supplied EdPalm content package. No network, model or external actions."""
import argparse
import json
import re
from collections import Counter
from pathlib import Path
from statistics import median


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write-results', action='store_true', help='Write qa_results.json in this folder')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    errors, warnings, checks = [], [], []

    def require(condition, message):
        if not condition:
            errors.append(message)

    def load_json(name):
        return json.loads((root/name).read_text(encoding='utf-8'))

    def load_jsonl(name):
        return [json.loads(line) for line in (root/name).read_text(encoding='utf-8').splitlines() if line.strip()]

    required = ['README.md','rag_chunks.jsonl','rag_readable.md','system_prompt.md',
        'dialogue_policy.json','dialogue_state.example.json','handoff_rules.md','followup_rules.md',
        'commercial.md','commercial_data.json','answers_to_original_questions.md',
        'open_questions.md','open_questions.json','sources.json','input_manifest.json',
        'source_audit.md','answer_review.jsonl','evaluation_cases.jsonl',
        'evaluation_criteria.md','build_stats.json','chunk_aliases.json']
    for name in required:
        require((root/name).is_file(), f'Missing file: {name}')
    if errors:
        print(json.dumps({'status':'failed','errors':errors},ensure_ascii=False,indent=2))
        return 1

    for p in root.rglob('*.json'):
        json.loads(p.read_text(encoding='utf-8'))
    for p in root.rglob('*.jsonl'):
        for n,line in enumerate(p.read_text(encoding='utf-8').splitlines(),1):
            if line.strip(): json.loads(line)
    checks.append('All JSON and JSONL files parse')

    chunks=load_jsonl('rag_chunks.jsonl')
    ids=[c['id'] for c in chunks]
    active=set(ids)
    require(len(ids)==len(active),'Duplicate chunk ID')
    sources=load_json('sources.json')
    source_ids=[s['source_id'] for s in sources]
    require(len(source_ids)==len(set(source_ids)),'Duplicate source ID')
    sourceset=set(source_ids)
    texts, answers=[],[]
    minfields={'id','situation','typical_answer','text','scope','sources','limits','review','retrieval_mode','updated_at'}
    for c in chunks:
        cid=c['id']
        require(minfields<=c.keys(),f'{cid}: missing fields')
        expected=f"Типовая ситуация: {c['situation']}\n\nТипичный ответ: {c['typical_answer']}"
        require(c['text']==expected,f'{cid}: incorrect text or ordering')
        require(c['character_count']==len(c['text']),f'{cid}: incorrect character count')
        require(c['word_count']==len(c['text'].split()),f'{cid}: incorrect word count')
        require(bool(c['sources']),f'{cid}: no sources')
        for s in c['sources']:
            require(s['source_id'] in sourceset,f"{cid}: unknown source {s['source_id']}")
            require(bool(s.get('supports')) and bool(s.get('locator')),f'{cid}: incomplete provenance')
        require(c['retrieval_mode'] in ['semantic','explicit_only'],f'{cid}: invalid retrieval mode')
        require(not re.search(r'\bguest\d{3,}\b',c['text'],re.I),f'{cid}: guest credential marker')
        require(not re.search(r'Bearer\s+[A-Za-z0-9._-]{12,}|sk-[A-Za-z0-9]{20,}',c['text']),f'{cid}: token-like content')
        if re.search(r'\d[\d\s]*(?:₽|рубл|\bUSD\b|\bRUB\b|\$)',c['text'],re.I):
            require(cid=='LF020',f'{cid}: unexpected monetary amount in stable RAG')
        texts.append(' '.join(c['text'].split()))
        answers.append(' '.join(c['typical_answer'].split()))
    require(len(texts)==len(set(texts)),'Exact duplicate text')
    require(len(answers)==len(set(answers)),'Exact duplicate answer')
    require([c['id'] for c in chunks if c['retrieval_mode']=='explicit_only']==['OP010'],'Unexpected event-only chunk set')
    checks += ['Chunk IDs, exact text ordering, sizes and source links are consistent',
               'No exact duplicate texts or answers',
               'No guest ID or common token markers in client text',
               'No product price amounts in stable RAG; legal tax expense limit is explicitly exempt']

    mapping=load_json('chunk_aliases.json')
    for old,new in mapping['aliases'].items():
        require(old not in active and new in active,f'Broken alias {old}->{new}')
    require(not (set(mapping['retired_without_replacement'])&active),'Retired IDs still active')
    reviews=load_jsonl('answer_review.jsonl')
    require(set(r['chunk_id'] for r in reviews)==active,'Answer review coverage mismatch')
    require(len(reviews)==len(chunks),'Duplicate or missing answer review record')

    cases=load_jsonl('evaluation_cases.jsonl')
    require(len({x['case_id'] for x in cases})==len(cases),'Duplicate evaluation case')
    for t in cases:
        require(set(t['expected_chunk_ids'])<=active,f"{t['case_id']}: missing chunk")
        require(t['execution_status']=='not_run_against_bot',f"{t['case_id']}: unsupported runtime-test status")
        require(bool(t['required_behaviour']),f"{t['case_id']}: missing expected behaviour")
    checks.append('Aliases, answer reviews and all unexecuted evaluation-case links resolve')

    qs=load_json('open_questions.json')
    questions=qs['questions']
    require(len({q['id'] for q in questions})==len(questions),'Duplicate open question')
    coverage=set()
    for q in questions:
        require(set(q['affected_chunk_ids'])<=active,f"{q['id']}: affected chunk is missing")
        require(q['verification_status']=='open',f"{q['id']}: draft answer presented as verified")
        require(q['school_answer']=='' and q['user_draft']=='',f"{q['id']}: initial blank template altered")
        coverage.update(q['source_gap_ids'])
    require(coverage==set(qs['coverage']['source_gap_ids']),'Source gap coverage mismatch')
    require(qs['coverage']['question_count']==len(questions),'Question count mismatch')
    checks.append('Open questions cover all original gaps and refer to active chunks')

    commercial=load_json('commercial_data.json')
    for ob in commercial['observations']:
        require(ob['quote_eligible'] is False,f"{ob['observation_id']}: observation permitted as quote")
        require(ob['source_id'] in sourceset,f"{ob['observation_id']}: unknown source")
    require(commercial['runtime_configuration']['allow_observations_in_customer_context'] is False,'Raw observations exposed to customer context')
    if not commercial['offers']:
        require(commercial['runtime_ready_for_price_quotes'] is False,'Empty catalogue claimed ready')
    checks.append('All research price observations remain excluded from customer quotes')

    policy=load_json('dialogue_policy.json')
    require(policy['sales']['nurture'] is False,'Nurture enabled against project decision')
    require(policy['sales']['ready_to_buy_action']=='handoff','Purchase route contradicts project decision')
    require(policy['followup']['max_messages_per_episode']==1,'Follow-up count mismatch')
    require(policy['followup']['silence_timer_enabled'] is False,'Unapproved silence timer enabled')
    require(policy['deployment_status']=='specification_not_deployed','Unsupported deployment claim')
    require(all(x['read_success'] for x in load_json('input_manifest.json')),'Unread input in manifest')
    checks.append('MVP flags preserve Telegram scope, no nurture and configured-event-only follow-up')

    stats=load_json('build_stats.json')
    require(stats['chunks_total']==len(chunks),'Build chunk count mismatch')
    require(stats['test_cases']==len(cases),'Build case count mismatch')
    require(stats['registered_sources']==len(sources),'Build source count mismatch')
    require(stats['characters']['median']==median(c['character_count'] for c in chunks),'Median mismatch')
    for cid in active:
        require(f'### {cid}.' in (root/'rag_readable.md').read_text(),f'{cid}: missing readable mirror')
    warnings += ['No real model, retrieval, Telegram delivery or business conversion has been tested.',
                 'Source claims are dated; this validator does not recheck websites.',
                 'Current price offers, discounts and payment plans still need approved scoped records.']
    result={'status':'passed' if not errors else 'failed','checks':checks,'errors':errors,'limitations':warnings,
            'counts':{'chunks':len(chunks),'semantic_chunks':sum(c['retrieval_mode']=='semantic' for c in chunks),
                      'explicit_event_chunks':sum(c['retrieval_mode']=='explicit_only' for c in chunks),
                      'reviewed_answers':len(reviews),'evaluation_cases_not_run':len(cases),
                      'open_questions':len(questions),'covered_original_gaps':len(coverage),
                      'source_registry_records':len(sources),'price_observations':len(commercial['observations']),
                      'active_price_offers':len(commercial['offers'])}}
    if args.write_results:
        (root/'qa_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 1 if errors else 0


if __name__=='__main__':
    raise SystemExit(main())
