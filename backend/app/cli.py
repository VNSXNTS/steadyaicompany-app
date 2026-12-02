"""Administração de contas pela linha de comando do servidor (rode dentro de backend/).

    python -m app.cli create-user dono@exemplo.com
    python -m app.cli set-password dono@exemplo.com
    python -m app.cli unlock dono@exemplo.com
    python -m app.cli disable-user outro@exemplo.com
    python -m app.cli enable-user outro@exemplo.com
    python -m app.cli list-users

A senha NUNCA vai como argumento (ficaria no histórico do terminal e na lista de processos):
é pedida sem eco, duas vezes, ou lida da entrada padrão com --password-stdin.
Não existe senha padrão.
"""
from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import select

from app.database.migrate import run_migrations
from app.database.session import SessionLocal, engine
from app.models.entities import AuditLog, User
from app.services.auth import (
    hash_password,
    revoke_sessions,
    unlock_user,
    validate_email,
    validate_new_password,
)


def _read_password(from_stdin: bool, stdin=None, prompt=getpass.getpass) -> str:
    if from_stdin:
        password = (stdin or sys.stdin).readline().rstrip("\r\n")
    else:
        password = prompt("Nova senha: ")
        if prompt("Repita a senha: ") != password:
            raise ValueError("As senhas não conferem")
    validate_new_password(password)
    return password


def _audit(db, action: str, email: str) -> None:
    db.add(AuditLog(actor="cli", action=action, detail={"email": email}))
    db.commit()


def main(argv: list[str] | None = None, *, stdin=None, prompt=getpass.getpass, out=None) -> int:
    out = out or sys.stdout
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Administração de contas")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("create-user", "set-password"):
        cmd = sub.add_parser(name)
        cmd.add_argument("email")
        cmd.add_argument("--password-stdin", action="store_true", help="lê a senha da primeira linha da entrada padrão")
    for name in ("unlock", "disable-user", "enable-user"):
        sub.add_parser(name).add_argument("email")
    sub.add_parser("list-users")
    args = parser.parse_args(argv)

    run_migrations(engine)
    with SessionLocal() as db:
        try:
            if args.command == "list-users":
                for user in db.scalars(select(User).order_by(User.id)):
                    print(f"{user.email}\t{'ativa' if user.is_active else 'desativada'}", file=out)
                return 0
            email = validate_email(args.email)
            user = db.scalar(select(User).where(User.email == email))
            if args.command == "create-user":
                if user is not None:
                    raise ValueError("Já existe uma conta com esse e-mail (use set-password)")
                db.add(User(email=email, password_hash=hash_password(_read_password(args.password_stdin, stdin, prompt))))
                db.commit()
                _audit(db, "auth.user_created", email)
                print(f"Conta criada: {email}", file=out)
                return 0
            if user is None:
                raise ValueError("Conta não encontrada")
            if args.command == "set-password":
                user.password_hash = hash_password(_read_password(args.password_stdin, stdin, prompt))
                db.commit()
                ended = revoke_sessions(db, user.id)
                _audit(db, "auth.password_changed", email)
                print(f"Senha trocada; {ended} sessão(ões) encerrada(s).", file=out)
            elif args.command == "unlock":
                removed = unlock_user(db, email)
                _audit(db, "auth.user_unlocked", email)
                print("Bloqueio removido." if removed else "A conta não estava bloqueada.", file=out)
            elif args.command in ("disable-user", "enable-user"):
                user.is_active = args.command == "enable-user"
                db.commit()
                ended = revoke_sessions(db, user.id) if not user.is_active else 0
                _audit(db, "auth.user_disabled" if not user.is_active else "auth.user_enabled", email)
                print(f"Conta {'desativada' if not user.is_active else 'reativada'}; {ended} sessão(ões) encerrada(s).", file=out)
            return 0
        except ValueError as exc:
            print(f"Erro: {exc}", file=sys.stderr)
            return 2


if __name__ == "__main__":
    raise SystemExit(main())
