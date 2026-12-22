from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import Base, engine
from .routers import auth, market, research, supervisor_api, user_data

Base.metadata.create_all(bind=engine)  # for production prefer Alembic migrations

app = FastAPI(title="Multi-Agent Stock Research Analyst", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

app.include_router(auth.router)
app.include_router(user_data.router)
app.include_router(market.router)
app.include_router(research.router)
app.include_router(supervisor_api.router)


@app.get("/health")
def health():
    return {"status": "ok"}
