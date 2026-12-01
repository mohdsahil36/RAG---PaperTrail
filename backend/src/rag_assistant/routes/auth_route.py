from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr
from rag_assistant.auth.jwt_handler import create_token
from rag_assistant.services.session_store import get_or_create_user

router = APIRouter()

class LoginRequest(BaseModel):
    email: EmailStr

class LoginResponse(BaseModel):
    token: str
    user_id: str

@router.post("/auth/login", response_model=LoginResponse)
def login(request: LoginRequest):
    # Get or create persistent user_id for this email
    try:
        user_id = get_or_create_user(request.email)
    except Exception as e:
        raise HTTPException(status_code=500, detail="Failed to authenticate user")

    # Create JWT token
    token = create_token(user_id)

    return LoginResponse(token=token, user_id=user_id)
