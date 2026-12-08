import base64
import hashlib
import hmac
import secrets
import time

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from fastapi import HTTPException, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import AuditLog, AuthSession, LoginAttempt, User

SESSION_TTL_SECONDS = 12 * 60 * 60
LOGIN_WINDOW_SECONDS = 15 * 60
LOGIN_MAX_FAILURES = 5  # por IP
USER_MAX_FAILURES = 10  # por conta (maior que o do IP: o IP bloqueia primeiro num ataque de uma origem só)
USER_LOCK_SECONDS = 15 * 60  # bloqueio curto: quem erra de propósito só tranca o dono por 15 min
MIN_PASSWORD_LENGTH = 12
SESSION_COOKIE = "steady_session"
CSRF_COOKIE = "steady_csrf"
CSRF_HEADER = "X-CSRF-Token"

# argon2id com os parâmetros padrão do argon2-cffi (RFC 9106, perfil de baixa memória: 64 MiB, t=3, p=4).
_hasher = PasswordHasher()
# Hash legado (Fase 4). Só é LIDO para converter a senha no próximo login; nada novo é gravado assim.
LEGACY_PBKDF2_PREFIX = "pbkdf2_sha256$"
# Hash de uma senha aleatória: o login de um e-mail inexistente gasta o mesmo tempo que o de um real.
DUMMY_PASSWORD_HASH = _hasher.hash(secrets.token_urlsafe(32))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    if password_hash.startswith(LEGACY_PBKDF2_PREFIX):
        return _verify_legacy_pbkdf2(password, password_hash)
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Verdadeiro para hash legado (PBKDF2) ou argon2 com parâmetros mais fracos que os atuais."""
    if password_hash.startswith(LEGACY_PBKDF2_PREFIX):
        return True
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def _verify_legacy_pbkdf2(password: str, password_hash: str) -> bool:
    try:
        algorithm, rounds, salt, expected = password_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), _b64decode(salt), int(rounds)
        )
        return hmac.compare_digest(actual, _b64decode(expected))
    except (ValueError, TypeError):
        return False


def validate_new_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"A senha deve ter pelo menos {MIN_PASSWORD_LENGTH} caracteres")


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_email(email: str) -> str:
    email = normalize_email(email)
    if "@" not in email or any(char.isspace() for char in email) or len(email) > 254:
        raise ValueError("E-mail inválido")
    return email


def csrf_token_for(session_token: str) -> str:
    """Token CSRF derivado da sessão. Quem não lê o cookie HttpOnly da sessão não consegue calcular."""
    return hmac.new(session_token.encode(), b"steady-csrf-v1", hashlib.sha256).hexdigest()


def csrf_valid(session_token: str, header_value: str | None) -> bool:
    return bool(header_value) and hmac.compare_digest(csrf_token_for(session_token), header_value)


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def ensure_owner_account(db: Session) -> None:
    settings = get_settings()
    if not settings.owner_email and not settings.owner_password:
        return
    if settings.owner_email and not settings.owner_password and db.scalar(
            select(User).where(User.email == settings.owner_email)) is not None:
        return  # conta já criada: a senha pode sair do .env depois do primeiro início
    if not settings.owner_email or not settings.owner_password:
        raise ValueError("Configure OWNER_EMAIL e OWNER_PASSWORD juntos (a senha só é exigida até a conta existir)")
    if "@" not in settings.owner_email or any(char.isspace() for char in settings.owner_email):
        raise ValueError("OWNER_EMAIL deve ser um endereço de e-mail válido")
    if len(settings.owner_password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"OWNER_PASSWORD deve ter pelo menos {MIN_PASSWORD_LENGTH} caracteres")
    existing = db.scalar(select(User).where(User.email == settings.owner_email))
    if existing is None:
        db.add(User(email=settings.owner_email, password_hash=hash_password(settings.owner_password)))
        db.commit()


STALE_ATTEMPT_SECONDS = 24 * 60 * 60


def purge_stale(db: Session, now: int | None = None) -> dict[str, int]:
    """Apaga sessões vencidas e registros de tentativa de login antigos e sem bloqueio ativo.
    Não toca na auditoria (a trilha de auditoria não é apagada por esta rotina)."""
    now = int(time.time()) if now is None else now
    sessions = db.execute(delete(AuthSession).where(AuthSession.expires_at <= now)).rowcount
    attempts = db.execute(delete(LoginAttempt).where(
        LoginAttempt.window_started_at < now - STALE_ATTEMPT_SECONDS,
        (LoginAttempt.blocked_until.is_(None)) | (LoginAttempt.blocked_until <= now))).rowcount
    db.commit()
    return {"sessions": sessions or 0, "login_attempts": attempts or 0}


def _ip_hash(ip: str) -> str:
    return hashlib.sha256(ip.encode()).hexdigest()


def _user_key(email: str) -> str:
    """Chave do contador por conta na tabela login_attempts (a coluna se chama ip_hash por histórico).
    O prefixo impede colisão com o hash de um IP."""
    return hashlib.sha256(("user:" + normalize_email(email)).encode()).hexdigest()


def audit_auth(db: Session, action: str, ip: str, *, email: str | None = None, **detail) -> None:
    """Auditoria de autenticação. NUNCA recebe a senha. Em falhas o e-mail digitado não é gravado
    (pode ser uma senha digitada no campo errado); só o IP em hash e se a conta existe."""
    db.add(AuditLog(actor=email or "anonymous", action=action, detail={"ip_hash": _ip_hash(ip)[:16], **detail}))
    db.commit()


def _blocked(db: Session, key: str, now: int) -> int | None:
    attempt = db.get(LoginAttempt, key)
    if attempt and attempt.blocked_until and attempt.blocked_until > now:
        return attempt.blocked_until - now
    return None


def ensure_login_allowed(db: Session, ip: str, now: int, email: str | None = None) -> None:
    """Bloqueia por IP e, se o e-mail vier, por conta. A conta bloqueada recusa até a senha certa
    (é o que impede adivinhar a senha a partir de muitos IPs) até o bloqueio curto vencer ou
    alguém rodar `python -m app.cli unlock <email>` no servidor."""
    for scope, key in (("ip", _ip_hash(ip)), ("user", _user_key(email) if email else None)):
        if key is None:
            continue
        retry_after = _blocked(db, key, now)
        if retry_after is not None:
            audit_auth(db, "auth.login_blocked", ip, scope=scope)
            raise HTTPException(
                429,
                "Muitas tentativas de login. Tente novamente mais tarde.",
                headers={"Retry-After": str(retry_after)},
            )


def _bump(db: Session, key: str, now: int, max_failures: int, lock_seconds: int) -> None:
    attempt = db.get(LoginAttempt, key)
    if attempt is None:
        attempt = LoginAttempt(ip_hash=key, failures=0, window_started_at=now)
        db.add(attempt)
    elif now - attempt.window_started_at >= LOGIN_WINDOW_SECONDS:
        attempt.failures = 0
        attempt.window_started_at = now
        attempt.blocked_until = None
    attempt.failures += 1
    if attempt.failures >= max_failures:
        attempt.blocked_until = now + lock_seconds


def record_login_failure(db: Session, ip: str, now: int, email: str | None = None) -> None:
    _bump(db, _ip_hash(ip), now, LOGIN_MAX_FAILURES, LOGIN_WINDOW_SECONDS)
    if email:
        # Conta também para e-mails que não existem: a resposta não pode revelar quais contas existem.
        _bump(db, _user_key(email), now, USER_MAX_FAILURES, USER_LOCK_SECONDS)
    db.commit()


def clear_login_failures(db: Session, ip: str, email: str | None = None) -> None:
    for key in (_ip_hash(ip), _user_key(email) if email else None):
        attempt = db.get(LoginAttempt, key) if key else None
        if attempt:
            db.delete(attempt)
    db.commit()


def unlock_user(db: Session, email: str) -> bool:
    """Remove o bloqueio por conta (uso administrativo, pela linha de comando). Não mexe no bloqueio por IP."""
    attempt = db.get(LoginAttempt, _user_key(email))
    if attempt is None:
        return False
    db.delete(attempt)
    db.commit()
    return True


def revoke_sessions(db: Session, user_id: int) -> int:
    count = db.execute(delete(AuthSession).where(AuthSession.user_id == user_id)).rowcount
    db.commit()
    return count or 0


def authenticate(db: Session, email: str, password: str, ip: str) -> tuple[User, str]:
    now = int(time.time())
    normalized_email = normalize_email(email)
    ensure_login_allowed(db, ip, now, normalized_email)
    user = db.scalar(select(User).where(User.email == normalized_email))
    password_valid = verify_password(
        password, user.password_hash if user else DUMMY_PASSWORD_HASH
    )
    valid = user is not None and password_valid
    if not valid or not user.is_active:
        record_login_failure(db, ip, now, normalized_email)
        audit_auth(db, "auth.login_failed", ip, known_user=user is not None)
        raise HTTPException(401, "E-mail ou senha inválidos")
    clear_login_failures(db, ip, normalized_email)
    if password_needs_rehash(user.password_hash):
        # Converte a senha antiga (PBKDF2) para argon2id no primeiro login certo, sem pedir nada ao dono.
        user.password_hash = hash_password(password)
        db.commit()
        audit_auth(db, "auth.password_rehashed", ip, email=user.email)
    purge_stale(db, now)
    raw_token = new_session(db, user, now)
    audit_auth(db, "auth.login_success", ip, email=user.email)
    return user, raw_token


def new_session(db: Session, user: User, now: int) -> str:
    raw_token = secrets.token_urlsafe(32)
    db.add(AuthSession(
        token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        user_id=user.id,
        expires_at=now + SESSION_TTL_SECONDS,
    ))
    db.commit()
    return raw_token


def change_password(db: Session, session_token: str, current: str, new: str, ip: str) -> str:
    """Troca a senha de quem está logado. Exige a senha atual (com o mesmo bloqueio por tentativas do login),
    encerra TODAS as sessões da conta e devolve uma sessão nova só para quem trocou."""
    now = int(time.time())
    session = db.get(AuthSession, hashlib.sha256(session_token.encode()).hexdigest())
    user = db.get(User, session.user_id) if session else None
    if user is None:
        raise HTTPException(401, "Sessão inválida ou expirada")
    ensure_login_allowed(db, ip, now, user.email)
    if not verify_password(current, user.password_hash):
        record_login_failure(db, ip, now, user.email)
        audit_auth(db, "auth.password_change_failed", ip, email=user.email)
        raise HTTPException(400, "Senha atual incorreta")  # 400: o painel trata 401 como sessão expirada e deslogaria
    try:
        validate_new_password(new)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if new == current:
        raise HTTPException(400, "A senha nova precisa ser diferente da atual")
    clear_login_failures(db, ip, user.email)
    user.password_hash = hash_password(new)
    db.commit()
    revoked = revoke_sessions(db, user.id)
    audit_auth(db, "auth.password_changed", ip, email=user.email, sessions_revoked=revoked)
    return new_session(db, user, now)


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=get_settings().auth_cookie_secure,
        samesite="strict",
        path="/",
    )
    # Cookie legível pelo painel (não HttpOnly) só para o JavaScript devolver o valor no cabeçalho
    # X-CSRF-Token. Um site de fora não lê este cookie nem consegue calculá-lo.
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token_for(token),
        max_age=SESSION_TTL_SECONDS,
        httponly=False,
        secure=get_settings().auth_cookie_secure,
        samesite="strict",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=get_settings().auth_cookie_secure,
                           samesite="strict")
    response.delete_cookie(CSRF_COOKIE, path="/", httponly=False, secure=get_settings().auth_cookie_secure,
                           samesite="strict")
