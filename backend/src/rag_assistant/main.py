from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from rag_assistant.routes.router import api_router
from rag_assistant.services.session_store import init_conversation_db
from rag_assistant.middleware.auth_middleware import extract_user_from_token

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_conversation_db()
    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.middleware("http")(extract_user_from_token)

app.include_router(api_router)
