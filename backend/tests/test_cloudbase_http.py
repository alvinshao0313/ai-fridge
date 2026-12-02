"""HTTP 适配、安全校验与契约测试；所有凭证均为无效测试字符串。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.cloudbase_routes import router
from app.core import cloudbase_http as cb
from app.core.config import Settings

ENV_ID='test-env-abc123'
TOKEN='test-placeholder-' + 'x'*32
KEY='invalid-test-placeholder'


def config():
    return Settings(_env_file=None,database_backend='cloudbase_http',cloudbase_env_id=ENV_ID,
                    cloudbase_api_key=KEY,ai_fridge_test_token=TOKEN)


def test_exact_rpc_url_and_server_auth():
    calls=[]
    def handler(request):
        calls.append(request)
        return httpx.Response(200,json=[{'canonical_name':'西红柿'}])
    service=cb.CloudBaseClient(config(),httpx.MockTransport(handler))
    assert service.rpc('list_ingredients',{'q':'番茄'})[0]['canonical_name']=='西红柿'
    assert str(calls[0].url)==f'https://{ENV_ID}.api.tcloudbasegateway.com/v1/rdb/rest/rpc/ai_fridge_v1'
    assert calls[0].headers['authorization']==f'Bearer {KEY}'
    assert json.loads(calls[0].content)['p_payload']=={'q':'番茄'}
    service.close()


@pytest.mark.parametrize('env',['https://invalid.example','a/b','invalid.example','x?z',''])
def test_reject_untrusted_gateway(env):
    cfg=config(); cfg.cloudbase_env_id=env
    with pytest.raises(cb.CloudBaseError): cb.CloudBaseClient(cfg)


@pytest.mark.parametrize('status,body,expected',[
 (401,{'message':KEY},'CLOUDBASE_AUTH_FAILED'),(403,{'message':KEY},'CLOUDBASE_PERMISSION_DENIED'),
 (404,{'code':'PGRST202'},'DB_SCHEMA_NOT_INITIALIZED'),(400,{'code':'42P01'},'DB_SCHEMA_NOT_INITIALIZED'),
 (409,{'code':'23505'},'DB_CONSTRAINT_CONFLICT'),(409,{'message':'IDEMPOTENCY_CONFLICT'},'IDEMPOTENCY_CONFLICT'),
 (409,{'message':'INSUFFICIENT_STOCK'},'INSUFFICIENT_STOCK'),(429,{},'CLOUDBASE_RATE_LIMITED'),
 (500,{'code':'55P03'},'DB_BUSY'),(500,{'message':KEY},'CLOUDBASE_UPSTREAM_ERROR'),(302,{},'CLOUDBASE_UPSTREAM_ERROR'),
])
def test_upstream_errors_are_sanitized(status,body,expected):
    service=cb.CloudBaseClient(config(),httpx.MockTransport(lambda _:httpx.Response(status,json=body)))
    with pytest.raises(cb.CloudBaseError) as e: service.rpc('probe')
    assert e.value.code==expected
    assert KEY not in str(e.value) and KEY not in e.value.message
    service.close()


def test_no_implicit_retry_on_write_timeout():
    calls=[]
    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout(KEY,request=request)
    service=cb.CloudBaseClient(config(),httpx.MockTransport(handler))
    with pytest.raises(cb.CloudBaseError,match='CLOUDBASE_HTTP_TIMEOUT'):
        service.rpc('create_batch',{},'same-key')
    assert len(calls)==1
    service.close()


def make_client(monkeypatch,handler):
    cfg=config(); monkeypatch.setattr(cb,'settings',cfg)
    service=cb.CloudBaseClient(cfg,httpx.MockTransport(handler))
    app=FastAPI()
    app.add_exception_handler(cb.CloudBaseError,cb.cloudbase_exception_handler)
    app.include_router(router,prefix='/api/v1')
    app.dependency_overrides[cb.get_cloudbase_client]=lambda:service
    return TestClient(app),service,cfg


def test_unauthenticated_request_never_reaches_gateway(monkeypatch):
    calls=[]
    client,service,_=make_client(monkeypatch,lambda r:(calls.append(r) or httpx.Response(200,json={})))
    assert client.get('/api/v1/ingredients').status_code==401 and calls==[]
    service.close()


def test_missing_test_secret_is_fail_closed(monkeypatch):
    client,service,cfg=make_client(monkeypatch,lambda _:httpx.Response(200,json={}))
    cfg.ai_fridge_test_token=None
    assert client.get('/api/v1/ingredients').json()['error']['code']=='TEST_ACCESS_NOT_CONFIGURED'
    service.close()


def test_business_route_preserves_idempotency_key(monkeypatch):
    seen=[]
    client,service,_=make_client(monkeypatch,lambda r:(seen.append(json.loads(r.content)) or httpx.Response(200,json={'id':'new-event'})))
    response=client.post('/api/v1/inventory/lots/11111111-1111-1111-1111-111111111111/events',
      headers={'X-AI-Fridge-Test-Token':TOKEN,'Idempotency-Key':'same-request'},json={'event_type':'consume','weight_delta_g':-100})
    assert response.status_code==201
    assert seen[0]['p_action']=='change_inventory' and seen[0]['p_idempotency_key']=='same-request'
    assert seen[0]['p_payload']['weight_delta_g']==-100 and TOKEN not in json.dumps(seen)
    service.close()


@pytest.mark.parametrize('payload',[
 {'event_type':'consume','weight_delta_g':0},{'event_type':'consume','weight_delta_g':1},
 {'event_type':'purchase','weight_delta_g':1},{'event_type':'move_out','weight_delta_g':-1},
 {'event_type':'adjust','weight_delta_g':0.0001},{'event_type':'adjust','weight_delta_g':1000000000},
])
def test_invalid_stock_change_is_rejected_before_gateway(monkeypatch,payload):
    calls=[]
    client,service,_=make_client(monkeypatch,lambda r:(calls.append(r) or httpx.Response(200,json={})))
    response=client.post('/api/v1/inventory/lots/11111111-1111-1111-1111-111111111111/events',
                        headers={'X-AI-Fridge-Test-Token':TOKEN},json=payload)
    assert response.status_code==422 and not calls
    service.close()


def test_http_mode_never_imports_tcp_engine():
    env={**os.environ,'DATABASE_BACKEND':'cloudbase_http','APP_ENV':'production','DATABASE_URL':'sqlite://'}
    result=subprocess.run([sys.executable,'-c',
        "import sys; from app.main import app; assert 'app.core.database' not in sys.modules; from fastapi.testclient import TestClient; assert TestClient(app).get('/health').status_code==200"],
        cwd=Path(__file__).resolve().parents[1],env=env,capture_output=True,text=True,timeout=20)
    assert result.returncode==0,result.stderr


def test_no_upstream_secrets_in_body_or_stdout(monkeypatch,capsys):
    client,service,_=make_client(monkeypatch,lambda _:httpx.Response(500,json={'message':KEY,'details':TOKEN}))
    response=client.get('/api/v1/ingredients',headers={'X-AI-Fridge-Test-Token':TOKEN})
    text=response.text+capsys.readouterr().out
    assert response.status_code==503 and KEY not in text and TOKEN not in text
    service.close()
