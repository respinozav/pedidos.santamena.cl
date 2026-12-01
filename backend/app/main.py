from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.controllers.routes import router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title="Sistema de Pedidos Santa Mena API",
    version="0.1.0",
    openapi_url="/api/openapi.json",
    docs_url="/api/docs",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)


@app.get("/api/health", tags=["Sistema"])
def health_check() -> dict[str, object]:
    from sqlalchemy import text
    from app.core.database import engine
    with engine.connect() as conn:
        db_info = conn.execute(text("SELECT current_database(), current_schema()")).fetchone()
        sp = conn.execute(text("SHOW search_path")).fetchone()
        marcas = conn.execute(text("SELECT to_regclass('marcas'), to_regclass('bdsantamena.marcas')")).fetchone()
    return {
        "status": "ok",
        "settings_host": settings.database_host,
        "settings_db": settings.database_name,
        "settings_schema": settings.database_schema,
        "db_info": list(db_info) if db_info else None,
        "search_path": sp[0] if sp else None,
        "marcas": list(marcas) if marcas else None,
    }