from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import ai, custom_fields, etl, finmodel, import_xlsx, nsi, sources, workbooks
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.models import entities  # noqa: F401 — register models
from app.services.etl_seed import ensure_etl_demo
from app.services.seed_data import seed_if_empty
from app.services.workbooks import ensure_all_workbooks, reset_spreadsheet_tables


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Recreate spreadsheet tables to support multi-workbook schema migration
    reset_spreadsheet_tables(engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_if_empty(db)
        ensure_all_workbooks(db)
        ensure_etl_demo(db)
    finally:
        db.close()
    yield


settings = get_settings()
app = FastAPI(title="Финмодель On-Premise MVP", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(nsi.router)
app.include_router(custom_fields.router)
app.include_router(sources.router)
app.include_router(ai.router)
app.include_router(finmodel.router)
app.include_router(import_xlsx.router)
app.include_router(workbooks.router)
app.include_router(etl.router)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "llm_enabled": settings.llm_enabled,
        "db": settings.database_url.split("://")[0],
    }


# Allow `python -m app.main` convenience
if __name__ == "__main__":
    import uvicorn

    # ensure cwd is backend for sqlite path
    Path(".").resolve()
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
