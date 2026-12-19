# PodarOK — Backend

Бэкенд сервиса подбора подарков, реализованный в виде микросервисной архитектуры на Python (FastAPI).

## 🛠 Стек технологий

- **Язык:** Python 3
- **Фреймворк:** FastAPI + Uvicorn
- **ORM / БД:** SQLAlchemy, PostgreSQL 16
- **Кеширование:** Redis 7 (Alpine)
- **Валидация:** Pydantic
- **Аутентификация:** Passlib (bcrypt)
- **Контейнеризация:** Docker, Docker Compose

## 📂 Структура проекта и сервисы

В корне проекта находятся три микросервиса и инфраструктурные сервисы (БД и Redis), описанные в `docker-compose.yml`.

| Сервис | Папка | Внешний порт | Внутренний порт | База данных | Swagger UI |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **user-service** | `./user-service` | `8001` | `8000` | `user-db` (`user_db`) | http://localhost:8001/docs |
| **catalog-service** | `./catalog-service` | `8002` | `8000` | `catalog-db` (`catalog_db`) | http://localhost:8002/docs |
| **order-service** | `./order-service` | `8003` | `8000` | `order-db` (`order_db`) | http://localhost:8003/docs |

### Инфраструктура
- **user-db** (`postgres:16`) — порт `5432`
- **catalog-db** (`postgres:16`) — порт `5433`
- **order-db** (`postgres:16`) — порт `5434`
- **redis** (`redis:7-alpine`) — порт `6379` (используется `catalog-service` для кеширования)

### Основные эндпоинты

**user-service (8001)**
- `GET /health` — проверка состояния
- `POST /registration` — регистрация пользователя
- `POST /login` — авторизация

**catalog-service (8002)**
- `GET /health` — проверка состояния
- `GET /categories` — список категорий
- `GET /gifts` — весь каталог подарков (с пагинацией `skip`, `limit`)
- `GET /gifts/by-profile` — подборки по полу и возрасту
- `GET /gifts/by-categories` — фильтр по категориям
- `GET /gifts/{gift_id}` — карточка подарка
- `PUT /gifts/{gift_id}` — обновление подарка (с инвалидацией кеша)

**order-service (8003)**
- `GET /health` — проверка состояния
- `GET /cart`, `POST /cart`, `PUT /cart/{cart_id}`, `DELETE /cart/{cart_id}` — корзина
- `GET /favorites`, `POST /favorites`, `DELETE /favorites/{gift_id}` — избранное
- `GET /notifications` — уведомления пользователя
- `GET /orders`, `GET /orders/{order_id}`, `POST /orders` — заказы
