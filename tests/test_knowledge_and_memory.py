import json
from collections import Counter
import pytest
from app.knowledge.retriever import KnowledgeRetriever
from app.storage.sqlite_store import SQLiteStore

def test_playbook_counts():
    r=KnowledgeRetriever()
    assert len(r.records)==316
    assert len({x['topic_id'] for x in r.records})==27
    assert sorted(Counter(x['kind'] for x in r.records).values())==[108,208]

@pytest.mark.parametrize('topic',[f'T{i:02}' for i in range(1,28)])
def test_all_topics_provenance(topic):
    hits=KnowledgeRetriever().search_consultation_guidance('обучение ребёнка',topic_id=topic)
    assert hits and all(h['topic_id']==topic for h in hits)
    for h in hits:
        assert {'id','topic','kind','source_file','source_line'}<=h.keys()
        assert h['current_product_terms_verified'] is False and h['use']=='consultation_guidance_only'

@pytest.mark.parametrize('query',['ОГЭ выпускной','экстернат два класса','маткапитал','деньги списались','тьютор куратор','передумали дорого'])
def test_paraphrases(query): assert KnowledgeRetriever().search_consultation_guidance(query)

def test_catalog_isolation(tmp_path):
    assert not KnowledgeRetriever().search_school_knowledge('несуществующийпродукт')['verified_fact_found']
    path=tmp_path/'catalog.json'
    path.write_text(json.dumps([{'approval_status':'approved','test_only':True,'price':123,'grades':[7],'service_type':'attestation'},{'approval_status':'draft','price':999,'grades':[7]}]))
    assert not KnowledgeRetriever(catalog_path=path).search_school_knowledge('цена',grade=7)['verified_fact_found']
    found=KnowledgeRetriever(catalog_path=path,allow_test_fixtures=True).search_school_knowledge('цена',grade=7)
    assert found['verified_fact_found'] and found['records'][0]['price']==123 and len(found['records'])==1

def test_family_multiple_requests():
    s=SQLiteStore(':memory:')
    s.update_context(1,source_message_id=10,country='Бразилия',children_updates=[{'label':'старший','current_grade':8,'attends_local_school':False},{'label':'средний','current_grade':5,'attends_local_school':None},{'label':'младший','notes':'4 года'}],service_requests_updates=[{'child_label':'старший','service_type':'attestation'},{'child_label':'средний','service_type':'math_help'}])
    s.update_context(1,service_requests_updates=[{'child_label':'старший','service_type':'math_help'},{'child_label':'средний','service_type':'math_help','status':'deferred'}])
    c=s.context(1)
    assert len(c['children'])==3 and len(c['service_requests'])==3
    assert c['children'][0]['attends_local_school'] is False and c['children'][1]['attends_local_school'] is None
    assert c['facts']['country']['source_message_id']==10
    assert sorted(x['status'] for x in c['service_requests'])==['active','active','deferred']
    s.update_context(1,service_requests_updates=[{'child_label':'средний','service_type':'math_help','status':'cancelled'}])
    assert len(s.context(1)['service_requests'])==3
    assert s.context(2)['service_requests']==[]
