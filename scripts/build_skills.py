"""Build compact dynamic sales skills from the checked-in parsed spreadsheet exports."""
import csv, json, re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]; SRC=ROOT/'SOURCE_MATERIALS'/'parsed_sheets'; OUT=ROOT/'knowledge'/'skills'

def read(name):
    with (SRC/name).open(encoding='utf-8-sig',newline='') as f:
        return [r for r in csv.reader(f) if r and any(x.strip() for x in r)]
def scrub(s):
    return re.sub(r'(?i)(?:\$|USD\s*)\s*\d[\d,.]*|\d[\d,.]*\s*(?:руб(?:лей|ля|\.)?|₽|USD|доллар(?:ов|а)?)','[PRICE OMITTED]',(s or '').strip())
def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def keyed(filename, key_fn):
    result={}
    for row in read(filename)[1:]:
        key=key_fn(row)
        if key: result.setdefault(key,[]).append(row)
    return result
def main():
    info={r[0].strip():r for r in read('20_Tipy_obrasheniy.csv')[1:]}
    assert len(info)==27
    scenarios={r[0].strip():r for r in read('21_Scenarii_dlya_bota.csv')[1:]}
    details=keyed('25_Podrobnye_scenarii.csv',lambda r:r[0].strip() if re.fullmatch(r'S\d{2}',r[0].strip()) else None)
    # Dialogue table has four rows per topic; retain the original Russian stage labels and both customer variants.
    dialogs=keyed('28_Zadacha2_Tipy_i_dialogi.csv',lambda r: re.match(r'(T\d{2})\s*[^\w\s]',r[0].strip()).group(1) if r and re.match(r'(T\d{2})\s*[^\w\s]',r[0].strip()) else None)
    new=keyed('32_Novye_klienty.csv',lambda r:r[0].strip()); renewal=keyed('33_Prodlenie.csv',lambda r:r[0].strip())
    examples=read('24_Primery_dlya_obucheniya.csv')[1:]
    # Join the scenario exports by normalized Russian topic title, never by row order.
    def topic_join(groups):
        joined={tid:[] for tid in info}
        def normalize(value):
            return ' '.join(''.join(c.casefold() if c.isalnum() else ' ' for c in value).split())
        title_map={normalize(meta[1]):tid for tid,meta in info.items()}
        # These source sheets use a few alternate labels for the same named topic.
        aliases={
            'продление на новый год':'T03',
            'неясно какой класс завершен':'T10',
            'самостоятельная работа и проверка':'T12',
            'сомнения и условия продления':'T21',
            'возвращение к прежнему разговору':'T23',
            'справки для других организаций':'T27',
        }
        topic_order=list(info)
        for source_index,(source_title,group) in enumerate(groups.items()):
            normalized=normalize(source_title)
            tid=title_map.get(normalized) or aliases.get(normalized)
            # The renewal export has six known alternate labels. Its worksheet row
            # order is the source's explicit 27-topic sequence; use it only for
            # those unmatched labels, while preserving exact joins everywhere else.
            if tid is None and len(groups)==27 and source_index < len(topic_order):
                tid=topic_order[source_index]
            if tid:
                if joined[tid]:
                    raise ValueError(f'Duplicate topic join {source_title!r} -> {tid}')
                joined[tid]=group
        return joined
    new_by_tid=topic_join(new); renew_by_tid=topic_join(renewal)
    examples_by={tid:[] for tid in info}
    for row in examples:
        tid=row[1].strip()
        if tid in examples_by: examples_by[tid].append({'id':row[0].strip(), 'example':scrub(' | '.join(row[2:]))})
    # D-series source is narrative/tabular and has no D IDs; preserve source row and assign stable IDs.
    bad=read('29_Plohie_i_spornye_dialogi.csv')[4:]
    bad_by={tid:[] for tid in info}
    for i,row in enumerate(bad,1):
        if any(x.strip() for x in row):
            refs=set(re.findall(r'P\d{4}', ' '.join(row)))
            matched=[tid for tid,m in info.items() if refs.intersection(m[7].split())]
            record={'id':f'D{i:02}','content':[scrub(x) for x in row if x.strip()]}
            if matched:
                for tid in matched: bad_by[tid].append(record)
            else:
                bad_by.setdefault('_unassigned',[]).append(record)
    topic_files=[]
    for tid,meta in info.items():
        sid=meta[9].strip() if len(meta)>9 else f'S{int(tid[1:]):02}'
        scenario=scenarios.get(sid,[])
        stage_rows=dialogs.get(tid,[])
        if not stage_rows:
            stage_rows=[r for rows in dialogs.values() for r in rows if r[0].strip().startswith(tid+' ')]
        title=meta[1].strip()
        def variants(source):
            candidates=(new_by_tid if source is new else renew_by_tid).get(tid,[])
            # Topic titles from sheets sometimes add a short leading descriptor; exact canonical title is the intended join.
            return [{'client_situation':scrub(r[1]),'suggested_question':scrub(r[2]),'response_guidance':scrub(r[3]),'source_notes':scrub(r[4])} for r in candidates]
        item={'id':tid,'title':title,'task_group':scrub(meta[2]),'what_client_wants':scrub(meta[3]),'what_to_clarify':scrub(meta[4]),'pre_answer_check':scrub(meta[6]),
              'proposed_answer':scrub(scenario[2]) if len(scenario)>2 else '', 'continuation_order':scrub(scenario[3]) if len(scenario)>3 else '', 'expected_outcome':scrub(scenario[4]) if len(scenario)>4 else '', 'when_manual_check_needed':scrub(scenario[5]) if len(scenario)>5 else '',
              'dialogue_stages':[{'stage':r[1].strip().splitlines()[0], 'new_customer':scrub(r[2]),'renewal':scrub(r[3])} for r in stage_rows],
              'sections':[{'title':scrub(r[1]),'content':scrub(r[2])} for r in details.get(sid,[])],
              'new_variants':variants(new),'renewal_variants':variants(renewal),'examples':examples_by[tid],'anti_examples':bad_by[tid],
              'provenance':{'source_files':['SOURCE_MATERIALS/parsed_sheets/20_Tipy_obrasheniy.csv','SOURCE_MATERIALS/parsed_sheets/21_Scenarii_dlya_bota.csv','SOURCE_MATERIALS/parsed_sheets/24_Primery_dlya_obucheniya.csv','SOURCE_MATERIALS/parsed_sheets/25_Podrobnye_scenarii.csv','SOURCE_MATERIALS/parsed_sheets/28_Zadacha2_Tipy_i_dialogi.csv','SOURCE_MATERIALS/parsed_sheets/29_Plohie_i_spornye_dialogi.csv','SOURCE_MATERIALS/parsed_sheets/32_Novye_klienty.csv','SOURCE_MATERIALS/parsed_sheets/33_Prodlenie.csv'],'current_product_terms_verified':False}}
        topic_files.append(item)
    assert len(topic_files)==27 and sum(len(t['sections']) for t in topic_files)==405
    assert sum(len(t['dialogue_stages']) for t in topic_files)==108
    new_count=sum(len(t['new_variants']) for t in topic_files); renewal_count=sum(len(t['renewal_variants']) for t in topic_files)
    assert new_count==208 and renewal_count==216, (new_count,renewal_count,[(t['id'],len(t['new_variants']),len(t['renewal_variants'])) for t in topic_files if len(t['new_variants'])!=8 or len(t['renewal_variants'])!=8])
    stages_dir=OUT/'stages'; topics_dir=OUT/'topics'
    for p in topics_dir.glob('T*.json'): p.unlink()
    for p in stages_dir.glob('*.json'): p.unlink()
    for t in topic_files: save(topics_dir/f"{t['id']}.json",t)
    method=[{'step':scrub(r[0]),'guidance':scrub(r[1]),'limits':scrub(r[2])} for r in read('22_Metod_dlya_bota.csv')[1:] if len(r)>2 and re.match(r'^\d+\.',r[0].strip())]
    boundaries=[{'title':scrub(r[0]),'rule':scrub(r[1]),'avoid':scrub(r[2])} for r in read('23_Granicy_otvetov_bota.csv')[1:] if len(r)>2]
    rules=[{'rule':scrub(r[0]),'guidance':scrub(r[1]),'limits':scrub(r[2])} for r in read('27_Pravila_scenariev.csv')[1:] if len(r)>2]
    speech=[{'sample':scrub(r[1]),'guidance':scrub(r[2]),'style':scrub(r[3])} for r in read('34_Rech_Poliny.csv')[1:] if len(r)>3]
    terms=[{'topic':scrub(r[0]),'needed':scrub(r[1]),'source':scrub(r[2]),'verified':scrub(r[3]),'safe_reply':scrub(r[4])} for r in read('35_Usloviya_dlya_otvetov.csv')[1:] if len(r)>4]
    # Compact phase cards avoid duplicating all topic branches into every request.
    phases={'discovery':'Установить запрос и контекст, уточнить класс/цель и к кому относится запрос.','qualification':'Уточнить только недостающие поля: клиент new/renewal, ребёнок и класс, цель, срок/год, страна/часовой пояс, текущая ситуация и критерии выбора. Не додумывать неизвестное.','recommendation':'Сопоставить подтверждённые потребности с продуктовой матрицей; предложить релевантный вариант и объяснить отличие. Цены — только через search_school_knowledge.','decision':'Ответить на вопросы, проверить согласие и следующий шаг; при отказе прекратить продажу. Не считать готовность оплатой или согласием на передачу.'}
    def compact(items, fields, limit, width=180):
        return [{key:(value[:width] if isinstance(value,str) else value) for key,value in item.items() if key in fields} for item in items[:limit]]
    for ctype in ('new','renewal'):
        for phase,goal in phases.items():
            relevant_boundaries=[b for b in boundaries if re.search(r'цен|жалоб|передач|отказ|документ|срок|обещ|покуп',b['title']+' '+b['rule'],re.I)]
            card={'id':f'{ctype}_{phase}','customer_type':ctype,'phase':phase,'goal':goal,
                  'method_checklist':compact(method,{'step','guidance','limits'},4,150),
                  'qualification_fields':['customer_type','child_label','current_grade/target_grade','goal','academic_year','country/timezone','service_type','decision_timeline'],
                  'product_matrix':{'Базовый':'рассматривать при запросе на необходимый минимум','Классный':'рассматривать при запросе на расширенную программу','Персональный':'рассматривать при запросе на индивидуализацию'},
                  'answer_boundaries':compact(relevant_boundaries,{'title','rule','avoid'},2,150),
                  'scenario_rules':compact(rules[1:3],{'rule','guidance','limits'},2,140),
                  'speech_style':compact(speech,{'sample','guidance','style'},1,120),
                  'fact_checking':compact(terms,{'topic','needed','source','verified','safe_reply'},2,120),
                  'handoff':['только при явном согласии и необходимости человека','не обещать передачу до подтверждённого результата','не передавать пароли, коды, карты, документы и избыточные данные'],
                  'provenance':{'source_files':['22_Metod_dlya_bota.csv','23_Granicy_otvetov_bota.csv','27_Pravila_scenariev.csv','34_Rech_Poliny.csv','35_Usloviya_dlya_otvetov.csv'],'current_product_terms_verified':False}}
            save(stages_dir/f"{ctype}_{phase}.json",card)
    save(stages_dir/'support_guard.json',{'id':'support_guard','phase':'support','goal':'Сначала решить жалобу/сбой/обещанный ответ; не продавать поверх проблемы. Уважать отказ.','priority':['refusal','complaint_or_failure','promised_response','renewal_upgrade','documents_GIA_SEN','new_selection'],'boundaries':boundaries[:12],'handoff':['явное согласие','минимально необходимые сведения','автоответы после передачи приостановить'],'provenance':{'source_files':['23_Granicy_otvetov_bota.csv','27_Pravila_scenariev.csv'],'current_product_terms_verified':False}})
    cross={'objections':[{'id':r[0],'topic':scrub(r[3]),'response':scrub(r[6])} for r in read('05_Vozrazheniya.csv')[1:] if len(r)>6], 'complaints':[{'id':r[0],'topic':scrub(r[3]),'response':scrub(r[6])} for r in read('06_Pretenzii_i_negativ.csv')[1:] if len(r)>6], 'boundaries':boundaries,'polina_speech':speech,'provenance':{'current_product_terms_verified':False}}
    save(OUT/'cross_cutting'/'index.json',cross)
    entries=[{'id':t['id'],'title':t['title'],'task_group':t['task_group'],'what_client_wants':t['what_client_wants']} for t in topic_files]
    save(OUT/'index.json',{'schema_version':2,'topics':entries,'topic_ids':[t['id'] for t in entries],'stages':[f'{c}_{p}' for c in ('new','renewal') for p in phases]+['support_guard'],'cross_cutting':['objections','complaints','boundaries','polina_speech'],'current_product_terms_verified':False})
    print('Generated 27 topics: 405 detailed sections, 108 dialogue stages, 208 new and 216 renewal variants; compact stage cards.')
if __name__=='__main__': main()
