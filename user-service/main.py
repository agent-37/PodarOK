from datetime import date
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import Column, BigInteger, String, Boolean, Date
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr

from database import Base, engine, get_db


# --- Модель (без изменений) ---
class User(Base):
    __tablename__ = "users"

    id = Column(BigInteger, primary_key=True)
    gender = Column(Boolean)
    date_of_birth = Column(Date)
    email = Column(String(255), unique=True, nullable=False)
    first_name = Column(String(255))
    last_name = Column(String(255))
    password = Column(String(255), nullable=False)


# --- Схемы ---
class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    id: int
    email: str
    first_name: str | None = None
    last_name: str | None = None
    gender: bool | None = None       # ← добавлено
    age: int | None = None            # ← добавлено


# --- Хелпер для возраста ---
def calculate_age(born: date | None) -> int | None:
    if born is None:
        return None
    today = date.today()
    years = today.year - born.year
    # если день рождения в этом году ещё не наступил — минус год
    if (today.month, today.day) < (born.month, born.day):
        years -= 1
    return years


# --- Приложение ---
app = FastAPI(title="User Service", version="1.0")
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


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/login", response_model=LoginResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email).first()
    if user is None:
        raise HTTPException(status_code=404, detail="Пользователь с таким email не найден")

    if not pwd_context.verify(data.password, user.password):
        raise HTTPException(status_code=401, detail="Неверный пароль")

    return LoginResponse(
        id=user.id,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        gender=user.gender,
        age=calculate_age(user.date_of_birth),
    )