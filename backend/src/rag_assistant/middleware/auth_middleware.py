import os
from fastapi import Request, HTTPException
from rag_assistant.auth.jwt_handler import verify_token

async def extract_user_from_token(request: Request, call_next):
    # Routes that don't require auth
    public_routes = ["/docs", "/openapi.json", "/auth/login", "/auth/register", "/health", "/search-documents"]

    # In test mode, allow all routes without auth
    if os.getenv("TESTING") == "1":
        request.state.user_id = "test-user"
        return await call_next(request)

    if any(request.url.path.startswith(route) for route in public_routes):
        return await call_next(request)

    # Extract token from Authorization header
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")

    token = auth_header[7:]  # Remove "Bearer " prefix
    payload = verify_token(token)

    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    # Add user_id to request state
    request.state.user_id = payload["user_id"]

    return await call_next(request)
