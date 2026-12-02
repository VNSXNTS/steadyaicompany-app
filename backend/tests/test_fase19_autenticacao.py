"""Fase 19: fechar a autenticação — argon2id, bloqueio por conta, token CSRF e linha de comando."""
import base64
import hashlib
import io
import json
import re
import secrets
import time

import pytest
from argon2 import PasswordHasher
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import cli
from app.main import app
from app.models.entities import AuditLog, AuthSession, LoginAttempt, User
from app.services import auth

OWNER = "owner@example.com"
PASSWORD = "test-password"


def _legacy_pbkdf2(password: str, rounds: int = 260_000) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, rounds)
    enc = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")  # noqa: E731
    return f"pbkdf2_sha256${rounds}${enc(salt)}${enc(digest)}"


def _owner(db) -> User:
    with TestClient(app):
        pass  # o startup cria a conta proprietária
    return db.query(User).filter_by(email=OWNER).one()


def _set_cookies(response) -> dict[str, str]:
    return {h.split("=", 1)[0]: h for h in response.headers.get_list("set-cookie")}


# ---- 1. argon2id ---------------------------------------------------------------------------------
def test_new_hashes_are_salted_argon2id_and_verify():
    first, second = auth.hash_password("uma-senha-longa"), auth.hash_password("uma-senha-longa")
    assert first.startswith("$argon2id$") and second.startswith("$argon2id$")
    assert first != second
    assert auth.verify_password("uma-senha-longa", first)
    assert not auth.verify_password("outra-senha-longa", first)
    assert not auth.verify_password("uma-senha-longa", "lixo")
    assert auth.DUMMY_PASSWORD_HASH.startswith("$argon2id$")  # e-mail inexistente gasta o mesmo tempo


def test_needs_rehash_for_legacy_and_weaker_argon2():
    assert auth.password_needs_rehash(_legacy_pbkdf2("x" * 12))
    assert not auth.password_needs_rehash(auth.hash_password("x" * 12))
    weak = PasswordHasher(time_cost=1, memory_cost=8 * 1024, parallelism=1).hash("x" * 12)
    assert auth.password_needs_rehash(weak)
    assert auth.password_needs_rehash("formato-desconhecido")


def test_legacy_pbkdf2_password_is_upgraded_on_first_correct_login(db):
    user = _owner(db)
    user.password_hash = _legacy_pbkdf2(PASSWORD)
    db.commit()
    with TestClient(app) as c:
        assert c.post("/auth/login", json={"email": OWNER, "password": "senha-errada"}).status_code == 401
        db.refresh(user)
        assert user.password_hash.startswith("pbkdf2_sha256$")  # senha errada não converte nada
        assert c.post("/auth/login", json={"email": OWNER, "password": PASSWORD}).status_code == 200
    db.refresh(user)
    assert user.password_hash.startswith("$argon2id$")
    assert auth.verify_password(PASSWORD, user.password_hash)
    rehash = db.query(AuditLog).filter_by(action="auth.password_rehashed").one()
    assert PASSWORD not in json.dumps(rehash.detail)


# ---- 2. bloqueio por conta -----------------------------------------------------------------------
def _fail_from_many_ips(db, email: str, times: int) -> None:
    for i in range(times):
        with pytest.raises(HTTPException) as err:
            auth.authenticate(db, email, "senha-errada", f"10.0.0.{i}")
        assert err.value.status_code == 401


def test_account_locks_after_failures_from_many_ips_even_with_right_password(db):
    _owner(db)
    _fail_from_many_ips(db, OWNER, auth.USER_MAX_FAILURES)
    with pytest.raises(HTTPException) as err:
        auth.authenticate(db, OWNER, PASSWORD, "192.168.1.50")  # IP novo e senha certa
    assert err.value.status_code == 429
    assert 0 < int(err.value.headers["Retry-After"]) <= auth.USER_LOCK_SECONDS
    blocked = db.query(AuditLog).filter_by(action="auth.login_blocked").all()
    assert blocked and blocked[-1].detail["scope"] == "user"
    assert OWNER not in json.dumps(blocked[-1].detail) and PASSWORD not in json.dumps(blocked[-1].detail)


def test_one_failure_less_than_the_limit_does_not_lock(db):
    _owner(db)
    _fail_from_many_ips(db, OWNER, auth.USER_MAX_FAILURES - 1)
    user, _ = auth.authenticate(db, OWNER, PASSWORD, "192.168.1.50")
    assert user.email == OWNER


def test_account_lock_is_short_and_expires(db):
    _owner(db)
    _fail_from_many_ips(db, OWNER, auth.USER_MAX_FAILURES)
    row = db.get(LoginAttempt, auth._user_key(OWNER))
    assert auth.USER_LOCK_SECONDS == 15 * 60
    assert auth.USER_LOCK_SECONDS - 5 <= row.blocked_until - int(time.time()) <= auth.USER_LOCK_SECONDS
    row.blocked_until = int(time.time()) - 1
    row.window_started_at = int(time.time()) - auth.LOGIN_WINDOW_SECONDS
    db.commit()
    user, _ = auth.authenticate(db, OWNER, PASSWORD, "192.168.1.50")
    assert user.email == OWNER


