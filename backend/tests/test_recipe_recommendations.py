"""不连接真实 CloudBase：覆盖推荐规则、鉴权、数据隔离与只读约束。"""
from copy import deepcopy
from datetime import date
from uuid import UUID
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from app.recipes.engine import recommend, freshness, catalogue
from app.recipes.routes import router, RecommendationRequest
from app.core.cloudbase_http import settings, get_cloudbase_client, CloudBaseError, cloudbase_exception_handler
TODAY=date(2026,12,2)
HOME='a24a1127-b5ba-4cdf-8506-1c92e1c0c8a2'
A='ebde0fd6-946e-4dd0-ad58-d6fc9803d041'
B='273978a4-ec18-460f-87a7-e44e3b791384'
EGG='00000000-0000-4000-8000-000000000001'
SECRET='private-test-only-'+'x'*40


def lot(name,weight=500,count=None,id=A,**kw):
    return dict(id=id,batch_id='batch-'+id,ingredient_name=name,purchased_at='2026-12-01T10:00:00+08:00',current_weight_g=weight,current_count=count,quantity_unit='个',storage_path='厨房冰箱 / 冷藏 / 第一层',**kw)


def rec(lots,**kw):
    return recommend(lots,today=TODAY,limit=50,**kw)


def pick(output,rid):
    return next(x for x in output['items'] if x['id']==rid)


def test_catalogue_original_count_and_unique_ids():
    rows=catalogue()['recipes'];assert len(rows)==24;assert len({r['id'] for r in rows})==24
    assert all(r['steps'] and len({x['name'] for x in r['primary_ingredients']})==len(r['primary_ingredients']) for r in rows)


def test_read_only_and_current_not_initial():
    lots=[lot('西红柿',20,initial_weight_g=900),lot('鸡蛋',None,2,id=EGG)];old=deepcopy(lots)
    r=pick(rec(lots),'tomato-eggs');assert r['fit']=='missing';assert r['requirements'][0]['shortage_amount']==280
    assert lots==old


def test_enough_main_not_assuming_pantry():
    r=pick(rec([lot('西红柿'),lot('鸡蛋',None,2,id=EGG)]),'tomato-eggs')
    assert r['fit']=='ready_main';assert all(x['status']=='not_recorded' for x in r['pantry_check'])


def test_unknown_weight_not_converted_from_count_or_density():
    r=pick(rec([lot('西红柿',None,5,density_g_per_unit=150),lot('鸡蛋',None,2,id=EGG)]),'tomato-eggs')
    assert r['fit']=='confirm_quantity';assert r['requirements'][0]['shortage_amount'] is None
    assert not r['requirements'][0]['allocations']


def test_count_units_must_match():
    egg=lot('鸡蛋',500,1,id=EGG);egg['quantity_unit']='盒'
    assert pick(rec([lot('西红柿'),egg]),'tomato-eggs')['fit']=='confirm_quantity'


def test_zero_stock_is_not_unknown():
    assert not rec([lot('西红柿',0,0)])['items']


def test_old_and_new_lots_not_merged():
    old=lot('西红柿',100,id=A,freshness={'state':'use_soon'})
    new=lot('西红柿',300,id=B,purchased_at_override='unused')
    r=pick(rec([old,new,lot('鸡蛋',None,2,id=EGG)]),'tomato-eggs')
    allocations=r['requirements'][0]['allocations'];assert [x['lot_id'] for x in allocations]==[A,B]
    assert [x['amount'] for x in allocations]==[100,200]


def test_selected_all_and_any():
    lots=[lot('西红柿'),lot('鸡蛋',None,2,id=EGG),lot('菠菜',300,id=B)]
    assert not rec(lots,mode='selected',selected_lot_ids=[A,B],selection_match='all')['items']
    assert rec(lots,mode='selected',selected_lot_ids=[A,B],selection_match='any')['items']


