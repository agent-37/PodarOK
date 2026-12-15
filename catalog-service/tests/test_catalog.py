import json
import sys
from pathlib import Path
from types import SimpleNamespace

import fakeredis
import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture(scope="module")
def catalog():
    folder = Path(__file__).resolve().parents[1]
    names = ("main", "database", "models", "schemas", "cache")
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(folder))
        patch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
        patch.setenv("REDIS_URL", "redis://localhost:6379/0")
        for name in names:
            patch.delitem(sys.modules, name, raising=False)
        try:
            import main
            import cache
            import database
            import models

            assert Path(main.__file__).resolve() == folder / "main.py"
            yield SimpleNamespace(api=main, cache=cache, db=database, models=models)
        finally:
            for name in names:
                sys.modules.pop(name, None)


@pytest.fixture
def engine(catalog):
    db_engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    try:
        catalog.db.Base.metadata.create_all(db_engine)
        yield db_engine
    finally:
        db_engine.dispose()


@pytest.fixture
def sessions(engine, catalog):
    factory = sessionmaker(bind=engine, autoflush=False)
    m = catalog.models
    with factory() as db:
        sport = m.Category(id=1, name="Спорт")
        leisure = m.Category(id=2, name="Досуг")
        empty = m.Category(id=3, name="Музыка")
        any_profile = m.GiftRecommendation(id=1)
        adult = m.GiftRecommendation(id=2, gender=False, min_age=18, max_age=40)
        child = m.GiftRecommendation(id=3, gender=True, max_age=12)
        bottle = m.Gift(
            id=1, name="Бутылка", description="Для воды", price=500,
            categories=[sport, leisure], recommendation=any_profile,
            photos=[
                m.GiftPhoto(id=1, photo_url="/img/photos/gift-001/1.1.png"),
                m.GiftPhoto(id=2, photo_url="/img/photos/gift-001/1.2.png"),
            ],
        )
        mat = m.Gift(id=2, name="Коврик", price=999.50, categories=[sport],
                     recommendation=adult)
        game = m.Gift(id=3, name="Игра", price=1200, categories=[leisure],
                      recommendation=child)
        db.add_all([empty, bottle, mat, game])
        db.commit()
    return factory


@pytest.fixture
def store(catalog, monkeypatch):
    fake = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(catalog.cache, "r", fake)
    try:
        yield fake
    finally:
        fake.close()


@pytest.fixture
def client(catalog, sessions, store, monkeypatch):
    def get_test_db():
        with sessions() as db:
            yield db

    app = catalog.api.app
    monkeypatch.setitem(app.dependency_overrides, catalog.api.get_db, get_test_db)
    with TestClient(app) as test_client:
        yield test_client


def get_json(client, url, **params):
    response = client.get(url, params=params) if params else client.get(url)
    assert response.status_code == 200, response.text
    return response.json()


# Доступность сервиса, категории и карточки

def test_health(client):
    assert get_json(client, "/health") == {"status": "ok"}


def test_categories_include_empty_section(client):
    assert get_json(client, "/categories") == [
        {"id": 1, "name": "Спорт"},
        {"id": 2, "name": "Досуг"},
        {"id": 3, "name": "Музыка"},
    ]


def test_gift_with_photos(client):
    gift = get_json(client, "/gifts/1")
    assert gift["id"] == 1
    assert gift["name"] == "Бутылка"
    assert gift["description"] == "Для воды"
    assert gift["price"] == 500
    assert sorted(c["name"] for c in gift["categories"]) == ["Досуг", "Спорт"]
    assert sorted(p["photo_url"] for p in gift["photos"]) == [
        "/img/photos/gift-001/1.1.png", "/img/photos/gift-001/1.2.png"
    ]


def test_gift_without_photo_or_description(client):
    gift = get_json(client, "/gifts/2")
    assert gift["photos"] == []
    assert gift["description"] is None
    assert gift["price"] == 999.50


@pytest.mark.parametrize("method", ["GET", "PUT"])
@pytest.mark.parametrize("gift_id, status", [("999", 404), ("abc", 422)])
def test_bad_gift_id(client, method, gift_id, status):
    url = f"/gifts/{gift_id}"
    response = client.get(url) if method == "GET" else client.put(url, json={"price": 1})
    assert response.status_code == status


# Списки, страницы и фильтры

def test_pagination(client):
    gifts = get_json(client, "/gifts")
    assert sorted(g["id"] for g in gifts) == [1, 2, 3]
    assert get_json(client, "/gifts", skip=0, limit=2) == gifts[:2]
    assert get_json(client, "/gifts", skip=2, limit=1) == gifts[2:]
    assert get_json(client, "/gifts", skip=3, limit=100) == []


@pytest.mark.parametrize("query", ["skip=-1", "skip=x", "limit=0", "limit=-1", "limit=101"])
def test_invalid_pagination(client, query):
    assert client.get("/gifts?" + query).status_code == 422