def test_success_resets_the_account_counter(db):
    _owner(db)
    _fail_from_many_ips(db, OWNER, auth.USER_MAX_FAILURES - 1)
    auth.authenticate(db, OWNER, PASSWORD, "192.168.1.50")
    assert db.get(LoginAttempt, auth._user_key(OWNER)) is None
    _fail_from_many_ips(db, OWNER, auth.USER_MAX_FAILURES - 1)
    auth.authenticate(db, OWNER, PASSWORD, "192.168.1.51")


def test_unknown_email_is_counted_the_same_way_so_lockout_does_not_reveal_accounts(db):
    _owner(db)
    _fail_from_many_ips(db, "ninguem@example.com", auth.USER_MAX_FAILURES)
    with pytest.raises(HTTPException) as err:
        auth.authenticate(db, "ninguem@example.com", "qualquer", "192.168.1.50")
    assert err.value.status_code == 429


def test_account_key_is_case_insensitive_and_never_collides_with_an_ip(db):
    assert auth._user_key(" Owner@Example.com ") == auth._user_key(OWNER)
    assert auth._user_key(OWNER) != auth._ip_hash(OWNER)
    _owner(db)
    for i in range(auth.USER_MAX_FAILURES):
        with pytest.raises(HTTPException):
            auth.authenticate(db, "OWNER@example.com" if i % 2 else OWNER, "senha-errada", f"10.0.1.{i}")
    with pytest.raises(HTTPException) as err:
        auth.authenticate(db, OWNER, PASSWORD, "192.168.1.50")
    assert err.value.status_code == 429


def test_unlock_removes_only_the_account_lock(db):
    _owner(db)
    _fail_from_many_ips(db, OWNER, auth.USER_MAX_FAILURES)
    assert auth.unlock_user(db, OWNER) is True
    assert auth.unlock_user(db, OWNER) is False
    user, _ = auth.authenticate(db, OWNER, PASSWORD, "192.168.1.50")
    assert user.email == OWNER


# ---- 3. CSRF -------------------------------------------------------------------------------------
@pytest.fixture()
def session_client(db):
    """Cliente SÓ com cookie de sessão (sem X-API-Key)."""
    with TestClient(app) as c:
        r = c.post("/auth/login", json={"email": OWNER, "password": PASSWORD})
        assert r.status_code == 200
        yield c, r


def test_login_sets_readable_strict_csrf_cookie_bound_to_the_session(session_client):
    c, r = session_client
    cookies = _set_cookies(r)
    csrf = cookies["steady_csrf"].lower()
    assert "httponly" not in csrf and "samesite=strict" in csrf and "path=/" in csrf
    assert "httponly" in cookies["steady_session"].lower()
    assert c.cookies["steady_csrf"] == auth.csrf_token_for(c.cookies["steady_session"])
    assert c.cookies["steady_csrf"] != c.cookies["steady_session"]


def test_state_changing_request_without_csrf_header_is_refused(session_client, db):
    c, _ = session_client
    before = db.query(AuditLog).count()
    r = c.post("/products", json={"name": "X", "niche": "n", "description": "d", "price_cents": 100})
    assert r.status_code == 403
    assert db.query(AuditLog).count() == before  # nada foi gravado
    assert c.get("/products").status_code == 200  # leitura não precisa do token


@pytest.mark.parametrize("bad", ["", "0" * 64, "abc"])
def test_wrong_csrf_header_is_refused(session_client, bad):
    c, _ = session_client
    r = c.post("/products", json={"name": "X", "niche": "n", "description": "d", "price_cents": 100},
               headers={"X-CSRF-Token": bad})
    assert r.status_code == 403


def test_csrf_token_of_another_session_is_refused(session_client):
    c, _ = session_client
    with TestClient(app) as other:
        assert other.post("/auth/login", json={"email": OWNER, "password": PASSWORD}).status_code == 200
        foreign = other.cookies["steady_csrf"]
    assert foreign != c.cookies["steady_csrf"]
    r = c.post("/products", json={"name": "X", "niche": "n", "description": "d", "price_cents": 100},
               headers={"X-CSRF-Token": foreign})
    assert r.status_code == 403


def _unsafe_protected_routes():
    public = ("/auth/", "/webhooks/", "/health")
    for path, ops in app.openapi()["paths"].items():
        for method in ops:
            if method.upper() not in ("GET", "HEAD", "OPTIONS") and not path.startswith(public):
                yield method, re.sub(r"\{[^}]+\}", "1", path)


def test_every_state_changing_route_refuses_a_session_without_csrf(session_client, db):
    c, _ = session_client
    routes = [r for r in _unsafe_protected_routes()]
    assert len(routes) >= 20  # varredura real, não lista vazia
    before = db.query(AuditLog).count()
    for method, path in routes:
        r = c.request(method.upper(), path, json={})
        assert r.status_code == 403, f"{method.upper()} {path} respondeu {r.status_code} sem token CSRF"
    db.expire_all()
    assert db.query(AuditLog).count() == before


