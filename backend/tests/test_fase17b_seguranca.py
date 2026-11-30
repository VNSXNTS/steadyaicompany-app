"""Fase 17b: correções dos itens de segurança abertos na revisão (sem mudar o comportamento normal de uso)."""
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.main import app
from app.models.entities import AuditLog, AuthSession, LoginAttempt, User
from app.services import auth, telegram_bot as tg

BACKEND = Path(__file__).resolve().parents[1]


# ---- limpeza de sessões e tentativas antigas ----
def test_purge_stale_removes_only_expired_sessions_and_stale_unblocked_attempts(db):
    now = int(time.time())
    uid = db.query(User).first()
    if uid is None:
        uid = User(email="x@example.com", password_hash="h", is_active=True); db.add(uid); db.flush()
    db.add_all([
        AuthSession(token_hash="a" * 64, user_id=uid.id, expires_at=now - 10),     # vencida: some
        AuthSession(token_hash="b" * 64, user_id=uid.id, expires_at=now + 3600),   # válida: fica
        LoginAttempt(ip_hash="1" * 64, failures=2, window_started_at=now - 90000, blocked_until=None),         # antiga: some
        LoginAttempt(ip_hash="2" * 64, failures=5, window_started_at=now - 90000, blocked_until=now + 600),    # bloqueio ativo: fica
        LoginAttempt(ip_hash="3" * 64, failures=1, window_started_at=now - 60, blocked_until=None),            # recente: fica
        LoginAttempt(ip_hash="4" * 64, failures=5, window_started_at=now - 90000, blocked_until=now - 5),      # bloqueio já acabou: some
    ])
    db.add(AuditLog(actor="x", action="auth.login_failed", detail={}))
    db.commit()
    before_audit = db.query(AuditLog).count()
    out = auth.purge_stale(db, now)
    assert out == {"sessions": 1, "login_attempts": 2}
    assert {s.token_hash[0] for s in db.query(AuthSession)} == {"b"}
    assert {a.ip_hash[0] for a in db.query(LoginAttempt)} == {"2", "3"}
    assert db.query(AuditLog).count() == before_audit            # a trilha de auditoria não é apagada
    assert auth.purge_stale(db, now) == {"sessions": 0, "login_attempts": 0}   # idempotente


def test_login_purges_expired_sessions(db):
    with TestClient(app) as c:                                    # a partida do app já cria o dono
        user = db.query(User).filter(User.email == "owner@example.com").one()
        db.add(AuthSession(token_hash="e" * 64, user_id=user.id, expires_at=int(time.time()) - 5)); db.commit()
        assert c.post("/auth/login", json={"email": "owner@example.com", "password": "test-password"}).status_code == 200
        db.expire_all()
        assert db.get(AuthSession, "e" * 64) is None
        assert c.get("/tasks").status_code == 200                 # a sessão nova segue válida


# ---- /docs, /redoc e /openapi.json ----
def _boot(env_extra: dict):
    """Sobe o app num processo à parte (a configuração é lida na importação) e consulta alguns caminhos."""
    code = (
        "import json;from fastapi.testclient import TestClient;from app.main import app\n"
        "with TestClient(app) as c:\n"
        " print(json.dumps({p:c.get(p).status_code for p in ['/docs','/redoc','/openapi.json','/health','/tasks']}))")
    import os, tempfile
    env = {**os.environ, "STEADY_SKIP_DOTENV": "1", "DATABASE_URL": f"sqlite:///{tempfile.mkdtemp()}/b.db",
           "OWNER_EMAIL": "owner@example.com", "OWNER_PASSWORD": "test-password-123", "ADMIN_API_KEY": "", **env_extra}
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True,
                         timeout=120, check=True).stdout.strip().splitlines()[-1]
    import json
    return json.loads(out)


def test_docs_are_on_in_development_and_off_in_production():
    dev = _boot({"APP_ENV": "development"})
    assert dev["/docs"] == 200 and dev["/openapi.json"] == 200
    prod = _boot({"APP_ENV": "production"})
    assert prod["/docs"] == prod["/redoc"] == prod["/openapi.json"] == 404
    assert prod["/health"] == 200 and prod["/tasks"] == 401      # o resto segue igual, e protegido


# ---- limite de corpo ----
def test_body_over_the_limit_is_rejected_before_reading(client):
    big = "x" * (main.MAX_BODY_BYTES + 1)
    r = client.post("/tasks", content=big, headers={"content-type": "application/json"})
    assert r.status_code == 413 and "grande demais" in r.json()["detail"]


def test_body_at_the_limit_still_reaches_the_route(client):
    r = client.post("/tasks", content="x" * main.MAX_BODY_BYTES, headers={"content-type": "application/json"})
    assert r.status_code == 422                                   # chegou à validação (JSON inválido), não foi cortado


def test_normal_requests_are_unaffected_and_bad_length_is_rejected(client):
    assert client.post("/tasks", json={"agent_key": "cfo", "description": "tarefa normal"}).status_code == 201
    from starlette.requests import Request
    import asyncio
    scope = {"type": "http", "method": "POST", "path": "/tasks", "headers": [(b"content-length", b"abc")], "query_string": b""}
    called = []

    async def nxt(_):
        called.append(1)

    resp = asyncio.run(main.limit_body(Request(scope), nxt))
    assert resp.status_code == 400 and not called


# ---- /settings sem credenciais ----
@pytest.mark.parametrize("raw, shown", [
    ("http://user:senha@host:11434/api?token=abc#frag", "http://host:11434/api"),
    ("http://localhost:11434", "http://localhost:11434"),
    ("https://segredo@proxy.example.com/ollama", "https://proxy.example.com/ollama"),
])
def test_settings_never_shows_url_credentials(client, monkeypatch, raw, shown):
    monkeypatch.setenv("OLLAMA_URL", raw)
    body = client.get("/settings").json()
    assert body["ollama_url"] == shown
    assert "senha" not in str(body) and "token=abc" not in str(body) and "segredo" not in str(body)


# ---- Telegram: confirmações vencidas não se acumulam ----
def test_expired_confirmations_are_discarded(db, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:ABC-fake"); monkeypatch.setenv("TELEGRAM_ALLOWED_USER_IDS", "1001")
    from app.models.entities import Approval
    a = Approval(action="publish_commercial_change", details={}, consequences="x"); db.add(a); db.commit()
    tg._confirmations.clear()
    now = 10_000.0
    for i in range(50):
        tg._confirmations[(1001, 1000 + i)] = ("0000", now - 1)   # todas vencidas
    tg._confirmations[(1001, 7)] = ("1111", now + 500)            # esta ainda vale
    tg.handle_command(db, 1001, f"/aprovar {a.id}", now=now)
    assert (1001, 7) in tg._confirmations and (1001, a.id) in tg._confirmations
    assert len(tg._confirmations) == 2                            # as 50 vencidas sumiram
    tg._confirmations.clear()
