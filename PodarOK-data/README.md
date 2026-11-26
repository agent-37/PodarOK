# PodarOK-data

SQL-файлы для создания и заполнения баз данных бэкенда PodarOK.

| Файл | База | Данные |
| --- | --- | --- |
| `user_db.sql` | `user_db` | 67 пользователей |
| `catalog_db.sql` | `catalog_db` | 46 подарков, 15 категорий, 5 рекомендаций, 289 ссылок на фото, связи подарков с категориями |
| `order_db.sql` | `order_db` | 20 заказов и 22 позиции; таблицы корзины, избранного и уведомлений |

При начальном заполнении корзина, избранное и уведомления пустые.

## Запуск

Необходим работающий Docker с Docker Compose. Папка `PodarOK-data` должна
находиться рядом с `docker-compose.yml`. Команды выполнять из корня проекта.

### 1. Запустить базы данных и Redis

```powershell
docker compose up -d user-db catalog-db order-db redis
```

Дождаться готовности PostgreSQL. Все три команды должны вернуть `accepting connections`:

```powershell
docker compose exec user-db pg_isready -U postgres -d user_db
docker compose exec catalog-db pg_isready -U postgres -d catalog_db
docker compose exec order-db pg_isready -U postgres -d order_db
```

### 2. Скопировать SQL-файлы

```powershell
docker compose cp PodarOK-data/user_db.sql user-db:/tmp/user_db.sql
docker compose cp PodarOK-data/catalog_db.sql catalog-db:/tmp/catalog_db.sql
docker compose cp PodarOK-data/order_db.sql order-db:/tmp/order_db.sql
```

### 3. Загрузить данные

Импорт выполняется в пустые таблицы. При ошибке остановиться и устранить её
перед выполнением следующих команд.

```powershell
docker compose exec -T user-db psql -U postgres -d user_db -v ON_ERROR_STOP=1 -f /tmp/user_db.sql
docker compose exec -T catalog-db psql -U postgres -d catalog_db -v ON_ERROR_STOP=1 -f /tmp/catalog_db.sql
docker compose exec -T order-db psql -U postgres -d order_db -v ON_ERROR_STOP=1 -f /tmp/order_db.sql
```

Каждый успешный импорт заканчивается `COMMIT`.

### 4. Запустить сервисы

```powershell
docker compose up -d --build user-service catalog-service order-service
docker compose ps -a
```

Данные сохраняются в Docker-томах. После перезапуска повторный импорт не требуется.
Для последующих запусков проекта достаточно `docker compose up -d`.

## API

| Сервис | Swagger |
| --- | --- |
| Пользователи | http://localhost:8001/docs |
| Каталог | http://localhost:8002/docs |
| Заказы | http://localhost:8003/docs |

Запросы к корзине, избранному, уведомлениям и заказам требуют заголовок
`X-User-Id` с идентификатором пользователя.


