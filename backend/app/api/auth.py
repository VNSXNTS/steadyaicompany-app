import hashlib

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import require_admin
from app.database.session import get_db
from app.models.entities import AuthSession, User
from app.core.config import get_settings
from app.services.auth import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    SESSION_TTL_SECONDS,
    audit_auth,
    authenticate,
    change_password,
    clear_session_cookie,
    csrf_token_for,
    set_session_cookie,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginInput(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


@router.post("/login")
def login(body: LoginInput, request: Request, response: Response, db: Session = Depends(get_db)):
    _, token = authenticate(db, body.email, body.password, request.client.host if request.client else "unknown")
    set_session_cookie(response, token)
    return {"ok": True}


@router.get("/me")
def current_user(
    response: Response,
    email: str = Depends(require_admin),
    steady_session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
):
    if steady_session:
        # Repõe o cookie CSRF (ex.: sessão aberta antes desta versão, ou cookie apagado pelo navegador).
        response.set_cookie(CSRF_COOKIE, csrf_token_for(steady_session), max_age=SESSION_TTL_SECONDS,
                            httponly=False, secure=get_settings().auth_cookie_secure, samesite="strict", path="/")
    return {"email": email}


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    steady_session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    db: Session = Depends(get_db),
):
    if steady_session:
        token_hash = hashlib.sha256(steady_session.encode()).hexdigest()
        session = db.get(AuthSession, token_hash)
        if session:
            user = db.get(User, session.user_id)
            db.delete(session)
            db.commit()
            audit_auth(db, "auth.logout", request.client.host if request.client else "unknown",
                       email=user.email if user else None)
    clear_session_cookie(response)
    return {"ok": True}


class PasswordChangeInput(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)


@router.post("/password")
def password_change(
    body: PasswordChangeInput,
    request: Request,
    response: Response,
    _: str = Depends(require_admin),
    steady_session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    db: Session = Depends(get_db),
):
    """Troca de senha pelo painel. Só com sessão de usuário (não pela chave de integração) e com CSRF."""
    if not steady_session:
        raise HTTPException(403, "A troca de senha é feita pela sessão do painel")
    token = change_password(db, steady_session, body.current_password, body.new_password,
                            request.client.host if request.client else "unknown")
    set_session_cookie(response, token)
    return {"ok": True, "other_sessions_closed": True}
