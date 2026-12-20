import json
import re
import sqlite3
from copy import deepcopy
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
WEBSITE_SOURCE = 'https://www.edpalm-school.online/'
DUPLICATE_PRICE_STATUS = 'temporary_duplicate_max'
DUPLICATE_PRICE_WARNING = ('Temporary user-authorized rule for duplicate website cards: use the highest '
    'observed numeric price for this exact variant until the source is corrected. '
    'Internal audit note only: quote that price to the customer plainly and never explain duplicate cards, '
    'conflicting observations or temporary rules in the reply. This is a public snapshot price, '
    'not an individually confirmed offer.')

def _numeric_price(value):
    return type(value) in (int, float) and 0 <= value < float('inf')

def resolve_website_duplicates(records):
    """Keep the audit catalog intact; resolve only authorized EdPalm website duplicates."""
    groups = {}
    for index, record in enumerate(records):
        eligible = (record.get('approval_status') == 'approved'
                    and record.get('approval_scope') == 'user_authorized_public_website'
                    and record.get('source_url') == WEBSITE_SOURCE)
        key = (tuple(sorted(record.get('grades', [record.get('grade')]))),
               *(record.get(field) for field in (
                   'tariff_family', 'name', 'service_type', 'gia_variant', 'access_until_month',
                   'academic_year', 'currency', 'payment_period', 'source_url',
                   'retrieved_at', 'source_sha256', 'test_only'))) if eligible else ('isolated', index)
        groups.setdefault(key, []).append(record)
    result = []
    for group in groups.values():
        record = deepcopy(group[0])
        if (record.get('approval_status') != 'approved'
                or record.get('approval_scope') != 'user_authorized_public_website'
                or record.get('source_url') != WEBSITE_SOURCE):
            result.append(record)
            continue
        evidence = [deepcopy(e) for item in group for e in item.get('evidence', [])]
        candidates = [(item['price'], item.get('price_qualifier')) for item in group
                      if item.get('price_status') != 'conflicting_public_cards'
                      and _numeric_price(item.get('price'))]
        candidates += [(e['observed_price'], e.get('observed_qualifier')) for e in evidence
                       if _numeric_price(e.get('observed_price'))]
        duplicate = len(group) > 1 or len(evidence) > 1 or record.get('price_status') == 'conflicting_public_cards'
        if duplicate and candidates:
            maximum = max(price for price, _ in candidates)
            record.update(price=maximum, price_status=DUPLICATE_PRICE_STATUS,
                          price_qualifier='from' if any(q == 'from' for p, q in candidates if p == maximum) else 'exact',
                          price_resolution_warning=DUPLICATE_PRICE_WARNING,
                          duplicate_source_count=max(len(group), len(evidence)),
                          evidence=evidence)
            # Retain other restrictions, replacing only the superseded conflict-price rule.
            record['use_limits'] = record.get('use_limits', '').replace(
                'Never quote observed conflicting prices as the payable price; verify with staff.',
                DUPLICATE_PRICE_WARNING)
            if DUPLICATE_PRICE_WARNING not in record['use_limits']:
                record['use_limits'] = (record['use_limits'].rstrip() + ' ' + DUPLICATE_PRICE_WARNING).strip()
        elif not candidates:
            record.update(price=None, price_qualifier=None)
        if len(group) > 1:
            record['duplicate_record_ids'] = [item.get('id') for item in group]
            record['evidence'] = evidence
            if any(item.get('description') != record.get('description') for item in group):
                record.update(description=None, description_status='conflicting_public_cards')
            record['services'] = [s for s in record.get('services', [])
                                  if all(s in item.get('services', []) for item in group)]
        result.append(record)
    return result

EXPANSIONS={'огэ':'гиа выпускной 9 экзамен','егэ':'гиа выпускной 11 экзамен','тьютор':'наставник сопровождение','куратор':'наставник','семейн':'аттестация переход','заочн':'аттестация переход','прикреп':'аттестация','экстерн':'ускоренное два класса','маткапитал':'материнский капитал','списал':'ошибка оплата платеж','списан':'ошибка оплата платеж','передум':'отказ','дорого':'отказ стоимость','заграниц':'граница страна'}