def test_right_csrf_header_is_accepted(session_client):
    c, _ = session_client
    r = c.post("/products", json={"name": "X", "niche": "n", "description": "d", "price_cents": 100},
               headers={"X-CSRF-Token": c.cookies["steady_csrf"]})
    assert r.status_code == 201


def test_api_key_integration_does_not_need_csrf(client):
    r = client.post("/products", json={"name": "X", "niche": "n", "description": "d", "price_cents": 100})
    assert r.status_code == 201


def test_auth_me_restores_the_csrf_cookie_and_logout_clears_it(session_client):
    c, _ = session_client
    expected = c.cookies["steady_csrf"]
    c.cookies.delete("steady_csrf")
    me = c.get("/auth/me")
    assert me.status_code == 200 and c.cookies["steady_csrf"] == expected
    out = c.post("/auth/logout")
    assert out.status_code == 200
    cleared = _set_cookies(out)
    assert "steady_csrf" in cleared and ('max-age=0' in cleared["steady_csrf"].lower()
                                         or "expires=thu, 01 jan 1970" in cleared["steady_csrf"].lower())


# ---- 4. linha de comando -------------------------------------------------------------------------
def _run(argv, stdin_text=None, prompts=None):
    out = io.StringIO()
    answers = iter(prompts or [])
    code = cli.main(argv, stdin=io.StringIO(stdin_text) if stdin_text is not None else None,
                    prompt=lambda _msg: next(answers), out=out)
    return code, out.getvalue()


def test_cli_creates_user_from_stdin_without_echoing_or_storing_the_password(db, capsys):
    secret = "senha-da-linha-de-comando"
    code, out = _run(["create-user", "Novo@Example.com", "--password-stdin"], stdin_text=secret + "\n")
    assert code == 0
    user = db.query(User).filter_by(email="novo@example.com").one()
    assert user.password_hash.startswith("$argon2id$") and auth.verify_password(secret, user.password_hash)
    captured = capsys.readouterr()
    assert secret not in out + captured.out + captured.err
    for row in db.query(AuditLog).all():
        assert secret not in json.dumps(row.detail)
    assert db.query(AuditLog).filter_by(action="auth.user_created", actor="cli").count() == 1


def test_cli_prompt_must_match_and_short_password_is_refused(db):
    assert _run(["create-user", "a@example.com"], prompts=["senha-longa-um", "senha-longa-dois"])[0] == 2
    assert _run(["create-user", "a@example.com", "--password-stdin"], stdin_text="curta\n")[0] == 2
    assert db.query(User).filter_by(email="a@example.com").count() == 0
    assert _run(["create-user", "a@example.com"], prompts=["senha-longa-igual", "senha-longa-igual"])[0] == 0


def test_cli_refuses_password_as_argument_and_bad_or_duplicate_email(db):
    with pytest.raises(SystemExit):
        cli.main(["create-user", "b@example.com", "senha-no-argumento"])
    assert _run(["create-user", "sem-arroba", "--password-stdin"], stdin_text="x" * 12 + "\n")[0] == 2
    _owner(db)
    assert _run(["create-user", OWNER, "--password-stdin"], stdin_text="x" * 12 + "\n")[0] == 2


def test_cli_set_password_ends_sessions_and_swaps_the_password(db):
    user = _owner(db)
    auth.authenticate(db, OWNER, PASSWORD, "1.1.1.1")
    assert db.query(AuthSession).filter_by(user_id=user.id).count() == 1
    code, out = _run(["set-password", OWNER, "--password-stdin"], stdin_text="nova-senha-forte\n")
    assert code == 0 and "1 sessão" in out
    db.expire_all()  # a linha de comando usa outra sessão do banco
    assert db.query(AuthSession).filter_by(user_id=user.id).count() == 0
    with pytest.raises(HTTPException):
        auth.authenticate(db, OWNER, PASSWORD, "1.1.1.2")
    assert auth.authenticate(db, OWNER, "nova-senha-forte", "1.1.1.3")[0].email == OWNER


def test_cli_unlock_disable_enable_and_list(db):
    _owner(db)
    _fail_from_many_ips(db, OWNER, auth.USER_MAX_FAILURES)
    assert _run(["unlock", OWNER]) == (0, "Bloqueio removido.\n")
    assert auth.authenticate(db, OWNER, PASSWORD, "2.2.2.2")[0].email == OWNER
    assert _run(["disable-user", OWNER])[0] == 0
    db.expire_all()
    assert db.query(AuthSession).count() == 0
    with pytest.raises(HTTPException) as err:
        auth.authenticate(db, OWNER, PASSWORD, "2.2.2.3")
    assert err.value.status_code == 401
    assert "desativada" in _run(["list-users"])[1]
    assert _run(["enable-user", OWNER])[0] == 0
    db.expire_all()
    assert auth.authenticate(db, OWNER, PASSWORD, "2.2.2.4")[0].email == OWNER
    assert _run(["unlock", "ninguem@example.com"])[0] == 2
