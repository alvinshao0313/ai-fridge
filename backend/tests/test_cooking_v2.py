"""新鲜度与烹饪 HTTP 契约；使用假上游，不访问用户数据库。"""
from copy import deepcopy
import json
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from app.cooking.routes import router
from app.core.cloudbase_http import settings,get_cloudbase_client,CloudBaseError,cloudbase_exception_handler,CloudBaseClient
from test_cloudbase_http import config
from test_recipe_recommendations import HOME,A,B,SECRET

class Fake:
    def __init__(self): self.calls=[]
    def rpc_v2(self,action,payload,key=None):
        self.calls.append((action,deepcopy(payload),key));return {'id':'result','status':'ok'}

@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(settings,'ai_fridge_test_token',SecretStr(SECRET))
    app=FastAPI();app.include_router(router,prefix='/api/v1')
    app.add_exception_handler(CloudBaseError,cloudbase_exception_handler)
    fake=Fake();app.dependency_overrides[get_cloudbase_client]=lambda:fake
    with TestClient(app) as c:yield c,fake

H={'X-AI-Fridge-Test-Token':SECRET,'Idempotency-Key':'meal-test-one'}
def item(lot_id=A,**kw):
    return dict(lot_id=lot_id,expected_version=1,expected_freshness_version=0,weight_used_g=100,**kw)
def body(items=None):return {'household_id':HOME,'items':items if items is not None else [item()]}

def test_freshness_requires_timezone_version_and_key(api):
    c,f=api;url=f'/api/v1/inventory/lots/{A}/freshness'
    base={'household_id':HOME,'state':'use_soon','expected_version':0}
    assert c.put(url,json=base).status_code==401
    assert c.put(url,headers={'X-AI-Fridge-Test-Token':SECRET},json=base).status_code==422
    assert c.put(url,headers=H,json={**base,'reference_until':'2026-12-04T10:00:00'}).status_code==422
    assert not f.calls
    assert c.put(url,headers=H,json={**base,'reference_until':'2026-12-04T10:00:00+08:00'}).status_code==200
    assert f.calls[0][0]=='set_freshness' and f.calls[0][2]=='meal-test-one'

@pytest.mark.parametrize('items',[[],[item(),item()],[dict(lot_id=A,expected_version=1,expected_freshness_version=0)],
  [dict(lot_id=A,expected_version=1,expected_freshness_version=0,count_used=2)],
  [dict(lot_id=A,expected_version=1,expected_freshness_version=0,weight_used_g=-1)],
  [dict(lot_id=A,expected_version=1,expected_freshness_version=0,weight_used_g=.0001)]])
def test_invalid_meal_never_sent(api,items):
    c,f=api;assert c.post('/api/v1/cooking-sessions/confirm',headers=H,json=body(items)).status_code==422;assert not f.calls

def test_two_items_sent_once_and_sorted(api):
    c,f=api;r=c.post('/api/v1/cooking-sessions/confirm',headers=H,json=body([item(B),item(A)]))
    assert r.status_code==201 and len(f.calls)==1
    assert [l['lot_id'] for l in f.calls[0][1]['items']]==sorted([A,B])
    assert SECRET not in json.dumps(f.calls)

def test_reverse_uses_separate_action(api):
    c,f=api;r=c.post(f'/api/v1/cooking-sessions/{A}/reverse',headers=H,json={'household_id':HOME})
    assert r.status_code==201 and f.calls[0][0]=='reverse_cooking'

def test_snapshot_is_single_read_without_idempotency_header(api):
    c,f=api;r=c.get('/api/v1/inventory/snapshot',params={'household_id':HOME},headers={'X-AI-Fridge-Test-Token':SECRET})
    assert r.status_code==200 and f.calls==[('snapshot',{'household_id':HOME},None)]

def test_v2_client_uses_fixed_rpc_path():
    import httpx
    calls=[]
    client=CloudBaseClient(config(),httpx.MockTransport(lambda r:(calls.append(r) or httpx.Response(200,json={}))))
    try:
        client.rpc_v2('snapshot',{'household_id':HOME})
        assert calls[0].url.path.endswith('/rpc/ai_fridge_v2')
    finally:client.close()

@pytest.mark.parametrize('code',['STALE_INVENTORY','STALE_FRESHNESS','LOT_NOT_USABLE','COOKING_SESSION_REQUIRED'])
def test_new_business_errors_are_safe(code):
    import httpx
    client=CloudBaseClient(config(),httpx.MockTransport(lambda r:httpx.Response(409,json={'message':code,'details':'do-not-expose'})))
    try:
        with pytest.raises(CloudBaseError) as e:client.rpc_v2('confirm_cooking',{},'key')
        assert e.value.code==code and e.value.status_code==409 and 'do-not-expose' not in e.value.message
    finally:client.close()
