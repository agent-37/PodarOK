from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Integer, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture(scope="module")
def service():
    folder = Path(__file__).resolve().parents[1]
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(folder))
        patch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
        import main

        if Path(main.__file__).resolve() != folder / "main.py":
            pytest.fail("Запусти тесты user-service отдельно от других сервисов.")
        yield main


@pytest.fixture
def sessions(service, monkeypatch):
    # TestClient и тест используют одну временную БД в разных потоках.
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    try:
        # В SQLite автоматическая выдача id работает с INTEGER PRIMARY KEY.
        column = service.User.__table__.c.id
        monkeypatch.setattr(column, "type", Integer())
        service.Base.metadata.create_all(engine)
        yield sessionmaker(bind=engine, autoflush=False)
    finally:
        engine.dispose()


@pytest.fixture
def client(service, sessions, monkeypatch):
    # Подменяем только источник данных. Запросы обрабатывает сам FastAPI.
    def test_db():
        with sessions() as db:
            yield db

    monkeypatch.setitem(service.app.dependency_overrides, service.get_db, test_db)
    with TestClient(service.app) as test_client:
        yield test_client


@pytest.fixture
def user():
    return {
        "email": "anna@example.com",
        "password": "Secret123!",
        "first_name": "Анна",
        "last_name": "Иванова",
        "gender": False,
        "date_of_birth": "2000-05-10",
    }


@pytest.fixture
def credentials(user):
    return {"email": user["email"], "password": user["password"]}


@pytest.fixture
def registered(client, user):
    response = client.post("/registration", json=user)
    assert response.status_code == 200, response.text
    return response.json()


# Доступность сервиса

def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# Регистрация и сохранение данных

def test_registration(registered, user):
    assert registered["id"] > 0
    assert registered["email"] == user["email"]
    assert registered["first_name"] == user["first_name"]
    assert registered["last_name"] == user["last_name"]
    assert registered["gender"] is False
    assert "password" not in registered


def test_password_stored_as_hash(registered, service, sessions, user):
    # Открываем новую сессию, чтобы проверить сохранение после запроса.
    with sessions() as db:
        saved = db.get(service.User, registered["id"])
        assert saved is not None
        assert saved.email == user["email"]
        assert saved.date_of_birth == date.fromisoformat(user["date_of_birth"])
        assert saved.password != user["password"]
        assert service.pwd_context.verify(user["password"], saved.password)


def test_registration_without_optional_fields(client, credentials):
    response = client.post("/registration", json=credentials)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["email"] == credentials["email"]
    for field in ("first_name", "last_name", "age", "gender"):
        assert data[field] is None


def test_duplicate_registration(client, user, registered, sessions, service):
    # Меняем имя и пароль, но оставляем тот же email.
    duplicate = {**user, "first_name": "Мария", "password": "Other123!"}
    response = client.post("/registration", json=duplicate)
    assert response.status_code == 400
    with sessions() as db:
        saved = db.query(service.User).one()
        assert saved.id == registered["id"]
        assert saved.first_name == user["first_name"]
        assert service.pwd_context.verify(user["password"], saved.password)


@pytest.mark.parametrize("password", ["", "12345"], ids=["empty", "five-chars"])
def test_short_password(client, user, password, sessions, service):
    response = client.post("/registration", json={**user, "password": password})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "password"
    with sessions() as db:
        assert db.query(service.User).count() == 0


def test_six_character_password(client, credentials):
    # Проверяем саму границу допустимой длины пароля.
    data = {**credentials, "password": "123456"}
    assert client.post("/registration", json=data).status_code == 200
    assert client.post("/login", json=data).status_code == 200


@pytest.mark.parametrize("birth", ["2001-02-29", "wrong-date", "future"])
def test_invalid_birth_date(client, user, birth):
    if birth == "future":
        birth = (date.today() + timedelta(days=1)).isoformat()
    response = client.post("/registration", json={**user, "date_of_birth": birth})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "date_of_birth"


def test_birth_date_today(client, user):
    user["date_of_birth"] = date.today().isoformat()
    response = client.post("/registration", json=user)
    assert response.status_code == 200, response.text
    assert response.json()["age"] == 0


def test_invalid_gender(client, user):
    response = client.post("/registration", json={**user, "gender": "unknown"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "gender"


#  Проверка обязательных полей для обоих маршрутов

@pytest.mark.parametrize("route", ["/registration", "/login"])
@pytest.mark.parametrize("field", ["email", "password"])
def test_missing_field(client, credentials, route, field):
    del credentials[field]
    response = client.post(route, json=credentials)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == field


@pytest.mark.parametrize("route", ["/registration", "/login"])
@pytest.mark.parametrize("email", ["", "invalid-email", "anna@"])
def test_invalid_email(client, credentials, route, email):
    response = client.post(route, json={**credentials, "email": email})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "email"


#  Вход в аккаунт

def test_login_after_registration(client, registered, credentials):
    response = client.post("/login", json=credentials)
    assert response.status_code == 200, response.text
    assert response.json() == registered
    assert "password" not in response.json()


def test_login_wrong_password(client, registered, credentials):
    data = {**credentials, "password": "Wrong123!"}
    response = client.post("/login", json=data)
    assert response.status_code == 401
    assert "password" not in response.json()


def test_login_unknown_email(client, credentials):
    response = client.post("/login", json=credentials)
    assert response.status_code == 404


def test_login_selects_correct_user(client, registered, user):
    # У двух пользователей одинаковый пароль, но нужно найти правильный mail
    second = {**user, "email": "ivan@example.com", "first_name": "Иван", "gender": True}
    created = client.post("/registration", json=second)
    assert created.status_code == 200, created.text
    assert created.json()["id"] != registered["id"]
    login = {"email": second["email"], "password": second["password"]}
    response = client.post("/login", json=login)
    assert response.status_code == 200
    assert response.json()["id"] == created.json()["id"]
    assert response.json()["first_name"] == "Иван"
    assert response.json()["gender"] is True


#  Расчёт возраста

@pytest.mark.parametrize(
    "born, expected",
    [
        (date(2000, 5, 11), 25),
        (date(2000, 5, 10), 26),
        (date(2000, 5, 9), 26),
        (None, None),
    ],
    ids=["before-birthday", "on-birthday", "after-birthday", "no-birth-date"],
)
def test_age(service, monkeypatch, born, expected):
    # Фиксируем сегодняшнюю дату
    class FixedDate(date):
        @classmethod
        def today(cls):
            return cls(2026, 5, 10)

    monkeypatch.setattr(service, "date", FixedDate)
    assert service.calculate_age(born) == expected