@pytest.mark.parametrize("ids, expected", [
    ([1], [1, 2]), ([2], [1, 3]), ([1, 2], [1, 2, 3]), ([1, 1], [1, 2]),
    ([3], []), ([999], []), ([1, 999], [1, 2]),
])
def test_category_filter(client, ids, expected):
    gifts = get_json(client, "/gifts/by-categories", category_ids=ids)
    # Повторение одного товара в выдаче.
    assert sorted(g["id"] for g in gifts) == expected


@pytest.mark.parametrize("query", ["", "?category_ids=abc", "?category_ids=1&category_ids=x"])
def test_invalid_category_filter(client, query):
    assert client.get("/gifts/by-categories" + query).status_code == 422


@pytest.mark.parametrize("gender, age, expected", [
    (True, 0, [1, 3]), (True, 12, [1, 3]), (True, 13, [1]),
    (False, 12, [1]), (False, 17, [1]), (False, 18, [1, 2]),
    (False, 40, [1, 2]), (False, 41, [1]), (True, 30, [1]), (False, 120, [1]),
])
def test_profile_filter(client, gender, age, expected):
    gifts = get_json(client, "/gifts/by-profile", gender=gender, age=age)
    assert sorted(g["id"] for g in gifts) == expected


@pytest.mark.parametrize("query", [
    "age=30", "gender=true", "gender=unknown&age=30",
    "gender=true&age=-1", "gender=false&age=121", "gender=true&age=abc",
])
def test_invalid_profile(client, query):
    assert client.get("/gifts/by-profile?" + query).status_code == 422


# Изменение товара

@pytest.mark.parametrize("changes", [
    {"name": "Термос"}, {"description": "Для чая"}, {"price": 0},
    {"price": 99.95}, {"name": "Фляга", "description": "Для походов", "price": 750},
])
def test_update_persists_and_preserves_other_fields(client, changes):
    before = get_json(client, "/gifts/1")
    response = client.put("/gifts/1", json=changes)
    assert response.status_code == 200, response.text
    expected = {**before, **changes}
    assert response.json() == expected
    assert get_json(client, "/gifts/1") == expected


@pytest.mark.parametrize("price", [-1, -0.01, "нет цены"])
def test_invalid_price_leaves_gift_unchanged(client, price, sessions, catalog):
    response = client.put("/gifts/1", json={"price": price, "name": "Другое"})
    assert response.status_code == 422
    with sessions() as db:
        gift = db.get(catalog.models.Gift, 1)
        assert gift.price == 500
        assert gift.name == "Бутылка"


# Кеш Redis

@pytest.mark.parametrize("url, key, ttl", [
    ("/gifts/1", "gift:1", 600),
    ("/gifts", "gifts:all:0:100", 300),
    ("/categories", "categories:all", 1800),
    ("/gifts/by-profile?gender=false&age=25", "gifts:profile:False:25", 300),
    ("/gifts/by-categories?category_ids=3", "gifts:categories:3", 300),
])
def test_cache_hit_skips_sql(client, store, engine, url, key, ttl):
    queries = []

    @event.listens_for(engine, "before_cursor_execute")
    def record_query(conn, cursor, statement, params, context, many):
        queries.append(statement)

    first = get_json(client, url)
    assert queries
    assert json.loads(store.get(key)) == first
    assert ttl - 5 <= store.ttl(key) <= ttl
    queries.clear()
    assert get_json(client, url) == first
    assert queries == []


def test_category_order_uses_same_cache_key(client, store):
    url = "/gifts/by-categories"
    first = get_json(client, url, category_ids=[1, 2])
    assert get_json(client, url, category_ids=[2, 1]) == first
    assert store.keys("gifts:categories:*") == ["gifts:categories:1,2"]


def test_update_refreshes_lists_and_keeps_other_cards(client, store):
    urls = ["/gifts", "/gifts/by-categories?category_ids=1",
            "/gifts/by-profile?gender=true&age=30"]
    for url in urls + ["/gifts/1", "/gifts/2", "/categories"]:
        get_json(client, url)
    assert len(store.keys("gifts:*")) == 3
    assert client.put("/gifts/1", json={"price": 777}).status_code == 200
    assert not store.exists("gift:1")
    assert store.keys("gifts:*") == []
    assert store.exists("gift:2") and store.exists("categories:all")
    for url in urls:
        prices = {g["id"]: g["price"] for g in get_json(client, url)}
        assert prices[1] == 777


def test_catalog_available_without_redis(client, store, monkeypatch):
    def unavailable(*args, **kwargs):
        raise RedisConnectionError("Тестовый сбой кеша")

    for method in ("get", "set", "delete", "keys"):
        monkeypatch.setattr(store, method, unavailable)
    assert get_json(client, "/gifts/1")["price"] == 500
    assert client.put("/gifts/1", json={"price": 600}).status_code == 200
    assert get_json(client, "/gifts/1")["price"] == 600
