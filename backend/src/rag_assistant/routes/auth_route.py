from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr
from rag_assistant.auth.jwt_handler import create_token
from rag_assistant.auth.password_utils import hash_password, verify_password
from rag_assistant.services.session_store import get_user_by_email, create_user

router = APIRouter()

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str

class LoginResponse(BaseModel):
    token: str
    user_id: str

@router.post("/auth/register", response_model=LoginResponse)
def register(request: RegisterRequest):
    # Check if user already exists
    existing = get_user_by_email(request.email)
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    # Hash password and create user
    password_hash = hash_password(request.password)
    user_id = create_user(request.email, password_hash)

    # Create JWT token
    token = create_token(user_id)

    return LoginResponse(token=token, user_id=user_id)

@router.post("/auth/login", response_model=LoginResponse)
def login(request: LoginRequest):
    # Look up user
    result = get_user_by_email(request.email)

    if not result:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    user_id, password_hash = result

    # Verify password
    if not verify_password(request.password, password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    # Create JWT token
    token = create_token(user_id)

    return LoginResponse(token=token, user_id=user_id)
