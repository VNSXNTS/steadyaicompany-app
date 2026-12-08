"""Fase 27: troca de senha pelo painel (sessão + CSRF + senha atual)."""
from fastapi.testclient import TestClient

from app.main import app
from app.models.entities import AuditLog, AuthSession, User
from app.services.auth import CSRF_COOKIE, verify_password

NEW = "uma-senha-nova-bem-longa"


def _login(c, password="test-password"):
    r = c.post("/auth/login", json={"email": "owner@example.com", "password": password})
    assert r.status_code == 200, r.text
    return {"X-CSRF-Token": c.cookies.get(CSRF_COOKIE)}


def test_change_password_ok_closes_other_sessions_and_keeps_this_one(db):
    with TestClient(app) as other, TestClient(app) as me:
        _login(other)
        h = _login(me)
        r = me.post("/auth/password", json={"current_password": "test-password", "new_password": NEW}, headers=h)
        assert r.status_code == 200, r.text
        assert me.get("/auth/me").status_code == 200          # quem trocou continua logado (sessão nova)
        assert other.get("/auth/me").status_code == 401       # a outra sessão caiu
    db.expire_all()
    assert verify_password(NEW, db.query(User).one().password_hash)
    assert db.query(AuthSession).count() == 1
    assert db.query(AuditLog).filter(AuditLog.action == "auth.password_changed").count() == 1
    with TestClient(app) as c:
        assert c.post("/auth/login", json={"email": "owner@example.com", "password": "test-password"}).status_code == 401
        assert c.post("/auth/login", json={"email": "owner@example.com", "password": NEW}).status_code == 200


def test_wrong_current_password_rejected_and_counted(db):
    with TestClient(app) as me:
        h = _login(me)
        r = me.post("/auth/password", json={"current_password": "errada-123456", "new_password": NEW}, headers=h)
        assert r.status_code == 400 and r.json()["detail"] == "Senha atual incorreta"  # 401 deslogaria o painel
        assert me.get("/auth/me").status_code == 200
    db.expire_all()
    assert verify_password("test-password", db.query(User).one().password_hash)
    assert db.query(AuditLog).filter(AuditLog.action == "auth.password_change_failed").count() == 1


def test_repeated_wrong_current_password_gets_blocked(db):
    with TestClient(app) as me:
        h = _login(me)
        codes = [me.post("/auth/password", json={"current_password": "x" * 12, "new_password": NEW},
                         headers=h).status_code for _ in range(6)]
    assert codes[-1] == 429


def test_short_or_same_password_rejected(db):
    with TestClient(app) as me:
        h = _login(me)
        assert me.post("/auth/password", json={"current_password": "test-password", "new_password": "curta"},
                       headers=h).status_code == 400
        assert me.post("/auth/password", json={"current_password": "test-password", "new_password": "test-password"},
                       headers=h).status_code == 400
    db.expire_all()
    assert verify_password("test-password", db.query(User).one().password_hash)


def test_requires_csrf(db):
    with TestClient(app) as me:
        _login(me)
        r = me.post("/auth/password", json={"current_password": "test-password", "new_password": NEW})
        assert r.status_code == 403


def test_api_key_cannot_change_password(client):
    r = client.post("/auth/password", json={"current_password": "test-password", "new_password": NEW})
    assert r.status_code == 403


def test_anonymous_cannot_change_password(db):
    with TestClient(app) as anon:
        assert anon.post("/auth/password", json={"current_password": "a", "new_password": NEW}).status_code in (401, 403)
