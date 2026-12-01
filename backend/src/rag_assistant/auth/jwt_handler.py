import os
import jwt
from datetime import datetime, timedelta
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parents[3] / ".env"
if os.path.exists(ENV_PATH):
    from dotenv import load_dotenv
    load_dotenv(ENV_PATH)

JWT_SECRET = os.getenv("JWT_SECRET", "your-secret-key-change-in-env")
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_HOURS = 24

def create_token(user_id: str) -> str:
    payload = {
        "user_id": user_id,
        "exp": datetime.utcnow() + timedelta(hours=JWT_EXPIRY_HOURS),
        "iat": datetime.utcnow()
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
    return token

def verify_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None