def test_selected_batch_is_prioritized_over_same_food_other_batch():
    out=rec([lot('西红柿',500,id=A),lot('西红柿',500,id=B),lot('鸡蛋',None,2,id=EGG)],mode='selected',selected_lot_ids=[B])
    assert pick(out,'tomato-eggs')['requirements'][0]['allocations'][0]['lot_id']==B


def test_selected_unknown_id_rejected():
    with pytest.raises(ValueError): rec([lot('西红柿')],mode='selected',selected_lot_ids=['not-in-household'])


def test_empty_selection_not_silently_auto():
    out=rec([lot('西红柿')],mode='selected');assert not out['items'];assert out['warnings']


def test_dated_priority_over_older_unknown():
    older=lot('西红柿',500,id=A);older['purchased_at']='2026-11-01T00:00:00Z'
    newer=lot('西红柿',500,id=B,freshness={'use_by':'2026-12-02'})
    r=pick(rec([older,newer,lot('鸡蛋',None,2,id=EGG)]),'tomato-eggs')
    assert r['requirements'][0]['allocations'][0]['lot_id']==B


@pytest.mark.parametrize('quality',[{'state':'do_not_use'},{'use_by':'2026-12-01'},{'state':'use_soon','use_by':'2026-12-01'}])
def test_excluded_cannot_be_recommended_even_if_selected(quality):
    lots=[lot('西红柿',500,freshness=quality),lot('鸡蛋',None,2,id=EGG)]
    output=rec(lots,mode='selected',selected_lot_ids=[A]);assert not output['items'];assert output['excluded_lots'][0]['lot_id']==A


def test_unsupported_similar_ingredient_not_substituted():
    output=rec([lot('小番茄'),lot('鸡蛋',None,2,id=EGG)])
    assert not any(x['lot_id']==A for r in output['items'] for q in r['requirements'] for x in q['allocations'])


def test_only_available_rejects_unknown_and_shortage():
    output=rec([lot('西红柿',None,5),lot('鸡蛋',None,1,id=EGG)],only_available=True)
    assert not output['items']


def test_serving_scaling():
    r=pick(rec([lot('西红柿'),lot('鸡蛋',None,6,id=EGG)],servings=4),'tomato-eggs')
    assert r['requirements'][0]['required_amount']==600;assert r['requirements'][1]['required_amount']==4


def test_new_purchase_does_not_refresh_old_quality():
    a=lot('西红柿',100,freshness={'use_by':'2026-12-01'});b=lot('西红柿',500,id=B)
    out=rec([a,b,lot('鸡蛋',None,2,id=EGG)])
    assert out['excluded_lots'][0]['lot_id']==A
    assert pick(out,'tomato-eggs')['requirements'][0]['allocations'][0]['lot_id']==B


def test_explicit_exclusion_and_missing_source():
    out=rec([lot('西红柿'),lot('鸡蛋',None,2,id=EGG)],exclude_names=['鸡蛋'])
    assert not any('鸡蛋' in [r['name'] for r in x['requirements']] for x in out['items'])
    assert '未虚构保鲜天数' in out['warnings'][0]


class FakeCloud:
    def __init__(self): self.calls=[]
    def rpc(self,action,payload):
        self.calls.append((action,deepcopy(payload)))
        if action=='list_ingredients': return [{'id':'i1','canonical_name':'西红柿'},{'id':'i2','canonical_name':'鸡蛋'}]
        if action=='list_batches': return [dict(id='b1',household_id=HOME,ingredient_id='i1',purchased_at='2026-12-01',lots=[{'id':A,'current_weight_g':750,'current_count':5,'quantity_unit':'个'}]),dict(id='b2',household_id=HOME,ingredient_id='i2',purchased_at='2026-12-01',lots=[{'id':EGG,'current_weight_g':None,'current_count':5,'quantity_unit':'个'}])]
        raise AssertionError('不得调用写入RPC: '+action)
    def rpc_v2(self,action,payload):
        assert action=='snapshot'
        self.calls.append((action,deepcopy(payload)))
        return {'household_id':HOME,'schema_version':'recipes_cooking_v2','as_of':'2026-12-02T12:00:00+08:00',
          'ingredients':[{'id':'i1','canonical_name':'西红柿'},{'id':'i2','canonical_name':'鸡蛋'}],
          'lots':[{'id':A,'batch_id':'b1','household_id':HOME,'ingredient_id':'i1','ingredient_name':'西红柿','current_weight_g':750,'current_count':5,'quantity_unit':'个','purchased_at':'2026-12-01'},
                  {'id':EGG,'batch_id':'b2','household_id':HOME,'ingredient_id':'i2','ingredient_name':'鸡蛋','current_count':5,'quantity_unit':'个','purchased_at':'2026-12-01'}]}



