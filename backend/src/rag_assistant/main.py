from fastapi import FastAPI
from contextlib import asynccontextmanager

from rag_assistant.routes.router import api_router
from rag_assistant.services.session_store import init_conversation_db

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_conversation_db()  # create conversation_history table if it doesn't exist
    yield


app = FastAPI(lifespan=lifespan)

app.include_router(api_router)
