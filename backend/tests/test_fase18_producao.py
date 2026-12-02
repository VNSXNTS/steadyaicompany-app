"""Fase 18: arquivos de produção. Conferem a ESTRUTURA e as regras de segurança dos arquivos; NÃO sobem contêineres
(sem daemon do Docker no ambiente de desenvolvimento) e NÃO executam o Caddy (indisponível)."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

ROOT = Path(__file__).resolve().parents[2]
PROD = ROOT / "docker-compose.prod.yml"


def _compose():
    yaml = pytest.importorskip("yaml")   # PyYAML não é dependência do app: sem ele, estes testes são pulados
    return yaml.safe_load(PROD.read_text(encoding="utf-8"))


# ---- cabeçalhos de segurança do app ----
def test_security_headers_on_every_kind_of_response():
    with TestClient(app) as c:
        for path in ("/health", "/tasks", "/rota-que-nao-existe"):   # 200, 401 e 404
            h = c.get(path).headers
            assert h["x-content-type-options"] == "nosniff", path
            assert h["x-frame-options"] == "DENY", path
            assert h["referrer-policy"] == "no-referrer", path
        assert "strict-transport-security" not in c.get("/health").headers   # só em produção (HTTP local)


def test_hsts_only_in_production():
    from tests.test_fase17b_seguranca import BACKEND
    code = ("from fastapi.testclient import TestClient;from app.main import app\n"
            "with TestClient(app) as c: print(c.get('/health').headers.get('strict-transport-security'))")
    import tempfile
    env = {**os.environ, "STEADY_SKIP_DOTENV": "1", "DATABASE_URL": f"sqlite:///{tempfile.mkdtemp()}/h.db",
           "OWNER_EMAIL": "owner@example.com", "OWNER_PASSWORD": "test-password-123", "ADMIN_API_KEY": "",
           "APP_ENV": "production"}
    out = subprocess.run([os.sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True,
                         timeout=120, check=True).stdout.strip().splitlines()[-1]
    assert out.startswith("max-age=")


# ---- docker-compose.prod.yml ----
def test_prod_compose_never_publishes_database_or_backend():
    services = _compose()["services"]
    assert "ports" not in services["db"], "o banco não pode ser publicado"
    assert "ports" not in services["backend"], "só o proxy pode ser alcançado de fora"
    assert services["proxy"]["ports"] == ["80:80", "443:443"]


def test_prod_compose_production_settings():
    env = _compose()["services"]["backend"]["environment"]
    assert env["APP_ENV"] == "production"
    assert str(env["AUTH_COOKIE_SECURE"]).lower() == "true"


def test_prod_compose_requires_secrets_without_defaults():
    text = PROD.read_text(encoding="utf-8")
    for var in ("POSTGRES_PASSWORD", "OWNER_EMAIL", "OWNER_PASSWORD", "DOMAIN"):
        assert "${%s:?" % var in text, f"{var} deve ser obrigatória (sem valor padrão)"
    # nenhuma senha/chave embutida: toda variável sensível vem do .env
    for line in text.splitlines():
        if re.search(r"(PASSWORD|SECRET|KEY)\s*:", line) and not line.strip().startswith("#"):
            assert "${" in line, f"valor fixo em linha sensível: {line.strip()}"


def test_prod_compose_restart_and_healthchecks():
    services = _compose()["services"]
    for name in ("db", "backend", "proxy"):
        assert services[name]["restart"] == "unless-stopped"
    assert "healthcheck" in services["db"] and "healthcheck" in services["backend"]
    assert services["backend"]["depends_on"]["db"]["condition"] == "service_healthy"
    assert services["proxy"]["depends_on"]["backend"]["condition"] == "service_healthy"


def test_prod_compose_persists_data_in_volumes():
    c = _compose()
    assert any("/var/lib/postgresql/data" in v for v in c["services"]["db"]["volumes"])
    assert {"pgdata", "artifacts"} <= set(c["volumes"])


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker CLI ausente")
def test_prod_compose_validates_with_docker_cli():
    env = {**os.environ, "POSTGRES_PASSWORD": "x", "OWNER_EMAIL": "a@b.c", "OWNER_PASSWORD": "y" * 12,
           "DOMAIN": "localhost"}
    r = subprocess.run(["docker", "compose", "-f", str(PROD), "config", "-q"], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    env.pop("DOMAIN")
    assert subprocess.run(["docker", "compose", "-f", str(PROD), "config", "-q"], env=env,
                          capture_output=True, text=True).returncode != 0   # sem DOMAIN deve falhar


# ---- Caddyfile e backup.sh (conferência textual: o Caddy não rodou) ----
def test_caddyfile_rules():
    t = (ROOT / "deploy" / "Caddyfile").read_text(encoding="utf-8")
    assert "{$DOMAIN}" in t and "reverse_proxy backend:8000" in t
    assert "max_size 1MB" in t
    for h in ("Strict-Transport-Security", "X-Content-Type-Options", "X-Frame-Options"):
        assert h in t
    assert t.count("{") == t.count("}")


def test_backup_script_is_safe():
    p = ROOT / "deploy" / "backup.sh"
    t = p.read_text(encoding="utf-8")
    assert t.startswith("#!/usr/bin/env bash") and "set -euo pipefail" in t
    assert "umask 077" in t and "pg_restore --list" in t       # arquivo privado e verificado
    assert os.access(p, os.X_OK)
    # Caminho relativo + cwd: no Windows o "bash" do PATH costuma ser o do WSL, que não entende C:\...
    # Sem um bash que funcione (WSL sem distribuição, por exemplo), a checagem de sintaxe é pulada.
    if shutil.which("bash") and subprocess.run(["bash", "-c", "true"], capture_output=True).returncode == 0:
        assert subprocess.run(["bash", "-n", p.name], cwd=p.parent).returncode == 0


# ---- .env.example documenta as variáveis usadas pelo compose de produção ----
def test_env_example_documents_prod_variables():
    names = {l.split("=", 1)[0] for l in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
             if "=" in l and not l.startswith("#")}
    used = set(re.findall(r"\$\{([A-Z0-9_]+)", PROD.read_text(encoding="utf-8")))
    assert used - names == set(), f"faltam no .env.example: {sorted(used - names)}"
    # nenhum valor preenchido para segredos
    for l in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        if re.match(r"(.*PASSWORD|.*SECRET|.*TOKEN|ADMIN_API_KEY)=", l):
            assert l.split("=", 1)[1].strip() == "", l
