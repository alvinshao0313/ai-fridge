"""仅针对 CI 一次性 PostgreSQL 的事务与权限测试，不使用云端凭证。"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
from uuid import uuid4
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.build_cloudbase_sql import build_sql


@pytest.fixture(scope='module')
def pg():
    url=os.getenv('AI_FRIDGE_SQL_TEST_URL')
    if not url:
        pytest.skip('未指定一次性 PostgreSQL；打包 CI 必须运行本组测试')
    import psycopg
    from psycopg.conninfo import conninfo_to_dict
    info=conninfo_to_dict(url)
    if info.get('host') not in {'localhost','127.0.0.1'} or info.get('dbname')!='ai_fridge_ci':
        pytest.fail('只允许 localhost / ai_fridge_ci 一次性测试数据库')
    with psycopg.connect(url,autocommit=True) as c:
        # 模拟 CloudBase 已存在的角色，只在受上述检查限制的临时 CI 库中创建。
        c.execute("DO $$ BEGIN IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='service_role') THEN CREATE ROLE service_role NOLOGIN BYPASSRLS; END IF; IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='anon') THEN CREATE ROLE anon NOLOGIN; END IF; IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN CREATE ROLE authenticated NOLOGIN; END IF; END $$;")
        c.execute(build_sql(),prepare=False)
        c.execute(build_sql(),prepare=False)
    return url


def rpc(pg,action,payload=None,key=None):
    import psycopg
    with psycopg.connect(pg) as c:
        c.execute('SET LOCAL ROLE service_role')
        return c.execute('SELECT public.ai_fridge_v1(%s,%s::jsonb,%s)',(action,json.dumps(payload or {}),key)).fetchone()[0]


def stock(pg,weight=500,count=5):
    home=rpc(pg,'create_household',{'name':'事务测试-'+str(uuid4())})
    ingredient=rpc(pg,'list_ingredients',{'q':'西红柿'})[0]
    payload={'household_id':home['id'],'ingredient_id':ingredient['id'],'purchased_at':'2026-12-01T00:00:00Z','quantity_unit':'个'}
    if weight is not None: payload['initial_weight_g']=weight
    if count is not None: payload['initial_count']=count
    return home,rpc(pg,'create_batch',payload,'initial-'+str(uuid4()))


def test_seed_and_rpc_readiness(pg):
    result=rpc(pg,'probe')
    assert result['backend']=='cloudbase_http' and result['ingredient_count']==69
    assert rpc(pg,'list_ingredients',{'q':'番茄'})[0]['canonical_name']=='西红柿'


def test_default_household_concurrent_calls(pg):
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda _:rpc(pg,'default_household'),range(4)))
    assert len({r['id'] for r in results})==1


def test_independent_batches_and_atomic_creation(pg):
    home,first=stock(pg)
    payload={'household_id':home['id'],'ingredient_id':first['ingredient_id'],'purchased_at':'2026-12-04T00:00:00Z','initial_weight_g':800}
    second=rpc(pg,'create_batch',payload,'second')
    assert second==rpc(pg,'create_batch',payload,'second') and second['id']!=first['id']
    assert len(rpc(pg,'list_batches',{'household_id':home['id']}))==2
    assert len(rpc(pg,'list_events',{'household_id':home['id']}))==2


def test_consume_reverse_and_precision(pg):
    home,batch=stock(pg,weight=0.3,count=None)
    event=rpc(pg,'change_inventory',{'lot_id':batch['lots'][0]['id'],'event_type':'consume','weight_delta_g':-0.1},'change')
    assert rpc(pg,'list_batches',{'household_id':home['id']})[0]['lots'][0]['current_weight_g']==0.2
    reversal=rpc(pg,'reverse_event',{'event_id':event['id']},'undo')
    assert reversal==rpc(pg,'reverse_event',{'event_id':event['id']},'undo')
    assert rpc(pg,'list_batches',{'household_id':home['id']})[0]['lots'][0]['current_weight_g']==0.3
    with pytest.raises(Exception,match='ALREADY_REVERSED'):
        rpc(pg,'reverse_event',{'event_id':event['id']},'another-undo')


def test_concurrent_over_consumption_rolls_back(pg):
    home,batch=stock(pg,weight=100,count=None)
    def consume(k):
        try:
            return rpc(pg,'change_inventory',{'lot_id':batch['lots'][0]['id'],'event_type':'consume','weight_delta_g':-80},k)
        except Exception as e: return str(e)
    with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(consume,['a','b']))
    assert sum(isinstance(r,dict) for r in results)==1
    assert any(isinstance(r,str) and 'INSUFFICIENT_STOCK' in r for r in results)
    assert rpc(pg,'list_batches',{'household_id':home['id']})[0]['lots'][0]['current_weight_g']==20
    assert len(rpc(pg,'list_events',{'household_id':home['id']}))==2


def test_concurrent_same_key_deducts_only_once(pg):
    home,batch=stock(pg,weight=100,count=None)
    payload={'lot_id':batch['lots'][0]['id'],'event_type':'consume','weight_delta_g':-20}
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda _:rpc(pg,'change_inventory',payload,'one-key'),range(4)))
    assert len({r['id'] for r in results})==1
    assert rpc(pg,'list_batches',{'household_id':home['id']})[0]['lots'][0]['current_weight_g']==80
    with pytest.raises(Exception,match='IDEMPOTENCY_CONFLICT'):
        rpc(pg,'change_inventory',{**payload,'weight_delta_g':-10},'one-key')


def test_conflicting_key_across_operations_is_rejected(pg):
    home,batch=stock(pg)
    rpc(pg,'change_inventory',{'lot_id':batch['lots'][0]['id'],'event_type':'consume','weight_delta_g':-10},'key')
    with pytest.raises(Exception,match='IDEMPOTENCY_CONFLICT'):
        rpc(pg,'create_batch',{'household_id':home['id'],'ingredient_id':batch['ingredient_id'],'purchased_at':'2026-12-02T00:00:00Z','initial_weight_g':100},'key')


def test_invalid_location_rolls_back_all(pg):
    home,batch=stock(pg)
    other=rpc(pg,'create_household',{'name':'其他测试家庭'})
    location=rpc(pg,'create_location',{'household_id':other['id'],'name':'冷藏','storage_type':'fridge'})
    with pytest.raises(Exception,match='LOCATION_MISMATCH'):
        rpc(pg,'create_batch',{'household_id':home['id'],'ingredient_id':batch['ingredient_id'],'initial_weight_g':100,
            'purchased_at':'2026-12-02T00:00:00Z','storage_location_id':location['id']},'bad-location')
    assert len(rpc(pg,'list_batches',{'household_id':home['id']}))==1
    assert len(rpc(pg,'list_events',{'household_id':home['id']}))==1


def test_untracked_dimension_and_unit_mismatch(pg):
    home,batch=stock(pg,weight=None,count=5)
    payload={'lot_id':batch['lots'][0]['id'],'event_type':'consume'}
    with pytest.raises(Exception,match='UNTRACKED_MEASUREMENT'): rpc(pg,'change_inventory',{**payload,'weight_delta_g':-20})
    with pytest.raises(Exception,match='UNIT_MISMATCH'): rpc(pg,'change_inventory',{**payload,'count_delta':-1,'quantity_unit':'g'})
    assert rpc(pg,'list_batches',{'household_id':home['id']})[0]['lots'][0]['current_count']==5


def test_anonymous_and_authenticated_roles_are_denied(pg):
    import psycopg
    for role in ['anon','authenticated']:
        with psycopg.connect(pg,autocommit=True) as c:
            c.execute(f'SET ROLE {role}')
            with pytest.raises(psycopg.errors.InsufficientPrivilege): c.execute("SELECT public.ai_fridge_v1('probe')")
            with pytest.raises(psycopg.errors.InsufficientPrivilege): c.execute('SELECT * FROM public.ingredients')


def test_inventory_event_cannot_be_modified(pg):
    import psycopg
    home,batch=stock(pg)
    event=rpc(pg,'list_events',{'household_id':home['id']})[0]
    with psycopg.connect(pg,autocommit=True) as c:
        with pytest.raises(Exception,match='EVENT_IMMUTABLE'):
            c.execute('UPDATE public.inventory_events SET note=%s WHERE id=%s',('test-update',event['id']))


def test_probe_does_not_write_stock(pg):
    home,batch=stock(pg)
    before=rpc(pg,'list_events',{'household_id':home['id']})
    rpc(pg,'probe')
    assert rpc(pg,'list_events',{'household_id':home['id']})==before
