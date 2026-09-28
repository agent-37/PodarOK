from sqlalchemy import (
    Column, BigInteger, String, Boolean, Integer,
    Numeric, Text, ForeignKey, Table,
)
from sqlalchemy.orm import relationship
from database import Base


# Промежуточная таблица M:N (мы её уже создали в БД)
gift_category = Table(
    "gift_category",
    Base.metadata,
    Column("gift_id", BigInteger, ForeignKey("gift.id", ondelete="CASCADE"), primary_key=True),
    Column("category_id", BigInteger, ForeignKey("category.id"), primary_key=True),
)


class GiftRecommendation(Base):
    __tablename__ = "gift_recommendations"

    id = Column(BigInteger, primary_key=True)
    gender = Column(Boolean)
    min_age = Column(Integer)
    max_age = Column(Integer)

    gifts = relationship("Gift", back_populates="recommendation")


class Category(Base):
    __tablename__ = "category"

    id = Column(BigInteger, primary_key=True)
    name = Column(String(255), nullable=False)

    gifts = relationship("Gift", secondary=gift_category, back_populates="categories")


class GiftPhoto(Base):
    __tablename__ = "gift_photo"

    id = Column(BigInteger, primary_key=True)
    gift_id = Column(BigInteger, ForeignKey("gift.id", ondelete="CASCADE"))
    photo_url = Column(String(255), nullable=False)

    gift = relationship("Gift", back_populates="photos")


class Gift(Base):
    __tablename__ = "gift"

    id = Column(BigInteger, primary_key=True)
    name = Column(String(255), nullable=False)
    description = Column(Text)
    price = Column(Numeric(10, 2), nullable=False)
    recommendation_id = Column(BigInteger, ForeignKey("gift_recommendations.id"))

    recommendation = relationship("GiftRecommendation", back_populates="gifts")
    photos = relationship("GiftPhoto", back_populates="gift", cascade="all, delete-orphan")
    categories = relationship("Category", secondary=gift_category, back_populates="gifts")