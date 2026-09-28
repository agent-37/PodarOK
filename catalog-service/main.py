from fastapi import FastAPI, Depends, HTTPException, Query
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import or_

from database import get_db
from models import Gift, Category, GiftRecommendation, gift_category
from schemas import GiftOut, CategoryOut

app = FastAPI(title="Catalog Service", version="1.0")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.query(Category).all()


# ⬇️ ВАЖНО: конкретные пути ДО динамического

@app.get("/gifts/by-profile", response_model=list[GiftOut])
def gifts_by_profile(
    gender: bool = Query(..., description="true — муж, false — жен"),
    age: int = Query(..., ge=0, le=120, description="Возраст"),
    db: Session = Depends(get_db),
):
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
    return gifts


@app.get("/gifts/by-categories", response_model=list[GiftOut])
def gifts_by_categories(
    category_ids: list[int] = Query(..., description="Список id категорий"),
    db: Session = Depends(get_db),
):
    gifts = (
        db.query(Gift)
        .join(gift_category, gift_category.c.gift_id == Gift.id)
        .options(selectinload(Gift.categories), selectinload(Gift.photos))
        .filter(gift_category.c.category_id.in_(category_ids))
        .distinct()
        .all()
    )
    return gifts


# ⬇️ Динамический путь — ПОСЛЕ конкретных

@app.get("/gifts/{gift_id}", response_model=GiftOut)
def get_gift(gift_id: int, db: Session = Depends(get_db)):
    gift = (
        db.query(Gift)
        .options(selectinload(Gift.categories), selectinload(Gift.photos))
        .filter(Gift.id == gift_id)
        .first()
    )
    if gift is None:
        raise HTTPException(status_code=404, detail="Подарок не найден")
    return gift