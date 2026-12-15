import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Integer, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture(scope="module")
def service():
    folder = Path(__file__).resolve().parents[1]
    names = ("main", "database", "models", "schemas")
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(folder))
        patch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
        patch.setenv("CATALOG_URL", "http://catalog.test")
        for name in names:
            patch.delitem(sys.modules, name, raising=False)
        try:
            import database
            import main
            import models

            assert Path(main.__file__).resolve() == folder / "main.py"
            for model in (models.Cart, models.Order, models.GiftOrder, models.Notification):
                column = model.__table__.c.id
                patch.setattr(column, "type", column.type.with_variant(Integer(), "sqlite"))
            yield SimpleNamespace(api=main, db=database, models=models)
        finally:
            for name in names:
                sys.modules.pop(name, None)


@pytest.fixture
def sessions(service, monkeypatch):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    try:
        service.db.Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine, autoflush=False)
        # За commit и rollback отвечает настоящий get_db из order-service
        monkeypatch.setattr(service.db, "SessionLocal", factory)
        yield factory
    finally:
        engine.dispose()


@pytest.fixture
def catalog(service, monkeypatch):
    # Подменяем HTTP-соединение с каталогом. fetch_gift выполняется целиком.
    gifts = {
        1: {"id": 1, "name": "Кружка", "price": 125.25},
        2: {"id": 2, "name": "Игра", "price": 799.90},
    }

    def respond(request):
        assert request.method == "GET"
        assert request.url.host == "catalog.test"
        gift_id = int(request.url.path.rsplit("/", 1)[-1])
        assert request.url.path == f"/gifts/{gift_id}"
        value = gifts.get(gift_id, 404)
        if isinstance(value, Exception):
            raise value
        if isinstance(value, int):
            return httpx.Response(value, json={"detail": "Ошибка каталога"})
        return httpx.Response(200, json=value)

    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        monkeypatch.setattr(service.api.httpx, "get", http.get)
        yield gifts


@pytest.fixture
def client(service, sessions, catalog):
    with TestClient(service.api.app) as test_client:
        yield test_client


@pytest.fixture
def delivery():
    return {
        "delivery_date": (date.today() + timedelta(days=7)).isoformat(),
        "from_delivery_time": "10:00:00",
        "to_delivery_time": "12:00:00",
        "pay_method": "Картой",
        "recipient_name": "Анна",
        "recipient_email": "anna@example.com",
        "recipient_phone_number": "+79000000000",
        "information": "Позвонить перед доставкой",
    }


def headers(user):
    return {"X-User-Id": str(user)}


def get(client, path, user=1):
    response = client.get(path, headers=headers(user))
    assert response.status_code == 200, response.text
    return response.json()


def add(client, gift=1, count=1, user=1):
    body = {"gift_id": gift, "item_count": count}
    response = client.post("/cart", headers=headers(user), json=body)
    assert response.status_code == 201, response.text
    return response.json()


def checkout(client, delivery, user=1):
    response = client.post("/orders", headers=headers(user), json=delivery)
    assert response.status_code == 201, response.text
    return response.json()


# Доступность сервиса и обязательный заголовок пользователя

def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("method, path, body", [
    ("GET", "/cart", None),
    ("POST", "/cart", {"gift_id": 1, "item_count": 1}),
    ("PUT", "/cart/1", {"item_count": 2}),
    ("DELETE", "/cart/1", None),
    ("GET", "/favorites", None),
    ("POST", "/favorites", {"gift_id": 1}),
    ("DELETE", "/favorites/1", None),
    ("GET", "/notifications", None),
    ("GET", "/orders", None),
    ("GET", "/orders/1", None),
    ("POST", "/orders", "delivery"),
])
def test_user_id_required(client, delivery, method, path, body):
    if body == "delivery":
        body = delivery
    response = client.request(method, path, json=body)
    assert response.status_code == 422
    errors = response.json()["detail"]
    assert any(e["loc"][0] == "header" and e["loc"][-1].lower() == "x-user-id"
               for e in errors)


