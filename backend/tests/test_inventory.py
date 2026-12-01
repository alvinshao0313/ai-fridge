"""库存 API 回归测试：重点验证批次隔离、计量维度和事件可追溯性。"""
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from app.core.database import Base, engine
from app.main import app
from app.models import IngredientAlias, Ingredient

Base.metadata.create_all(bind=engine)
client = TestClient(app)


def make_batch():
    """创建独立测试家庭、食材及一批初始库存。"""
    household = client.post("/api/v1/households", json={"name": "Test home"}).json()
    ingredient = client.post("/api/v1/ingredients", json={
        "canonical_name": f"tomato-{datetime.now(timezone.utc).timestamp()}",
        "category": "vegetable", "default_unit": "g", "countable": True,
    }).json()
    batch = client.post("/api/v1/inventory/batches", json={
        "household_id": household["id"], "ingredient_id": ingredient["id"],
        "purchased_at": datetime.now(timezone.utc).isoformat(),
        "initial_weight_g": 500, "initial_count": 5, "quantity_unit": "piece",
    }).json()
    return household, ingredient, batch


def test_batches_are_independent():
    household, ingredient, first = make_batch()
    second = client.post("/api/v1/inventory/batches", json={
        "household_id": household["id"], "ingredient_id": ingredient["id"],
        "purchased_at": datetime.now(timezone.utc).isoformat(),
        "initial_weight_g": 800, "initial_count": 8, "quantity_unit": "piece",
    }).json()
    assert first["id"] != second["id"]
    batches = client.get(f"/api/v1/inventory/batches?household_id={household['id']}&ingredient_id={ingredient['id']}").json()
    assert len(batches) == 2


def test_consume_and_reverse():
    _, _, batch = make_batch()
    lot_id = batch["lots"][0]["id"]
    event = client.post(f"/api/v1/inventory/lots/{lot_id}/events", json={
        "event_type": "consume", "weight_delta_g": -200, "count_delta": -2,
    }).json()
    assert event["event_type"] == "consume"
    reversed_event = client.post(f"/api/v1/inventory/events/{event['id']}/reverse")
    assert reversed_event.status_code == 201
    assert reversed_event.json()["event_type"] == "reverse"


def test_reject_over_consumption():
    _, _, batch = make_batch()
    response = client.post(f"/api/v1/inventory/lots/{batch['lots'][0]['id']}/events", json={
        "event_type": "consume", "weight_delta_g": -999,
    })
    assert response.status_code == 409


def test_idempotency_key():
    _, _, batch = make_batch()
    lot_id = batch["lots"][0]["id"]
    headers = {"Idempotency-Key": f"same-request-key-{datetime.now(timezone.utc).timestamp()}"}
    payload = {"event_type": "consume", "weight_delta_g": -100}
    first = client.post(f"/api/v1/inventory/lots/{lot_id}/events", json=payload, headers=headers)
    second = client.post(f"/api/v1/inventory/lots/{lot_id}/events", json=payload, headers=headers)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]


def test_count_and_weight_are_updated_independently():
    """重量与数量分别扣减，不依赖平均单件重量自动换算。"""
    _, _, batch = make_batch()
    lot_id = batch["lots"][0]["id"]
    response = client.post(f"/api/v1/inventory/lots/{lot_id}/events", json={
        "event_type": "consume", "weight_delta_g": -120,
    })
    assert response.status_code == 201
    inventory = client.get(
        f"/api/v1/inventory/batches?household_id={batch['household_id']}"
    ).json()
    lot = inventory[0]["lots"][0]
    assert float(lot["current_weight_g"]) == 380
    assert float(lot["current_count"]) == 5


def test_zero_delta_is_rejected():
    """至少一个计量维度必须发生非零变化。"""
    _, _, batch = make_batch()
    lot_id = batch["lots"][0]["id"]
    response = client.post(f"/api/v1/inventory/lots/{lot_id}/events", json={
        "event_type": "adjust", "weight_delta_g": 0,
    })
    assert response.status_code == 422


def test_event_cannot_be_reversed_twice():
    """同一条库存事件只能冲正一次。"""
    _, _, batch = make_batch()
    lot_id = batch["lots"][0]["id"]
    event = client.post(f"/api/v1/inventory/lots/{lot_id}/events", json={
        "event_type": "consume", "weight_delta_g": -50,
    }).json()
    first = client.post(f"/api/v1/inventory/events/{event['id']}/reverse")
    second = client.post(f"/api/v1/inventory/events/{event['id']}/reverse")
    assert first.status_code == 201
    assert second.status_code == 409


def test_default_household_is_created_once():
    """单人开发模式重复请求默认家庭时返回同一个家庭。"""
    first = client.get("/api/v1/households/default")
    second = client.get("/api/v1/households/default")
    assert first.status_code == 200
    assert first.json()["id"] == second.json()["id"]


def test_ingredient_search_matches_alias():
    """按别名搜索时返回对应的标准食材，而不是重复创建别名食材。"""
    household, ingredient, _ = make_batch()
    from app.core.database import SessionLocal
    with SessionLocal() as db:
        db.add(IngredientAlias(
            ingredient_id=ingredient["id"],
            alias="测试番茄别名",
            source="test",
        ))
        db.commit()
    response = client.get("/api/v1/ingredients?q=测试番茄别名")
    assert response.status_code == 200
    assert any(item["id"] == ingredient["id"] for item in response.json())
