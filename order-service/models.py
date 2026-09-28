from sqlalchemy import Column, BigInteger, String, Integer, Text, Date, Time, DateTime, Numeric
from database import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(BigInteger, primary_key=True)
    user_id = Column(BigInteger, nullable=False)
    delivery_date = Column(Date)
    status = Column(String(255))
    information = Column(String(255))
    from_delivery_time = Column(Time)
    to_delivery_time = Column(Time)
    pay_method = Column(String(255))
    order_cost = Column(Numeric(10, 2))
    recipient_name = Column(String(255))
    recipient_email = Column(String(255))
    recipient_phone_number = Column(String(255))


class GiftOrder(Base):
    __tablename__ = "gift_order"

    id = Column(BigInteger, primary_key=True)
    order_id = Column(BigInteger, nullable=False)
    gift_id = Column(BigInteger, nullable=False)
    item_count = Column(Integer)
    gift_name = Column(String(255))
    gift_price = Column(Numeric(10, 2))


class Cart(Base):
    __tablename__ = "cart"

    id = Column(BigInteger, primary_key=True)
    user_id = Column(BigInteger, nullable=False)
    gift_id = Column(BigInteger, nullable=False)
    item_count = Column(Integer, nullable=False)


class Favorite(Base):
    __tablename__ = "favorites"

    user_id = Column(BigInteger, primary_key=True)
    gift_id = Column(BigInteger, primary_key=True)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(BigInteger, primary_key=True)
    user_id = Column(BigInteger, nullable=False)
    item_value = Column(Text)
    creation_datetime = Column(DateTime)
    notification_date = Column(Date)