def test_user_id_must_be_integer(client):
    response = client.get("/cart", headers=headers("abc"))
    assert response.status_code == 422


@pytest.mark.parametrize("path", ["/cart", "/favorites", "/orders", "/notifications"])
def test_empty_lists(client, path):
    assert get(client, path) == []


# Корзина

def test_add_and_merge_same_gift(client):
    item = add(client, count=2)
    assert item["id"] > 0
    assert item == {
        "id": item["id"], "gift_id": 1, "gift_name": "Кружка",
        "gift_price": 125.25, "item_count": 2, "total": 250.50,
    }
    merged = add(client, count=3)
    assert merged == {**item, "item_count": 5, "total": 626.25}
    assert get(client, "/cart") == [merged]


def test_distinct_gifts_stay_separate(client):
    first = add(client)
    second = add(client, gift=2)
    assert first["id"] != second["id"]
    assert {row["gift_id"] for row in get(client, "/cart")} == {1, 2}


def test_update_replaces_quantity(client):
    item = add(client, count=2)
    response = client.put(f"/cart/{item['id']}", headers=headers(1), json={"item_count": 3})
    assert response.status_code == 200
    assert response.json() == {**item, "item_count": 3, "total": 375.75}
    assert get(client, "/cart") == [response.json()]


def test_delete_only_one_position(client):
    item = add(client)
    keep = add(client, gift=2)
    path = f"/cart/{item['id']}"
    response = client.delete(path, headers=headers(1))
    assert response.status_code == 204 and response.content == b""
    assert get(client, "/cart") == [keep]
    assert client.delete(path, headers=headers(1)).status_code == 404


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_other_users_cart_is_private(client, method):
    item = add(client)
    assert get(client, "/cart", user=2) == []
    data = {"item_count": 5} if method == "PUT" else None
    response = client.request(method, f"/cart/{item['id']}", headers=headers(2), json=data)
    assert response.status_code == 404
    assert get(client, "/cart") == [item]


@pytest.mark.parametrize("count", [0, -1, 1.5, None, "abc"])
@pytest.mark.parametrize("method", ["POST", "PUT"])
def test_bad_quantity_leaves_cart_unchanged(client, method, count):
    item = add(client)
    path = "/cart" if method == "POST" else f"/cart/{item['id']}"
    data = {"item_count": count}
    if method == "POST":
        data["gift_id"] = 2
    response = client.request(method, path, headers=headers(1), json=data)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "item_count"
    assert get(client, "/cart") == [item]


@pytest.mark.parametrize("body", [{"gift_id": 1}, {"item_count": 2}, {"gift_id": "abc", "item_count": 1}])
def test_invalid_cart_payload(client, body):
    assert client.post("/cart", headers=headers(1), json=body).status_code == 422
    assert get(client, "/cart") == []


@pytest.mark.parametrize("failure, status", [
    (404, 404), (httpx.ConnectError("Нет соединения"), 503),
    (httpx.ReadTimeout("Таймаут"), 503),
], ids=["missing-gift", "connection-error", "timeout"])
def test_catalog_failure_does_not_add_item(client, catalog, failure, status):
    catalog[2] = failure
    response = client.post("/cart", headers=headers(1), json={"gift_id": 2, "item_count": 1})
    assert response.status_code == status
    assert get(client, "/cart") == []


def test_cart_recovers_after_catalog_outage(client, catalog):
    item = add(client, count=2)
    gift = catalog[1]
    catalog[1] = httpx.ConnectError("Нет соединения")
    unavailable = get(client, "/cart")
    assert len(unavailable) == 1
    assert unavailable[0]["id"] == item["id"]
    assert unavailable[0]["item_count"] == 2
    catalog[1] = gift
    assert get(client, "/cart") == [item]


# Избранное