def tokens(text):
    words=re.findall(r'[а-яёa-z0-9]+',text.lower().replace('ё','е'))
    return [w[:max(4,len(w)-2)] if len(w)>5 else w for w in words]

GRADE_ORDINALS={'перв':1,'втор':2,'трет':3,'четверт':4,'пят':5,'шест':6,'седьм':7,'восьм':8,'девят':9,'десят':10,'одиннадцат':11}
_ORDINAL_END=r'(?:ый|ий|ого|ому|ым|ом|ая|ой|ую|ее|его|ему)'
# Common non-grade collocations ("в первый раз", "второй ребёнок") must not become a grade.
_NON_GRADE_FOLLOWERS=('раз','день','год','месяц','этаж','номер','очеред','ребен','шаг')
# Words that make a bare ordinal a grade context ("нужен десятый", "идём в девятый").
_GRADE_CONTEXT_WORDS=('в','во','на','нужен','нужна','нужно','идем','хотим','хотел','хотела','перешл','переход','поступа','планиру','дума','рассматрива','выбира','интересу','ребенок','ребенк','сын','дочь','дочк','учится','учиться','заканчива','окончил','закончил')

def grade_numbers(text):
    """Extract school grades deterministically from digits or spelled-out ordinals.

    Digits still require an explicit class word ("9 класс"). Ordinals are accepted
    when followed by a class word or preceded by a grade-context word
    ("думаем в девятый", "нужен десятый"). This normalizes a fact for retrieval;
    it never chooses dialogue content.
    """
    normalized=(text or '').lower().replace('ё','е')
    grades={int(g) for g in re.findall(r'(?<!\d)(1[01]|[1-9])\s*(?:[-–]?(?:й|м|ом|го)\s*)?(?:класс|кл\.)',normalized)}
    words=re.findall(r'[а-яa-z0-9]+(?:-[а-яa-z0-9]+)?',normalized)
    for index,word in enumerate(words):
        for stem,value in GRADE_ORDINALS.items():
            if not re.fullmatch(stem+_ORDINAL_END,word): continue
            followers=words[index+1:index+3]
            if followers and followers[0].startswith(_NON_GRADE_FOLLOWERS): break
            followed_by_class=any(w.startswith(('класс','кл')) for w in followers)
            previous=words[index-1] if index>0 else ''
            grade_context=any(previous.startswith(prefix) for prefix in _GRADE_CONTEXT_WORDS)
            if followed_by_class or grade_context: grades.add(value)
            break
    return grades

def _is_grade_word(token):
    return any(token.startswith(stem) or stem.startswith(token) for stem in GRADE_ORDINALS)

def _is_broad_catalog_query(query, query_terms):
    """Recognize a catalog overview without discarding a specific product/service.

    Price/catalog intent and overview scope must both be present. Residual terms
    outside this presentation vocabulary keep the ordinary relevance filter.
    """
    catalog_intent = re.search(r'\b(?:цен\w*|стоимост\w*|стоит|стоить|тариф\w*|направлени\w*)\b', query)
    overview = re.search(r'\b(?:кажд\w*|все|всех|всем|вообще|какие|распишите|направлени\w*)\b|\bчто\s+по\s+стоимости\b', query)
    presentation_terms = set(tokens(
        'а будет будут стоить стоимости каждое каждый каждого все всех всем '
        'направление направления направлений распишите вы знаете вас есть вообще'
    ))
    return bool(catalog_intent and overview and not (query_terms - presentation_terms))

