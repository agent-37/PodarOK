from datetime import date
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import Column, BigInteger, String, Boolean, Date
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr, Field, field_validator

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

class RegisterRequest(BaseModel):
    email: EmailStr
    # Задаем минимальную длину пароля (например, 6 символов)
    password: str = Field(..., min_length=6, description="Пароль должен быть не менее 6 символов")
    first_name: str | None = None
    last_name: str | None = None
    gender: bool | None = None
    date_of_birth: date | None = None

    # Валидатор для проверки даты рождения
    @field_validator("date_of_birth")
    @classmethod
    def check_date_of_birth(cls, v: date | None) -> date | None:
        if v is not None and v > date.today():
            raise ValueError("Дата рождения не может быть в будущем")
        return v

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


@app.post("/registration", response_model=LoginResponse)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    # 1. Проверяем, есть ли уже такой пользователь
    existing_user = db.query(User).filter(User.email == data.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Пользователь с таким email уже существует")

    # 2. Хешируем пароль
    hashed_password = pwd_context.hash(data.password)

    # 3. Создаем нового пользователя
    new_user = User(
        email=data.email,
        password=hashed_password,
        first_name=data.first_name,
        last_name=data.last_name,
        gender=data.gender,
        date_of_birth=data.date_of_birth
    )

    # 4. Сохраняем в БД
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # 5. Возвращаем ответ (сразу логиним пользователя после регистрации)
    return LoginResponse(
        id=new_user.id,
        email=new_user.email,
        first_name=new_user.first_name,
        last_name=new_user.last_name,
        gender=new_user.gender,
        age=calculate_age(new_user.date_of_birth),
    )