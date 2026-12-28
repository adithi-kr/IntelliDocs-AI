from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import FRONTEND_ORIGINS
from app.database import SessionLocal, set_up_database
from app.routers.auth import router as auth_router
from app.routers.chat import router as chat_router
from app.routers.documents import router as documents_router
from app.routers.revision import router as revision_router
from app.routers.upload import router as upload_router
from app.services.jobs import start_workers, stop_workers
from app.services.passages import index_missing

set_up_database()


@asynccontextmanager
async def lifespan(_app):
    with SessionLocal() as db:
        index_missing(db)
    start_workers()
    yield
    stop_workers()


app = FastAPI(title="IntelliDocs AI API", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.include_router(auth_router)
app.include_router(upload_router)
app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(revision_router)


@app.get("/")
def root():
    return {"message": "Welcome to IntelliDocs AI 📚"}