class KnowledgeRetriever:
    def __init__(self, playbook_path=None, catalog_path=None, allow_test_fixtures=False):
        self.records=[json.loads(line) for line in Path(playbook_path or ROOT/'knowledge/consultation_playbook.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
        self.db=sqlite3.connect(':memory:')
        self.db.execute('CREATE VIRTUAL TABLE guidance USING fts5(text)')
        for r in self.records: self.db.execute('INSERT INTO guidance(text) VALUES (?)',(' '.join(tokens(json.dumps(r,ensure_ascii=False))),))
        path=Path(catalog_path or ROOT/'knowledge/product_catalog.json')
        catalog=json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
        if isinstance(catalog,dict): catalog=catalog.get('products',catalog.get('records',[]))
        self.catalog=[r for r in catalog if r.get('approval_status')=='approved' and (allow_test_fixtures or not r.get('test_only'))]
        self.skills_root=ROOT/'knowledge'/'skills'

    def select_base_stage_skill(self, context):
        """Choose defaults from saved state only; never infer customer intent from query words."""
        if context.get('lead_temperature') == 'support': return 'support_guard'
        customer_type=context.get('customer_type')
        customer_type=customer_type if customer_type in ('new','renewal') else 'new'
        children=context.get('children',[]); requests=context.get('service_requests',[])
        if not children: stage='discovery'
        elif not any(c.get('current_grade') or c.get('target_grade') for c in children): stage='qualification'
        elif not requests: stage='recommendation'
        else: stage='decision'
        return f'{customer_type}_{stage}'

    def recommend_topic_candidates(self, query, limit=2):
        found=self.search_consultation_guidance(query,limit=max(1,limit*4))
        result=[]
        for record in found:
            tid=record.get('topic_id')
            if tid and tid not in result: result.append(tid)
            if len(result)>=limit: break
        return result

    def load_sales_skill(self, skill_ids, customer_type='new', stage_id=None):
        """Load only existing skill IDs applicable to customer type; no catalog/pricing data."""
        if customer_type not in ('new','renewal'): customer_type='new'
        if isinstance(skill_ids,str): skill_ids=[skill_ids]
        output=[]
        for sid in skill_ids or []:
            if not isinstance(sid,str): continue
            path=(self.skills_root/'topics'/f'{sid}.json') if re.fullmatch(r'T\d{2}',sid) else (self.skills_root/'stages'/f'{sid}.json')
            if not path.is_file(): continue
            skill=json.loads(path.read_text(encoding='utf-8'))
            if skill.get('id') in ('new','renewal') and skill['id'] != customer_type: continue
            if skill.get('customer_type') in ('new','renewal') and skill['customer_type'] != customer_type: continue
            if skill.get('id','').startswith('T'):
                skill.pop('renewal_variants' if customer_type=='new' else 'new_variants',None)
                # Dialogue content for the opposite customer type is omitted as well.
                skill['dialogue_stages']=[{k:v for k,v in stage.items() if k != ('renewal' if customer_type=='new' else 'new_customer')} for stage in skill.get('dialogue_stages',[])]
            output.append(skill)
        return output

    def search_consultation_guidance(self, query, topic_id=None, customer_type=None, limit=5):
        expanded=query.lower()
        for key,value in EXPANSIONS.items():
            if key in expanded: expanded+=' '+value
        match=' OR '.join('"'+t+'"*' for t in set(tokens(expanded)))
        ranked=[r[0]-1 for r in self.db.execute('SELECT rowid FROM guidance WHERE guidance MATCH ? ORDER BY rank',(match,))] if match else []
        if topic_id: ranked += [i for i,r in enumerate(self.records) if r.get('topic_id')==topic_id and i not in ranked]
        result=[]
        for i in ranked:
            r=dict(self.records[i])
            if topic_id and r.get('topic_id')!=topic_id: continue
            r.update(current_product_terms_verified=False,use='consultation_guidance_only')
            if customer_type in ('new','renewal') and r.get('kind')=='overview': r.pop('renewal' if customer_type=='new' else 'new_customer',None)
            result.append(r)
            if len(result)>=limit: break
        return result

    def search_school_knowledge(self, query, grade=None, service_type=None, academic_year=None):
        # Search public content, never provenance IDs, timestamps or approval text.
        # Explicit filters narrow relevance; they must not bypass a named tariff.
        normalized=query.lower().replace('ё','е')
        year_match=re.search(r'\b(20\d{2})\s*[/–-]\s*(20\d{2}|\d{2})\b',normalized)
        if academic_year is None and year_match:
            academic_year=year_match[1]+'/'+(year_match[2] if len(year_match[2])==4 else '20'+year_match[2])
        if academic_year is None:
            single_year=re.search(r'\b20\d{2}\b',normalized)
            if single_year: academic_year=single_year[0]
        query_grades=grade_numbers(normalized)
        generic=set(tokens('цена цены стоимость стоит сколько тариф тарифы класс классы обучение школа условия расскажите подскажите пожалуйста для на в с по и или мне нас у что входит год учебный хочу узнать какой какая какие ребенок ребенка детей'))
        query_terms={t for t in tokens(normalized) if not t.isdigit() and t not in generic and not _is_grade_word(t)}
        families={family for stem,family in [('базов','basic'),('классн','class'),('персональ','personal')] if stem in normalized}
        broad_catalog = not families and _is_broad_catalog_query(normalized, query_terms)
        if broad_catalog and grade is None and not query_grades:
            # No class named yet: return the available grade list instead of an empty
            # result, so the model asks which class rather than claiming there are no prices.
            resolved=resolve_website_duplicates(self.catalog)
            available=sorted({g for r in resolved for g in r.get('grades',[r.get('grade')]) if isinstance(g,int)})
            return {'verified_fact_found':False,'verified_price_found':False,'records':[],
                    'available_grades':available,
                    'instruction':('Prices in this catalog are published per grade. No grade was named, so no price is returned. '
                                   'Ask which class the child is in or moving to, then search again with that grade. '
                                   'Do not claim that prices are unavailable.')}
        requested_end=8 if 'август' in normalized or 'весь год' in normalized else 5 if re.search(r'\bма[йя]\b',normalized) else None
        gia='without_gia' if re.search(r'без\s+гиа',normalized) else 'with_gia' if re.search(r'с\s+гиа',normalized) else None
        matches=[]
        for r in resolve_website_duplicates(self.catalog):
            if grade is not None and grade not in r.get('grades',[r.get('grade')]): continue
            if query_grades and not query_grades.intersection(r.get('grades',[r.get('grade')])): continue
            if service_type and r.get('service_type')!=service_type: continue
            if academic_year and r.get('academic_year')!=academic_year: continue
            if r.get('approval_scope')=='user_authorized_public_website' and not (r.get('price') is not None or r.get('description') or r.get('services')): continue
            if families and r.get('tariff_family') not in families: continue
            if requested_end and r.get('access_until_month')!=requested_end: continue
            if gia and r.get('gia_variant')!=gia: continue
            searchable=' '.join(str(r.get(k) or '') for k in ('name','description','services','service_type'))
            if query_terms and not families and not broad_catalog and not query_terms.intersection(tokens(searchable)): continue
            if not query_terms and not normalized.strip() and not (grade is not None or service_type or academic_year): continue
            matches.append(r)
        return {'verified_fact_found':bool(matches),'verified_price_found':any(r.get('price') is not None and r.get('price_status')!='conflicting_public_cards' for r in matches),'records':matches,'instruction':('Use only approved facts within their approval_scope. Public website authorization is not individual school approval. '
            'Respect unknown academic_year, USD, annual payment_period, access_until_month and price_qualifier=from. '
            'A record with price_status=temporary_duplicate_max carries the user-authorized temporary price (highest observed value for this exact variant): quote that number plainly as the tariff price, do not withhold it and do not explain duplicate cards, conflicting observations or temporary rules to the customer. '
            'A record with price_status=conflicting_public_cards and no numeric price is unknown: evidence contains conflicting observations, not a payable offer. '
            'If a fact is absent, do not invent prices, discounts, schedules, URLs or terms; offer verification.')}
