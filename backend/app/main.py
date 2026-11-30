import logging
import os
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.auth import router as auth_router
from app.api.routes import router
from app.api.webhooks import router as webhooks_router
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.database.migrate import run_migrations
from app.database.session import SessionLocal, engine
from app.models import entities  # noqa: F401  (registra os modelos)
from app.services.agent_registry import seed_agents
from app.services.auth import ensure_owner_account, purge_stale

setup_logging(get_settings().log_level)
logger = logging.getLogger("steady.http")


@asynccontextmanager
async def lifespan(app: FastAPI):
    run_migrations(engine)  # o esquema nasce só de migrações Alembic (ver docs/BANCO.md)
    with SessionLocal() as db:
        seed_agents(db, model_name=get_settings().llm_provider)
        ensure_owner_account(db)
        purge_stale(db)
    yield


_production = get_settings().app_env == "production"
app = FastAPI(title="Steady AI Company", version="0.2.0", lifespan=lifespan,
              docs_url=None if _production else "/docs", redoc_url=None if _production else "/redoc",
              openapi_url=None if _production else "/openapi.json")

MAX_BODY_BYTES = 1_000_000  # nenhum endpoint recebe arquivo: 1 MB sobra para JSON


@app.middleware("http")
async def limit_body(request: Request, call_next):
    """Recusa corpo declarado maior que o limite antes de ler. Não cobre envio em pedaços sem Content-Length
    (isso fica para o proxy da produção; ver docs/PRODUCAO.md)."""
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            size = int(declared)
        except ValueError:
            return JSONResponse({"detail": "Content-Length inválido"}, status_code=400)
        if size > MAX_BODY_BYTES:
            return JSONResponse({"detail": "Corpo da requisição grande demais"}, status_code=413)
    return await call_next(request)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Registra método, caminho, status e duração. Não registra cabeçalhos nem corpo (há chaves neles)."""
    request_id = uuid.uuid4().hex[:12]
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("erro não tratado", extra={"request_id": request_id, "method": request.method,
                                                   "path": request.url.path})
        return JSONResponse({"detail": "Erro interno", "request_id": request_id}, status_code=500)
    response.headers["X-Request-ID"] = request_id
    logger.info("request", extra={"request_id": request_id, "method": request.method, "path": request.url.path,
                                  "status": response.status_code,
                                  "duration_ms": round((time.perf_counter() - start) * 1000, 1)})
    return response


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Cabeçalhos defensivos em toda resposta. Sem CSP de propósito: não pude testar o painel num navegador real
    com uma política restritiva, e uma CSP errada deixaria o painel em branco (ver docs/PRODUCAO.md)."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if _production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


app.include_router(router)
app.include_router(auth_router)
app.include_router(webhooks_router)


@app.get("/health")
def health():
    """Público e barato: só confere o banco. Use /providers/status (autenticado) para o provedor de IA."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": "ok" if db_ok else "unavailable",
            "llm_provider": get_settings().llm_provider, "version": app.version}


# Serve o painel (frontend/dist) quando ele foi compilado. As rotas da API têm prioridade.
_dist = get_settings().frontend_dist
if os.path.isdir(_dist):
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
