"""补充真实 PostgreSQL 事务验收；网关传输用 mock，不连接用户云端。"""
from concurrent.futures import ThreadPoolExecutor
import json
import pytest
from test_cloudbase_sql import pg, rpc, stock  # noqa: F401


def test_concurrent_reversal_restores_only_once(pg):
    home, batch = stock(pg, weight=100, count=None)
    event = rpc(pg, 'change_inventory', {
        'lot_id': batch['lots'][0]['id'], 'event_type': 'consume', 'weight_delta_g': -20,
    }, 'deduct')
    def reverse(key):
        try:
            return rpc(pg, 'reverse_event', {'event_id': event['id']}, key)
        except Exception as error:
            return str(error)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(reverse, ['r1', 'r2', 'r3', 'r4']))
    assert sum(isinstance(r, dict) for r in results) == 1
    assert sum(isinstance(r, str) and 'ALREADY_REVERSED' in r for r in results) == 3
    lot = rpc(pg, 'list_batches', {'household_id': home['id']})[0]['lots'][0]
    assert lot['current_weight_g'] == 100
    assert len(rpc(pg, 'list_events', {'household_id': home['id']})) == 3


def test_failure_after_stock_update_rolls_back_entire_transaction(pg):
    home, batch = stock(pg, weight=100, count=None)
    # source_type 超长在插入事件时才失败；前面的库存 UPDATE 必须一起回滚。
    with pytest.raises(Exception, match='INVALID_INPUT'):
        rpc(pg, 'change_inventory', {
            'lot_id': batch['lots'][0]['id'], 'event_type': 'consume',
            'weight_delta_g': -20, 'source_type': 'x' * 100,
        }, 'rollback-key')
    lot = rpc(pg, 'list_batches', {'household_id': home['id']})[0]['lots'][0]
    assert lot['current_weight_g'] == 100 and lot['version'] == 1
    assert len(rpc(pg, 'list_events', {'household_id': home['id']})) == 1


def test_http_route_through_rpc_complete_loop(pg, monkeypatch):
    import httpx
    import psycopg
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.cloudbase_routes import router
    from app.core import cloudbase_http as cb
    from app.core.config import Settings
    token = 'test-only-placeholder-' + 'x' * 32
    cfg = Settings(_env_file=None, database_backend='cloudbase_http',
                   cloudbase_env_id='test-env-ci', cloudbase_api_key='invalid-test-placeholder',
                   ai_fridge_test_token=token)
    monkeypatch.setattr(cb, 'settings', cfg)
    def gateway(request):
        args = json.loads(request.content)
        try:
            result = rpc(pg, args['p_action'], args['p_payload'], args['p_idempotency_key'])
            return httpx.Response(200, json=result)
        except psycopg.Error as error:
            return httpx.Response(400, json={'code': error.sqlstate, 'message': error.diag.message_primary})
    service = cb.CloudBaseClient(cfg, httpx.MockTransport(gateway))
    app = FastAPI()
    app.add_exception_handler(cb.CloudBaseError, cb.cloudbase_exception_handler)
    app.include_router(router, prefix='/api/v1')
    app.dependency_overrides[cb.get_cloudbase_client] = lambda: service
    try:
        with TestClient(app, headers={'X-AI-Fridge-Test-Token': token}) as client:
            assert client.get('/api/v1/ready').status_code == 200
            home = client.post('/api/v1/households', json={'name': 'HTTP 集成验收'}).json()
            ingredient = client.get('/api/v1/ingredients?q=番茄').json()[0]
            payload = {'household_id': home['id'], 'ingredient_id': ingredient['id'],
                       'purchased_at': '2026-12-02T00:00:00Z', 'initial_weight_g': 750,
                       'initial_count': 5, 'quantity_unit': '个'}
            first = client.post('/api/v1/inventory/batches', json=payload,
                                headers={'Idempotency-Key': 'http-first'}).json()
            second = client.post('/api/v1/inventory/batches', json={**payload, 'initial_weight_g': 450, 'initial_count': 3},
                                 headers={'Idempotency-Key': 'http-second'}).json()
            assert first['id'] != second['id']
            path = '/api/v1/inventory/lots/' + first['lots'][0]['id'] + '/events'
            consumed = client.post(path, json={'event_type': 'consume', 'weight_delta_g': -300, 'count_delta': -2},
                                   headers={'Idempotency-Key': 'http-consume'})
            assert consumed.status_code == 201
            retry = client.post(path, json={'event_type': 'consume', 'weight_delta_g': -300, 'count_delta': -2},
                                headers={'Idempotency-Key': 'http-consume'})
            assert retry.json()['id'] == consumed.json()['id']
            batches = client.get('/api/v1/inventory/batches', params={'household_id': home['id']}).json()
            assert all(b['lots'][0]['current_weight_g'] == 450 for b in batches)
            assert client.post('/api/v1/inventory/events/' + consumed.json()['id'] + '/reverse').status_code == 201
            batches = client.get('/api/v1/inventory/batches', params={'household_id': home['id']}).json()
            by_id = {b['id']: b for b in batches}
            assert by_id[first['id']]['lots'][0]['current_weight_g'] == 750
            assert by_id[second['id']]['lots'][0]['current_weight_g'] == 450
    finally:
        service.close()
