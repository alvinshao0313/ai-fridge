from datetime import datetime, timezone
from fastapi.testclient import TestClient
from app.core.database import Base, engine
from app.main import app

Base.metadata.create_all(bind=engine)
client = TestClient(app)


def make_batch():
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
