import re
from datetime import date, datetime, time
from pydantic import BaseModel, ConfigDict, Field, EmailStr, model_validator, field_validator


# --- Корзина ---

class CartItemAdd(BaseModel):
    gift_id: int
    item_count: int = Field(gt=0, description="Количество, > 0")


class CartItemUpdate(BaseModel):
    item_count: int = Field(gt=0)


class CartItemOut(BaseModel):
    id: int
    gift_id: int
    gift_name: str | None = None
    gift_price: float | None = None
    item_count: int
    total: float | None = None


# --- Избранное ---

class FavoriteAdd(BaseModel):
    gift_id: int


# --- Уведомления ---

class NotificationOut(BaseModel):
    id: int
    item_value: str | None = None
    creation_datetime: datetime | None = None
    notification_date: date | None = None

    model_config = ConfigDict(from_attributes=True)


# --- Заказы ---

class OrderCreate(BaseModel):
    delivery_date: date
    from_delivery_time: time
    to_delivery_time: time
    pay_method: str
    recipient_name: str
    recipient_email: EmailStr
    recipient_phone_number: str
    information: str | None = None

    @field_validator("recipient_phone_number")
    @classmethod
    def validate_phone(cls, value):
        phone = re.sub(r"[\s()\-]", "", value)

        if not re.fullmatch(r"\+?[0-9]{10,15}", phone):
            raise ValueError("Некорректный номер телефона")

        return phone

    @model_validator(mode="after")
    def check_delivery_time(self):
        if self.from_delivery_time >= self.to_delivery_time:
            raise ValueError(
                "Время окончания доставки должно быть позже времени начала"
            )
        return self


class OrderOut(BaseModel):
    id: int
    status: str | None = None
    order_cost: float | None = None
    delivery_date: date | None = None
    recipient_name: str | None = None
    pay_method: str | None = None

    model_config = ConfigDict(from_attributes=True)


class OrderItemOut(BaseModel):
    gift_id: int
    gift_name: str | None = None
    gift_price: float | None = None
    item_count: int


class OrderDetailOut(OrderOut):
    items: list[OrderItemOut] = []