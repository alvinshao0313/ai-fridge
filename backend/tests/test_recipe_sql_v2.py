"""真实 PostgreSQL 验证增量迁移与整餐事务；禁止连用户 CloudBase。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime,timezone,timedelta
import json
from pathlib import Path
from uuid import uuid4
import pytest
from test_cloudbase_sql import pg,rpc,stock  # noqa:F401

@pytest.fixture(scope='module')
def v2(pg):
    import psycopg
    sql=(Path(__file__).resolve().parents[1]/'cloudbase/sql/003_recipes_cooking.sql').read_text()
    before=rpc(pg,'probe')['ingredient_count']
    with psycopg.connect(pg,autocommit=True) as conn:
        conn.execute(sql,prepare=False)
        conn.execute(sql,prepare=False)
    assert rpc(pg,'probe')['ingredient_count']==before
    return pg


def rpc2(db,action,payload,key=None):
    import psycopg
    with psycopg.connect(db) as conn:
        conn.execute('SET LOCAL ROLE service_role')
        return conn.execute('SELECT public.ai_fridge_v2(%s,%s::jsonb,%s)',(action,json.dumps(payload),key)).fetchone()[0]


def kitchen(db):
    home,a=stock(db,weight=500,count=5)
    b=rpc(db,'create_batch',dict(household_id=home['id'],ingredient_id=a['ingredient_id'],
          purchased_at='2026-12-02T00:00:00Z',initial_weight_g=300,initial_count=3,quantity_unit='个'),'second')
    return home,a,b


def line(batch,weight=100,count=None,version=1,freshness_version=0):
    result={'lot_id':batch['lots'][0]['id'],'expected_version':version,'expected_freshness_version':freshness_version,'quantity_unit':'个'}
    if weight is not None:result['weight_used_g']=weight
    if count is not None:result['count_used']=count
    return result


def snap(db,home):return rpc2(db,'snapshot',{'household_id':home['id']})
def payload(home,*items):return {'household_id':home['id'],'items':list(items),'note':'真实 PG 测试'}
def quality(home,batch,version=0,**kwargs):
    return dict(household_id=home['id'],lot_id=batch['lots'][0]['id'],expected_version=version,state='use_soon',source='user',**kwargs)


def test_non_destructive_upgrade_repeated(v2):
    home,a,b=kitchen(v2);before=snap(v2,home)
    import psycopg
    with psycopg.connect(v2,autocommit=True) as c:
        c.execute((Path(__file__).resolve().parents[1]/'cloudbase/sql/003_recipes_cooking.sql').read_text(),prepare=False)
    after=snap(v2,home)
    assert after['lots']==before['lots']
    assert len(after['lots'])==2 and after['schema_version']=='recipes_cooking_v2'


def test_freshness_is_persisted_separate_and_idempotent(v2):
    h,a,b=kitchen(v2);p=quality(h,a,reference_until='2030-01-01T00:00:00Z')
    first=rpc2(v2,'set_freshness',p,'fresh-one')
    assert first==rpc2(v2,'set_freshness',p,'fresh-one')
    by={x['id']:x for x in snap(v2,h)['lots']}
    assert by[a['lots'][0]['id']]['freshness']['version']==1
    assert by[b['lots'][0]['id']]['freshness']['version']==0
    assert by[a['lots'][0]['id']]['version']==1
    with pytest.raises(Exception,match='STALE_FRESHNESS'):rpc2(v2,'set_freshness',p,'stale-key')


def test_wrong_household_rejected(v2):
    h,a,_=kitchen(v2);other=rpc(v2,'create_household',{'name':'wrong'})
    with pytest.raises(Exception,match='NOT_FOUND'):rpc2(v2,'set_freshness',quality(other,a),'wrong')
    with pytest.raises(Exception,match='NOT_FOUND'):rpc2(v2,'confirm_cooking',payload(other,line(a)),'wrong-meal')


def test_snapshot_contains_all_linked_ingredients_not_first_100(v2):
    import psycopg
    h,a,_=kitchen(v2)
    # 全部在一个临时事务里；回滚不影响旧测试的 69 种基线。
    with psycopg.connect(v2) as c:
        c.execute('SET LOCAL ROLE service_role')
        for i in range(110):c.execute('INSERT INTO public.ingredients(canonical_name) VALUES(%s)',('临时食材-'+str(uuid4()),))
        out=c.execute('SELECT public.ai_fridge_v2(%s,%s::jsonb,NULL)',('snapshot',json.dumps({'household_id':h['id']}))).fetchone()[0]
        assert len(out['ingredients'])>=179
        c.rollback()


def test_two_items_one_transaction_and_replay(v2):
    h,a,b=kitchen(v2);p=payload(h,line(a,100,1),line(b,50,1))
    response=rpc2(v2,'confirm_cooking',p,'meal')
    assert len(response['items'])==2 and response['status']=='confirmed'
    assert rpc2(v2,'confirm_cooking',p,'meal')==response
    by={l['id']:l for l in snap(v2,h)['lots']}
    assert by[a['lots'][0]['id']]['current_weight_g']==400
    assert by[b['lots'][0]['id']]['current_weight_g']==250
    assert all(l['version']==2 for l in by.values())
    assert len(rpc(v2,'list_events',{'household_id':h['id']}))==4


def test_second_insufficient_rolls_back_everything(v2):
    h,a,b=kitchen(v2);before=snap(v2,h)['lots']
    with pytest.raises(Exception,match='INSUFFICIENT_STOCK'):
        rpc2(v2,'confirm_cooking',payload(h,line(a,100),line(b,999)),'bad-meal')
    assert snap(v2,h)['lots']==before
    assert rpc2(v2,'list_cooking',{'household_id':h['id']})==[]
    assert len(rpc(v2,'list_events',{'household_id':h['id']}))==2

@pytest.mark.parametrize('items_kind,expected',[('duplicate','DUPLICATE_LOT'),('zero','INVALID_INPUT'),('negative','INVALID_INPUT'),('stale','STALE_INVENTORY'),('stale-fresh','STALE_FRESHNESS'),('unit','UNIT_MISMATCH')])
def test_invalid_meal_is_all_or_nothing(v2,items_kind,expected):
    h,a,b=kitchen(v2);p=payload(h,line(a),line(b));before=snap(v2,h)['lots']
    if items_kind=='duplicate':p['items']=[line(a),line(a)]
    elif items_kind=='zero':p['items'][1]['weight_used_g']=0
    elif items_kind=='negative':p['items'][1]['weight_used_g']=-100
    elif items_kind=='stale':p['items'][1]['expected_version']=8
    elif items_kind=='stale-fresh':p['items'][1]['expected_freshness_version']=2
    elif items_kind=='unit':p['items'][1].update(count_used=1,quantity_unit='袋')
    with pytest.raises(Exception,match=expected):rpc2(v2,'confirm_cooking',p,'bad')
    assert snap(v2,h)['lots']==before


def test_untracked_dimension_rejected(v2):
    h,a=stock(v2,weight=None,count=5)
    with pytest.raises(Exception,match='UNTRACKED_MEASUREMENT'):
        rpc2(v2,'confirm_cooking',payload(h,line(a,100)),'unknown')


def test_freshness_safety_gate_and_location_review(v2):
    h,a,_=kitchen(v2);q=quality(h,a);q['state']='do_not_use'
    rpc2(v2,'set_freshness',q,'bad-state')
    with pytest.raises(Exception,match='LOT_NOT_USABLE'):
        rpc2(v2,'confirm_cooking',payload(h,line(a,freshness_version=1)),'bad-meal')
    q.update(state='normal',expected_version=1,reference_until='2000-01-01T00:00:00Z')
    rpc2(v2,'set_freshness',q,'old-date')
    with pytest.raises(Exception,match='LOT_NOT_USABLE'):
        rpc2(v2,'confirm_cooking',payload(h,line(a,freshness_version=2)),'old-meal')
    q.update(expected_version=2,reference_until=None)
    rpc2(v2,'set_freshness',q,'clear-date')
    loc=rpc(v2,'create_location',{'household_id':h['id'],'name':'新抽屉','storage_type':'fridge'})
    import psycopg
    with psycopg.connect(v2) as c:c.execute('UPDATE public.inventory_lots SET storage_location_id=%s WHERE id=%s',(loc['id'],a['lots'][0]['id']))
    assert next(l for l in snap(v2,h)['lots'] if l['id']==a['lots'][0]['id'])['freshness']['storage_changed']
    with pytest.raises(Exception,match='FRESHNESS_REVIEW_REQUIRED'):
        rpc2(v2,'confirm_cooking',payload(h,line(a,freshness_version=3)),'moved-meal')


def test_same_key_conflict_across_v1_and_v2(v2):
    h,a,_=kitchen(v2);p=payload(h,line(a));rpc2(v2,'confirm_cooking',p,'same')
    with pytest.raises(Exception,match='IDEMPOTENCY_CONFLICT'):
        rpc(v2,'change_inventory',{'lot_id':a['lots'][0]['id'],'event_type':'consume','weight_delta_g':-1},'same')
    different=deepcopy(p);different['items'][0]['weight_used_g']=50
    with pytest.raises(Exception,match='IDEMPOTENCY_CONFLICT'):rpc2(v2,'confirm_cooking',different,'same')


def test_reverse_whole_meal_and_cannot_reverse_individual_event(v2):
    h,a,b=kitchen(v2);p=payload(h,line(a,100,1),line(b,50,1));s=rpc2(v2,'confirm_cooking',p,'meal')
    with pytest.raises(Exception,match='COOKING_SESSION_REQUIRED'):
        rpc(v2,'reverse_event',{'event_id':s['items'][0]['event']['id']},'single-undo')
    undo={'household_id':h['id'],'session_id':s['id']}
    r=rpc2(v2,'reverse_cooking',undo,'undo')
    assert r==rpc2(v2,'reverse_cooking',undo,'undo') and r['status']=='reversed'
    assert all(i['reversal_event_id'] for i in r['items'])
    assert all(l['version']==3 for l in snap(v2,h)['lots'])
    assert sum(l['current_weight_g'] for l in snap(v2,h)['lots'])==800
    assert len(rpc(v2,'list_events',{'household_id':h['id']}))==6
    with pytest.raises(Exception,match='ALREADY_REVERSED'):rpc2(v2,'reverse_cooking',undo,'different-undo')


def test_concurrent_meals_do_not_overconsume(v2):
    h,a,b=kitchen(v2);p=payload(h,line(a,400),line(b,250))
    def send(key):
        try:return rpc2(v2,'confirm_cooking',p,key)
        except Exception as error:return str(error)
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(send,['a','b']))
    assert sum(isinstance(r,dict) for r in results)==1
    assert any('STALE_INVENTORY' in r for r in results if isinstance(r,str))
    assert sum(l['current_weight_g'] for l in snap(v2,h)['lots'])==150


def test_concurrent_same_key_and_reverse_key(v2):
    h,a,b=kitchen(v2);p=payload(h,line(a),line(b))
    with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(lambda _:rpc2(v2,'confirm_cooking',p,'meal'),range(4)))
    assert len({r['id'] for r in results})==1
    undo={'household_id':h['id'],'session_id':results[0]['id']}
    with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(lambda _:rpc2(v2,'reverse_cooking',undo,'undo'),range(4)))
    assert len({r['id'] for r in results})==1 and all(l['version']==3 for l in snap(v2,h)['lots'])


def test_all_new_objects_deny_frontend_roles(v2):
    import psycopg
    h,_,_=kitchen(v2)
    for role in ['anon','authenticated']:
        with psycopg.connect(v2,autocommit=True) as c:
            c.execute('SET ROLE '+role)
            with pytest.raises(psycopg.errors.InsufficientPrivilege):c.execute('SELECT public.ai_fridge_kitchen_snapshot(%s)',(h['id'],))
            with pytest.raises(psycopg.errors.InsufficientPrivilege):c.execute('SELECT * FROM public.ai_fridge_lot_freshness')


def test_http_transport_executes_persisted_recommendation_and_atomic_meal(v2,monkeypatch):
    import httpx,psycopg
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.core import cloudbase_http as cb
    from app.core.config import Settings
    from app.recipes.routes import router as recipes
    from app.cooking.routes import router as cooking
    token='temporary-ci-test-'+'x'*40
    cfg=Settings(_env_file=None,database_backend='cloudbase_http',cloudbase_env_id='invalid-test-only',cloudbase_api_key='invalid-test',ai_fridge_test_token=token)
    monkeypatch.setattr(cb,'settings',cfg)
    def transport(req):
        data=json.loads(req.content)
        try:return httpx.Response(200,json=rpc2(v2,data['p_action'],data['p_payload'],data['p_idempotency_key']))
        except psycopg.Error as error:return httpx.Response(409,json={'code':error.sqlstate,'message':error.diag.message_primary})
    client=cb.CloudBaseClient(cfg,httpx.MockTransport(transport))
    app=FastAPI();app.include_router(recipes,prefix='/api/v1');app.include_router(cooking,prefix='/api/v1')
    app.add_exception_handler(cb.CloudBaseError,cb.cloudbase_exception_handler)
    app.dependency_overrides[cb.get_cloudbase_client]=lambda:client
    h,a,b=kitchen(v2)
    try:
        with TestClient(app,headers={'X-AI-Fridge-Test-Token':token}) as c:
            q=quality(h,a);q.pop('lot_id')
            assert c.put('/api/v1/inventory/lots/'+a['lots'][0]['id']+'/freshness',json=q,headers={'Idempotency-Key':'quality'}).status_code==200
            r=c.get('/api/v1/recipes/recommendations',params={'household_id':h['id']})
            assert r.status_code==200 and r.json()['freshness_persisted'] is True
            assert any(x['priority_score']>0 for x in r.json()['items'])
            meal=payload(h,line(a,freshness_version=1),line(b))
            r=c.post('/api/v1/cooking-sessions/confirm',json=meal,headers={'Idempotency-Key':'meal'})
            assert r.status_code==201,r.text
            assert c.post('/api/v1/cooking-sessions/'+r.json()['id']+'/reverse',json={'household_id':h['id']},headers={'Idempotency-Key':'undo'}).status_code==201
    finally:client.close()
