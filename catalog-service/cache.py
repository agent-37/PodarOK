import os
import json
import redis

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# decode_responses=True — чтобы Redis возвращал строки, а не байты
r = redis.from_url(REDIS_URL, decode_responses=True)

# TTL по умолчанию — 10 минут
DEFAULT_TTL = 600


def cache_get(key: str):
    """Вернуть значение из кеша или None, если нет."""
    try:
        value = r.get(key)
        if value is None:
            return None
        return json.loads(value)
    except redis.RedisError:
        # Если Redis недоступен — просто идём в БД.
        return None


def cache_set(key: str, value, ttl: int = DEFAULT_TTL):
    """Положить значение в кеш на ttl секунд."""
    try:
        r.set(key, json.dumps(value), ex=ttl)
    except redis.RedisError:
        pass  # Redis упал — не страшно, работаем без кеша


def cache_delete(*keys: str):
    """Удалить ключи (для инвалидации)."""
    try:
        if keys:
            r.delete(*keys)
    except redis.RedisError:
        pass