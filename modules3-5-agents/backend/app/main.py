from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .database import Base, engine
from .routers import agents, auth, research, stocks


@asynccontextmanager
async def lifespan(_):
    Base.metadata.create_all(engine)  # fine for development; use Alembic migrations in production
    yield


app = FastAPI(title="Multi-Agent Stock Research Analyst", version="0.3.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(auth.router)
app.include_router(stocks.router)
app.include_router(research.router)
app.include_router(agents.router)


@app.get("/health")
def health():
    return {"status": "ok"}
