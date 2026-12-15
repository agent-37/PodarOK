import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fastapi.middleware.cors import CORSMiddleware

import httpx
from fastapi import FastAPI, Depends, Header, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from database import get_db
from models import Cart, Favorite, GiftOrder, Notification, Order
from schemas import (
    CartItemAdd,
    CartItemOut,
    CartItemUpdate,
    FavoriteAdd,
    NotificationOut,
    OrderCreate,
    OrderDetailOut,
    OrderItemOut,
    OrderOut,
)

CATALOG_URL = os.getenv("CATALOG_URL", "http://localhost:8002")

app = FastAPI(title="Order Service", version="1.0")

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



# --- Аутентификация (временная, через заголовок) ---

def get_user_id(x_user_id: int = Header(..., alias="X-User-Id")) -> int:
    return x_user_id


# --- Утилита: получить подарок из Catalog Service ---

def fetch_gift(gift_id: int) -> dict:
    try:
        r = httpx.get(f"{CATALOG_URL}/gifts/{gift_id}", timeout=5.0)
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail="Catalog Service недоступен")
    if r.status_code != 200:
        raise HTTPException(status_code=404, detail=f"Подарок {gift_id} не найден")
    return r.json()


# --- Health ---

@app.get("/health")
def health():
    return {"status": "ok"}


# ==================== CART ====================

@app.get("/cart", response_model=list[CartItemOut])
def get_cart(user_id: int = Depends(get_user_id), db: Session = Depends(get_db)):
    items = db.query(Cart).filter(Cart.user_id == user_id).all()
    result = []
    for item in items:
        try:
            gift = fetch_gift(item.gift_id)
            name = gift["name"]
            price = float(gift["price"])
        except HTTPException:
            name, price = None, 0.0
        result.append(CartItemOut(
            id=item.id,
            gift_id=item.gift_id,
            gift_name=name,
            gift_price=price,
            item_count=item.item_count,
            total=price * item.item_count,
        ))
    return result


@app.post("/cart", response_model=CartItemOut, status_code=201)
def add_to_cart(
    data: CartItemAdd,
    user_id: int = Depends(get_user_id),
    db: Session = Depends(get_db),
):
    gift = fetch_gift(data.gift_id)  # проверить, что подарок есть

    existing = (
        db.query(Cart)
        .filter(Cart.user_id == user_id, Cart.gift_id == data.gift_id)
        .first()
    )
    if existing:
        existing.item_count += data.item_count
        db.flush()
        item = existing
    else:
        item = Cart(user_id=user_id, gift_id=data.gift_id, item_count=data.item_count)
        db.add(item)
        db.flush()

    return CartItemOut(
        id=item.id,
        gift_id=item.gift_id,
        gift_name=gift["name"],
        gift_price=float(gift["price"]),
        item_count=item.item_count,
        total=float(gift["price"]) * item.item_count,
    )


