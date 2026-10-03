from pydantic import BaseModel, ConfigDict


class CategoryOut(BaseModel):
    id: int
    name: str

    model_config = ConfigDict(from_attributes=True)


class PhotoOut(BaseModel):
    id: int
    photo_url: str

    model_config = ConfigDict(from_attributes=True)


class GiftOut(BaseModel):
    id: int
    name: str
    description: str | None = None
    price: float
    categories: list[CategoryOut] = []
    photos: list[PhotoOut] = []

    model_config = ConfigDict(from_attributes=True)

class GiftUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    price: float | None = None