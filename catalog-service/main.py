from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy.orm import Session, selectinload
from sqlalchemy import or_

from database import get_db
from models import Gift, Category, GiftRecommendation, gift_category
from schemas import GiftOut, CategoryOut
from cache import cache_get, cache_set, cache_delete


app = FastAPI(title="Catalog Service", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",   # React (Create React App)
        "http://localhost:5173",   # Vite
        "http://localhost:5174",   # если порт занят
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],           # GET, POST, PUT, DELETE
    allow_headers=["*"],           # Content-Type, X-User-Id и т.д.
)



# TTL-константы, чтобы не разбрасывать магические числа
TTL_GIFT = 600         # 10 минут — карточка подарка
TTL_GIFTS_LIST = 300   # 5 минут — список подарков
TTL_CATEGORIES = 1800  # 30 минут — категории


# ==================== HEALTH ====================

@app.get("/health")
def health():
    return {"status": "ok"}


# ==================== CATEGORIES ====================

@app.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    cache_key = "categories:all"

    cached = cache_get(cache_key)
    if cached is not None:
        return cached

    categories = db.query(Category).order_by(Category.id).all()
    result = [CategoryOut.model_validate(c).model_dump() for c in categories]

    cache_set(cache_key, result, ttl=TTL_CATEGORIES)
    return result


# ==================== GIFTS: конкретные пути ДО динамического ====================

@app.get("/gifts/by-profile", response_model=list[GiftOut])
def gifts_by_profile(
    gender: bool = Query(..., description="true — муж, false — жен"),
    age: int = Query(..., ge=0, le=120, description="Возраст"),
    db: Session = Depends(get_db),
):
    cache_key = f"gifts:profile:{gender}:{age}"

    cached = cache_get(cache_key)
    if cached is not None:
        return cached

    gifts = (
        db.query(Gift)
        .join(GiftRecommendation, Gift.recommendation_id == GiftRecommendation.id)
        .options(selectinload(Gift.categories), selectinload(Gift.photos))
        .filter(
            or_(GiftRecommendation.gender.is_(None), GiftRecommendation.gender == gender),
            or_(GiftRecommendation.min_age.is_(None), GiftRecommendation.min_age <= age),
            or_(GiftRecommendation.max_age.is_(None), GiftRecommendation.max_age >= age),
        )
        .all()
    )
    result = [GiftOut.model_validate(g).model_dump(mode="json") for g in gifts]

    cache_set(cache_key, result, ttl=TTL_GIFTS_LIST)
    return result


@app.get("/gifts/by-categories", response_model=list[GiftOut])
def gifts_by_categories(
    category_ids: list[int] = Query(..., description="Список id категорий"),
    db: Session = Depends(get_db),
):
    # сортируем и делаем строку, чтобы порядок в URL не влиял на ключ
    key_part = ",".join(str(c) for c in sorted(category_ids))
    cache_key = f"gifts:categories:{key_part}"

    cached = cache_get(cache_key)
    if cached is not None:
        return cached

    gifts = (
        db.query(Gift)
        .join(gift_category, gift_category.c.gift_id == Gift.id)
        .options(selectinload(Gift.categories), selectinload(Gift.photos))
        .filter(gift_category.c.category_id.in_(category_ids))
        .distinct()
        .all()
    )
    result = [GiftOut.model_validate(g).model_dump(mode="json") for g in gifts]

    cache_set(cache_key, result, ttl=TTL_GIFTS_LIST)
    return result


@app.get("/gifts", response_model=list[GiftOut])
def list_gifts(
    skip: int = Query(0, ge=0, description="Смещение (не может быть отрицательным)"),
    limit: int = Query(100, gt=0, le=100, description="Лимит (от 1 до 100)"),
    db: Session = Depends(get_db)
):
    cache_key = f"gifts:all:{skip}:{limit}"

    cached = cache_get(cache_key)
    if cached is not None:
        return cached

    gifts = (
        db.query(Gift)
        .options(selectinload(Gift.categories), selectinload(Gift.photos))
        .offset(skip)
        .limit(limit)
        .all()
    )
    result = [GiftOut.model_validate(g).model_dump(mode="json") for g in gifts]

    cache_set(cache_key, result, ttl=TTL_GIFTS_LIST)
    return result

# ==================== GIFTS: динамический путь — ПОСЛЕ конкретных ====================

@app.get("/gifts/{gift_id}", response_model=GiftOut)
def get_gift(gift_id: int, db: Session = Depends(get_db)):
    cache_key = f"gift:{gift_id}"

    # 1. Смотрим в кеш
    cached = cache_get(cache_key)
    if cached is not None:
        return cached

    # 2. Промах — идём в БД
    gift = (
        db.query(Gift)
        .options(selectinload(Gift.categories), selectinload(Gift.photos))
        .filter(Gift.id == gift_id)
        .first()
    )
    if gift is None:
        raise HTTPException(status_code=404, detail="Подарок не найден")

    result = GiftOut.model_validate(gift).model_dump(mode="json")

    # 3. Кладём в кеш
    cache_set(cache_key, result, ttl=TTL_GIFT)
    return result

from schemas import GiftUpdate  # в начале файла, к остальным импортам

@app.put("/gifts/{gift_id}", response_model=GiftOut)
def update_gift(
    gift_id: int,
    data: GiftUpdate,
    db: Session = Depends(get_db),
):
    gift = db.query(Gift).filter(Gift.id == gift_id).first()
    if gift is None:
        raise HTTPException(status_code=404, detail="Подарок не найден")

    if data.name is not None:
        gift.name = data.name
    if data.description is not None:
        gift.description = data.description
    if data.price is not None:
        gift.price = data.price

    # ИСПРАВЛЕНИЕ: сохраняем изменения в БД навсегда
    db.commit()

    # Обновляем объект из БД (чтобы получить актуальные данные, если БД что-то поменяла, например updated_at)
    db.refresh( gift)

    # === ИНВАЛИДАЦИЯ КЕША ===
    # 1. Конкретный подарок
    cache_delete(f"gift:{gift_id}")
    # 2. Все списки подарков — там мог быть этот подарок
    _invalidate_all_gift_lists()

    # Перечитываем с подгруженными связями, чтобы вернуть полный объект
    gift = (
        db.query(Gift)
        .options(selectinload(Gift.categories), selectinload(Gift.photos))
        .filter(Gift.id == gift_id)
        .first()
    )
    return gift


def _invalidate_all_gift_lists():
    """Удалить все ключи кеша, начинающиеся с gifts: — они могли устареть."""
    from cache import r
    try:
        keys = r.keys("gifts:*")
        if keys:
            r.delete(*keys)
    except Exception:
        pass