def test_favorites_do_not_duplicate(client):
    for _ in range(2):
        response = client.post("/favorites", headers=headers(1), json={"gift_id": 1})
        assert response.status_code == 201
    assert get(client, "/favorites") == [1]
    assert get(client, "/favorites", user=2) == []


def test_remove_favorite_only_for_current_user(client):
    for user in (1, 2):
        response = client.post("/favorites", headers=headers(user), json={"gift_id": 2})
        assert response.status_code == 201
    response = client.delete("/favorites/2", headers=headers(1))
    assert response.status_code == 204 and response.content == b""
    assert get(client, "/favorites") == []
    assert get(client, "/favorites", user=2) == [2]
    assert client.delete("/favorites/2", headers=headers(1)).status_code == 404


@pytest.mark.parametrize("body", [{}, {"gift_id": "abc"}, {"gift_id": None}])
def test_invalid_favorite(client, body):
    assert client.post("/favorites", headers=headers(1), json=body).status_code == 422
    assert get(client, "/favorites") == []


# Оформление заказа и уведомления

def test_empty_cart_cannot_be_ordered(client, delivery):
    other = add(client, user=2)
    response = client.post("/orders", headers=headers(1), json=delivery)
    assert response.status_code == 400
    assert get(client, "/orders") == []
    assert get(client, "/notifications") == []
    assert get(client, "/cart", user=2) == [other]


def test_checkout_saves_order_items_and_recipient(client, delivery, service, sessions):
    add(client, count=2)
    add(client, gift=2)
    other = add(client, user=2)
    order = checkout(client, delivery)
    assert order["id"] > 0
    assert order["status"] == "Оформлен"
    assert order["order_cost"] == 1050.40
    for field in ("delivery_date", "recipient_name", "pay_method"):
        assert order[field] == delivery[field]
    assert get(client, "/cart") == []
    assert get(client, "/cart", user=2) == [other]
    assert get(client, "/orders") == [order]
    assert get(client, "/orders", user=2) == []

    detail = get(client, f"/orders/{order['id']}")
    assert detail["order_cost"] == order["order_cost"]
    assert sorted(detail["items"], key=lambda row: row["gift_id"]) == [
        {"gift_id": 1, "gift_name": "Кружка", "gift_price": 125.25, "item_count": 2},
        {"gift_id": 2, "gift_name": "Игра", "gift_price": 799.90, "item_count": 1},
    ]
    with sessions() as db:
        saved = db.get(service.models.Order, order["id"])
        assert saved.user_id == 1
        assert saved.order_cost == Decimal("1050.40")
        assert saved.from_delivery_time == time(10)
        assert saved.to_delivery_time == time(12)
        for field in ("recipient_email", "recipient_phone_number", "information"):
            assert getattr(saved, field) == delivery[field]


def test_order_notification_is_sent_only_once(client, delivery):
    add(client)
    order = checkout(client, delivery)
    assert client.post("/orders", headers=headers(1), json=delivery).status_code == 400
    assert get(client, "/orders") == [order]
    notices = get(client, "/notifications")
    assert len(notices) == 1
    notice = notices[0]
    assert f"№{order['id']}" in notice["item_value"]
    assert "125.25" in notice["item_value"]
    assert notice["notification_date"] == datetime.fromisoformat(notice["creation_datetime"]).date().isoformat()
    assert get(client, "/notifications", user=2) == []


def test_notifications_newest_first(client, service, sessions):
    notice = service.models.Notification
    with sessions() as db:
        db.add_all([
            notice(id=1, user_id=1, item_value="Новое", creation_datetime=datetime(2026, 5, 2)),
            notice(id=2, user_id=1, item_value="Старое", creation_datetime=datetime(2026, 5, 1)),
            notice(id=3, user_id=2, item_value="Чужое", creation_datetime=datetime(2026, 5, 3)),
        ])
        db.commit()
    assert [n["item_value"] for n in get(client, "/notifications")] == ["Новое", "Старое"]


