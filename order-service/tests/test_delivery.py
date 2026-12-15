from datetime import date, datetime, timedelta, timezone

import pytest

if __package__:
    from . import test_orders as orders
else:
    import test_orders as orders


service = orders.service
sessions = orders.sessions
catalog = orders.catalog
client = orders.client
delivery = orders.delivery


@pytest.fixture
def delivery_form(service, delivery, monkeypatch):
    # 15 декабря 2026 года, 15:00 по Москве.
    now_msk = datetime(2026, 12, 15, 15, 0, tzinfo=timezone(timedelta(hours=3)))

    class FixedDate(date):
        @classmethod
        def today(cls):
            return now_msk.date()

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return now_msk.replace(tzinfo=None)
            return now_msk.astimezone(tz)

    # Подменяем только часы order-service на время одного теста.
    monkeypatch.setattr(service.api, "date", FixedDate)
    monkeypatch.setattr(service.api, "datetime", FixedDateTime)
    return {
        **delivery,
        "delivery_date": "2026-12-16",
        "from_delivery_time": "10:00:00",
        "to_delivery_time": "12:00:00",
        "recipient_phone_number": "+79000000000",
    }


def check_order(client, data, expected_status):
    item = orders.add(client, count=2)
    response = client.post("/orders", headers=orders.headers(1), json=data)
    assert response.status_code == expected_status, (
        f"Ожидался код {expected_status}, получен {response.status_code}. "
        f"Ответ сервиса: {response.text}"
    )
    if expected_status == 422:
        assert orders.get(client, "/cart") == [item]
        assert orders.get(client, "/orders") == []
        assert orders.get(client, "/notifications") == []
    else:
        order = response.json()
        assert order["delivery_date"] == data["delivery_date"]
        assert orders.get(client, "/cart") == []
        assert orders.get(client, "/orders") == [order]
        notices = orders.get(client, "/notifications")
        assert len(notices) == 1
        assert f"№{order['id']}" in notices[0]["item_value"]


@pytest.mark.parametrize("phone, expected_status", [
    pytest.param("abc", 422, id="letters"),
    pytest.param("", 422, id="empty"),
    pytest.param("   ", 422, id="spaces"),
    pytest.param("+7123", 422, id="too-short"),
    pytest.param("+71234567890123456789", 422, id="too-long"),
    pytest.param("+79000000000", 201, id="valid"),
])
def test_recipient_phone(client, delivery_form, phone, expected_status):
    delivery_form["recipient_phone_number"] = phone
    check_order(client, delivery_form, expected_status)


@pytest.mark.parametrize("day, start, end, expected_status", [
    pytest.param("2026-12-14", "16:00", "18:00", 422, id="yesterday"),
    pytest.param("2026-12-15", "10:00", "12:00", 422, id="today-ended"),
    # Считаем, что при оформлении интервал ещё не должен начаться.
    pytest.param("2026-12-15", "14:00", "16:00", 422, id="today-started"),
    pytest.param("2026-12-15", "16:00", "18:00", 201, id="today-later"),
    pytest.param("2026-12-16", "10:00", "12:00", 201, id="tomorrow"),
    pytest.param("2026-12-16", "10:00", "10:00", 422, id="equal-times"),
])
def test_delivery_window(client, delivery_form, day, start, end, expected_status):
    delivery_form.update(
        delivery_date=day,
        from_delivery_time=start,
        to_delivery_time=end,
    )
    check_order(client, delivery_form, expected_status)