@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(settings,'ai_fridge_test_token',SecretStr(SECRET))
    fake=FakeCloud();app=FastAPI();app.include_router(router,prefix='/api/v1')
    app.add_exception_handler(CloudBaseError,cloudbase_exception_handler)
    app.dependency_overrides[get_cloudbase_client]=lambda:fake
    with TestClient(app) as c: yield c,fake


def test_api_rejects_anonymous(api):
    c,f=api;r=c.get('/api/v1/recipes/recommendations',params={'household_id':HOME});assert r.status_code==401;assert not f.calls


def test_api_get_reads_one_persisted_snapshot_only(api):
    c,f=api;r=c.get('/api/v1/recipes/recommendations',params={'household_id':HOME},headers={'X-AI-Fridge-Test-Token':SECRET})
    assert r.status_code==200;assert r.json()['read_only'];assert r.json()['freshness_persisted'] is True
    assert len(f.calls)==1;assert f.calls[0][1]['household_id']==HOME
    assert SECRET not in r.text


def test_api_post_rejects_request_hints_instead_of_overriding_saved_state(api):
    c,f=api;h={'X-AI-Fridge-Test-Token':SECRET}
    r=c.post('/api/v1/recipes/recommendations',headers=h,json={'household_id':HOME,'mode':'selected','selected_lot_ids':[A],'freshness_hints':[{'lot_id':A,'state':'use_soon'}]})
    assert r.status_code==422;assert not f.calls  # 新版必须通过版本化保存接口写参考，不接受请求覆盖。


def test_api_post_disallows_forged_stock(api):
    c,f=api;r=c.post('/api/v1/recipes/recommendations',headers={'X-AI-Fridge-Test-Token':SECRET},json={'household_id':HOME,'lots':[{'id':A,'current_weight_g':99999}]})
    assert r.status_code==422;assert not f.calls


def test_api_cross_household_hint_rejected(api):
    c,f=api;r=c.post('/api/v1/recipes/recommendations',headers={'X-AI-Fridge-Test-Token':SECRET},json={'household_id':HOME,'freshness_hints':[{'lot_id':B,'state':'normal'}]})
    assert r.status_code==422


def test_api_invalid_date_and_duplicate_hints(api):
    c,f=api;h={'X-AI-Fridge-Test-Token':SECRET}
    for hints in [[{'lot_id':A,'use_by':'2026-02-30'}],[{'lot_id':A},{'lot_id':A}]]:
        r=c.post('/api/v1/recipes/recommendations',headers=h,json={'household_id':HOME,'freshness_hints':hints});assert r.status_code==422


def test_api_detail_not_network_and_not_inventory_write(api):
    c,f=api;r=c.get('/api/v1/recipes/tomato-eggs',headers={'X-AI-Fridge-Test-Token':SECRET})
    assert r.status_code==200;assert r.json()['steps'];assert not f.calls


def test_egg_unit_synonym_only():
    egg=lot('鸡蛋',None,2,id=EGG);egg['quantity_unit']='枚'
    assert pick(rec([lot('西红柿'),egg]),'tomato-eggs')['fit']=='ready_main'