@app.put("/cart/{cart_id}", response_model=CartItemOut)
def update_cart_item(
    cart_id: int,
    data: CartItemUpdate,
    user_id: int = Depends(get_user_id),
    db: Session = Depends(get_db),
):
    item = (
        db.query(Cart)
        .filter(Cart.id == cart_id, Cart.user_id == user_id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Позиция корзины не найдена")

    item.item_count = data.item_count
    db.flush()

    try:
        gift = fetch_gift(item.gift_id)
        name, price = gift["name"], float(gift["price"])
    except HTTPException:
        name, price = None, 0.0

    return CartItemOut(
        id=item.id,
        gift_id=item.gift_id,
        gift_name=name,
        gift_price=price,
        item_count=item.item_count,
        total=price * item.item_count,
    )


@app.delete("/cart/{cart_id}", status_code=204)
def delete_cart_item(
    cart_id: int,
    user_id: int = Depends(get_user_id),
    db: Session = Depends(get_db),
):
    item = (
        db.query(Cart)
        .filter(Cart.id == cart_id, Cart.user_id == user_id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Позиция корзины не найдена")
    db.delete(item)
    return Response(status_code=204)


# ==================== FAVORITES ====================

@app.get("/favorites", response_model=list[int])
def get_favorites(user_id: int = Depends(get_user_id), db: Session = Depends(get_db)):
    favs = db.query(Favorite).filter(Favorite.user_id == user_id).all()
    return [f.gift_id for f in favs]


@app.post("/favorites", status_code=201)
def add_favorite(
    data: FavoriteAdd,
    user_id: int = Depends(get_user_id),
    db: Session = Depends(get_db),
):
    existing = (
        db.query(Favorite)
        .filter(Favorite.user_id == user_id, Favorite.gift_id == data.gift_id)
        .first()
    )
    if existing:
        return {"detail": "Уже в избранном"}

    fetch_gift(data.gift_id)

    db.add(Favorite(user_id=user_id, gift_id=data.gift_id))
    return {"detail": "Добавлено в избранное"}


@app.delete("/favorites/{gift_id}", status_code=204)
def remove_favorite(
    gift_id: int,
    user_id: int = Depends(get_user_id),
    db: Session = Depends(get_db),
):
    fav = (
        db.query(Favorite)
        .filter(Favorite.user_id == user_id, Favorite.gift_id == gift_id)
        .first()
    )
    if not fav:
        raise HTTPException(status_code=404, detail="Не найдено в избранном")
    db.delete(fav)
    return Response(status_code=204)


# ==================== NOTIFICATIONS ====================

@app.get("/notifications", response_model=list[NotificationOut])
def get_notifications(user_id: int = Depends(get_user_id), db: Session = Depends(get_db)):
    return (
        db.query(Notification)
        .filter(Notification.user_id == user_id)
        .order_by(Notification.creation_datetime.desc())
        .all()
    )


# ==================== ORDERS ====================

@app.get("/orders", response_model=list[OrderOut])
def get_orders(user_id: int = Depends(get_user_id), db: Session = Depends(get_db)):
    return (
        db.query(Order)
        .filter(Order.user_id == user_id)
        .order_by(Order.id.desc())
        .all()
    )


@app.get("/orders/{order_id}", response_model=OrderDetailOut)
def get_order_detail(
    order_id: int,
    user_id: int = Depends(get_user_id),
    db: Session = Depends(get_db),
):
    order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == user_id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="Заказ не найден")

    items = db.query(GiftOrder).filter(GiftOrder.order_id == order.id).all()
    return OrderDetailOut(
        id=order.id,
        status=order.status,
        order_cost=float(order.order_cost) if order.order_cost else None,
        delivery_date=order.delivery_date,
        recipient_name=order.recipient_name,
        pay_method=order.pay_method,
        items=[
            OrderItemOut(
                gift_id=it.gift_id,
                gift_name=it.gift_name,
                gift_price=float(it.gift_price) if it.gift_price else None,
                item_count=it.item_count,
            )
            for it in items
        ],
    )


@app.post("/orders", response_model=OrderOut, status_code=201)
def create_order(
    data: OrderCreate,
    user_id: int = Depends(get_user_id),
    db: Session = Depends(get_db),
):
    # Проверка даты и времени доставки
    now = datetime.now(timezone(timedelta(hours=3)))

    if data.delivery_date < now.date():
        raise HTTPException(
            status_code=422,
            detail="Дата доставки не может быть в прошлом",
        )
    if (
            data.delivery_date == now.date()
            and data.from_delivery_time <= now.time()
    ):
        raise HTTPException(
            status_code=422,
            detail="Время начала доставки должно быть позже текущего времени",
        )

    cart_items = db.query(Cart).filter(Cart.user_id == user_id).all()
    if not cart_items:
        raise HTTPException(status_code=400, detail="Корзина пуста")

    order = Order(
        user_id=user_id,
        delivery_date=data.delivery_date,
        status="Оформлен",
        information=data.information,
        from_delivery_time=data.from_delivery_time,
        to_delivery_time=data.to_delivery_time,
        pay_method=data.pay_method,
        recipient_name=data.recipient_name,
        recipient_email=data.recipient_email,
        recipient_phone_number=data.recipient_phone_number,
        order_cost=Decimal("0"),
    )
    db.add(order)
    db.flush()  # получаем order.id до коммита

    total = Decimal("0")

    for item in cart_items:
        gift = fetch_gift(item.gift_id)  # REST в Catalog Service
        price = Decimal(str(gift["price"]))

        db.add(GiftOrder(
            order_id=order.id,
            gift_id=gift["id"],
            item_count=item.item_count,
            gift_name=gift["name"],
            gift_price=price,
        ))
        total += price * item.item_count

    order.order_cost = total

    # очищаем корзину
    for item in cart_items:
        db.delete(item)

    # создаём уведомление
    db.add(Notification(
        user_id=user_id,
        item_value=f"Ваш заказ №{order.id} оформлен на сумму {total} ₽",
        creation_datetime=datetime.now(),
        notification_date=date.today(),
    ))

    db.flush()
    return order