def test_order_history_and_items_are_separate(client, delivery):
    add(client)
    first = checkout(client, delivery)
    add(client, gift=2)
    second = checkout(client, delivery)
    assert get(client, "/orders") == [second, first]
    for order, expected in ((first, 1), (second, 2)):
        path = f"/orders/{order['id']}"
        assert [row["gift_id"] for row in get(client, path)["items"]] == [expected]
        assert client.get(path, headers=headers(2)).status_code == 404


@pytest.mark.parametrize("number, status", [("999", 404), ("abc", 422)])
def test_bad_order_id(client, number, status):
    assert client.get(f"/orders/{number}", headers=headers(1)).status_code == status


def test_order_uses_checkout_price_and_keeps_it(client, delivery, catalog):
    add(client, count=3)
    catalog[1]["price"] = 10.10
    order = checkout(client, delivery)
    assert order["order_cost"] == 30.30
    catalog[1].update(name="Другое название", price=500)
    detail = get(client, f"/orders/{order['id']}")
    assert detail["order_cost"] == 30.30
    assert detail["items"][0]["gift_name"] == "Кружка"
    assert detail["items"][0]["gift_price"] == 10.10


def test_optional_information(client, delivery):
    del delivery["information"]
    add(client)
    assert checkout(client, delivery)["order_cost"] == 125.25


@pytest.mark.parametrize("field", [
    "delivery_date", "from_delivery_time", "to_delivery_time", "pay_method",
    "recipient_name", "recipient_email", "recipient_phone_number",
])
def test_required_delivery_fields(client, delivery, field):
    item = add(client)
    del delivery[field]
    response = client.post("/orders", headers=headers(1), json=delivery)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == field
    assert get(client, "/cart") == [item]
    assert get(client, "/orders") == []


@pytest.mark.parametrize("field, value", [
    ("delivery_date", "2026-02-30"), ("from_delivery_time", "25:00"),
    ("to_delivery_time", "12:75"),
])
def test_invalid_date_or_time(client, delivery, field, value):
    item = add(client)
    delivery[field] = value
    response = client.post("/orders", headers=headers(1), json=delivery)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == field
    assert get(client, "/cart") == [item]


@pytest.mark.parametrize("failure, status", [
    (404, 404), (httpx.ConnectError("Нет соединения"), 503),
], ids=["gift-removed", "catalog-offline"])
def test_failed_checkout_rolls_back_and_can_be_retried(
    client, catalog, service, sessions, delivery, failure, status
):
    add(client, count=2)
    add(client, gift=2)
    original = catalog[2]
    catalog[2] = failure
    response = client.post("/orders", headers=headers(1), json=delivery)
    assert response.status_code == status
    m = service.models
    with sessions() as db:
        assert db.query(m.Order).count() == 0
        assert db.query(m.GiftOrder).count() == 0
        assert db.query(m.Notification).count() == 0
        assert sorted((c.gift_id, c.item_count) for c in db.query(m.Cart)) == [(1, 2), (2, 1)]
    catalog[2] = original
    assert checkout(client, delivery)["order_cost"] == 1050.40
    assert len(get(client, "/orders")) == 1
    assert len(get(client, "/notifications")) == 1


# Проверки возможных дефектов

def test_unknown_gift_cannot_be_favorited(client):
    response = client.post("/favorites", headers=headers(1), json={"gift_id": 999})
    assert response.status_code in (400, 404, 422), "В избранное попал несуществующий товар"
    assert get(client, "/favorites") == []


@pytest.mark.parametrize("changes", [
    {"recipient_email": "not-an-email"},
    {"from_delivery_time": "18:00:00", "to_delivery_time": "10:00:00"},
], ids=["invalid-email", "reversed-time"])
def test_reject_invalid_delivery_details(client, delivery, changes):
    item = add(client)
    response = client.post("/orders", headers=headers(1), json={**delivery, **changes})
    assert response.status_code in (400, 422), f"Сервис принял некорректные данные {changes}"
    assert get(client, "/orders") == []
    assert get(client, "/cart") == [item]
    assert get(client, "/notifications") == []
