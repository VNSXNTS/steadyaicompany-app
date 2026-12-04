"""Fase 17: segurança e lacunas de comportamento que a cobertura de linhas não prova.

Regra nº 3 do projeto: ação de risco SEMPRE exige aprovação, e quem cria a tarefa não pode desligar isso.
"""
import re

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.entities import Approval, Task
from app.services import policy

RISKY_VARIANTS = ["spend_money", "SPEND_MONEY", "Spend_Money", " spend_money", "spend_money ", "\tspend_money\n",
                  "spend-money", "spend money", "Publish_Paid_Ads", "ISSUE-REFUND", "Delete Data"]


# ---- política de aprovação ----
@pytest.mark.parametrize("action", RISKY_VARIANTS)
def test_risky_action_cannot_escape_approval_by_spelling(client, db, action):
    r = client.post("/tasks", json={"agent_key": "cfo", "description": "tarefa de teste", "action": action})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["requires_approval"] is True and body["status"] == "awaiting_approval"
    appr = db.query(Approval).filter(Approval.task_id == body["id"]).one()
    assert appr.status == "pending" and appr.action in policy.RISKY_ACTIONS  # grava o nome canônico
    # e não dá para executar sem aprovar
    assert client.post(f"/tasks/{body['id']}/run").status_code == 400


@pytest.mark.parametrize("action", [None, "", "   ", "write_report", "spend", "spend_money_later", "xspend_money"])
def test_non_risky_or_unknown_action_is_not_flagged(action):
    assert policy.is_risky(action) is False


def test_normalize_is_stable_and_consequences_use_it():
    assert policy.normalize("  Spend-Money ") == "spend_money"
    assert policy.normalize(None) is None
    assert policy.consequences_for("SPEND_MONEY") == policy.RISKY_ACTIONS["spend_money"]
    assert policy.consequences_for("algo_desconhecido") == "Ação sujeita a aprovação."


def test_every_registered_risky_action_requires_approval(client):
    for action in policy.RISKY_ACTIONS:
        r = client.post("/tasks", json={"agent_key": "cfo", "description": "tarefa de teste", "action": action}).json()
        assert r["requires_approval"] is True and r["status"] == "awaiting_approval", action


def test_creator_cannot_turn_approval_off_with_flag(client):
    r = client.post("/tasks", json={"agent_key": "cfo", "description": "tarefa de teste", "action": "spend_money",
                                    "requires_approval": False})
    assert r.status_code == 201 and r.json()["requires_approval"] is True


# ---- toda rota (exceto as públicas) exige autenticação ----
# /auth/logout é público de propósito: sair com a sessão já expirada tem que funcionar (e só apaga a sessão do próprio cookie).
PUBLIC = {("GET", "/health"), ("POST", "/auth/login"), ("POST", "/auth/logout")}
WEBHOOK_PREFIX = "/webhooks"  # têm segredo próprio (testado em test_webhooks.py)


def _routes():
    """Rotas da API lidas do esquema OpenAPI (esta versão do FastAPI embrulha os routers incluídos)."""
    for path, item in app.openapi()["paths"].items():
        for method in item:
            if method.upper() in ("GET", "POST", "PUT", "PATCH", "DELETE"):
                yield method.upper(), path


def test_every_private_route_rejects_anonymous_requests():
    checked, failures = 0, []
    with TestClient(app, raise_server_exceptions=False) as anon:
        for method, path in _routes():
            if (method, path) in PUBLIC or path.startswith(WEBHOOK_PREFIX):
                continue
            url = re.sub(r"\{[^}]+\}", "1", path)
            resp = anon.request(method, url)
            checked += 1
            if resp.status_code not in (401, 403):
                failures.append((method, path, resp.status_code))
    expected = sum(1 for m, p in _routes() if (m, p) not in PUBLIC and not p.startswith(WEBHOOK_PREFIX))
    assert checked == expected >= 40, f"varridas {checked} de {expected}: a varredura quebrou?"
    assert failures == [], f"rotas sem autenticação: {failures}"


def test_webhooks_reject_requests_without_the_secret():
    with TestClient(app, raise_server_exceptions=False) as anon:
        for method, path in _routes():
            if path.startswith(WEBHOOK_PREFIX):
                url = re.sub(r"\{[^}]+\}", "1", path)
                assert anon.request(method, url).status_code in (401, 403, 503), (method, path)


def test_wrong_api_key_and_garbage_cookie_are_rejected(client):
    with TestClient(app) as anon:
        assert anon.get("/tasks", headers={"X-API-Key": "errada"}).status_code == 401
        assert anon.get("/tasks", headers={"X-API-Key": ""}).status_code == 401
        anon.cookies.set("steady_session", "lixo")
        assert anon.get("/tasks").status_code == 401


# ---- lacunas de comportamento nas rotas ----
def test_task_lookup_filters_and_404s(client):
    a = client.post("/tasks", json={"agent_key": "cfo", "description": "tarefa a"}).json()
    client.post("/tasks", json={"agent_key": "product_creator", "description": "tarefa b"})
    assert {t["id"] for t in client.get("/tasks", params={"agent_key": "cfo"}).json()} == {a["id"]}
    assert client.get("/tasks", params={"status": "pending"}).json()
    assert client.get("/tasks", params={"status": "completed"}).json() == []
    assert client.get("/tasks/99999").status_code == 404
    assert client.post("/tasks/99999/run").status_code == 404
    assert client.post("/tasks/99999/cancel").status_code == 404


def test_cancel_rules(client):
    t = client.post("/tasks", json={"agent_key": "cfo", "description": "tarefa a"}).json()
    assert client.post(f"/tasks/{t['id']}/cancel").json()["status"] == "cancelled"
    assert client.post(f"/tasks/{t['id']}/cancel").status_code == 400  # já cancelada


def test_invalid_task_inputs_are_rejected(client):
    assert client.post("/tasks", json={"agent_key": "nao_existe", "description": "tarefa de teste"}).status_code == 400
    assert client.post("/tasks", json={"agent_key": "cfo", "description": "tarefa de teste", "priority": 9}).status_code in (400, 422)
    assert client.post("/tasks", json={"agent_key": "cfo", "description": "tarefa de teste", "depends_on": [99999]}).status_code == 400


def test_approval_decision_validation(client):
    t = client.post("/tasks", json={"agent_key": "cfo", "description": "tarefa de teste", "action": "spend_money"}).json()
    appr = client.get("/approvals").json()[0]
    assert client.post(f"/approvals/{appr['id']}/decide", json={"decision": "talvez"}).status_code in (400, 422)
    assert client.post("/approvals/99999/decide", json={"decision": "approved"}).status_code in (400, 404)
    ok = client.post(f"/approvals/{appr['id']}/decide", json={"decision": "rejected", "note": "não"})
    assert ok.status_code == 200
    again = client.post(f"/approvals/{appr['id']}/decide", json={"decision": "approved"})
    assert again.status_code == 400  # decisão já tomada não pode ser trocada
    assert client.get(f"/tasks/{t['id']}").json()["status"] != "completed"


def test_publish_product_rules(client, db):
    assert client.post("/products/99999/publish").status_code == 404
    p = client.post("/products", json={"name": "P", "niche": "n", "description": "d", "price_cents": 100}).json()
    r = client.post(f"/products/{p['id']}/publish")
    assert r.status_code == 202 and r.json()["action"] == "publish_commercial_change"
    from app.models.entities import Product
    db.get(Product, p["id"]).status = "published"; db.commit()
    assert client.post(f"/products/{p['id']}/publish").status_code == 400


def test_experiments_list_empty_and_ceo_run_next_without_work(client):
    assert client.get("/experiments").json() == []
    assert client.post("/ceo/run-next").json() is None


def test_health_reports_degraded_when_database_is_down(client, monkeypatch):
    from app import main

    class Boom:
        def connect(self):
            raise RuntimeError("banco fora")

    monkeypatch.setattr(main, "engine", Boom())  # o app já subiu (client): só a checagem usa o engine falso
    body = client.get("/health").json()
    assert body["status"] == "degraded" and body["database"] == "unavailable"
    assert "banco fora" not in str(body)  # não vaza o erro interno


def test_anonymous_logout_is_harmless_and_does_not_touch_other_sessions(client, db):
    from app.models.entities import AuthSession
    with TestClient(app) as owner:
        assert owner.post("/auth/login", json={"email": "owner@example.com", "password": "test-password"}).status_code == 200
        before = db.query(AuthSession).count()
        assert before >= 1
        with TestClient(app) as anon:
            assert anon.post("/auth/logout").status_code == 200
            anon.cookies.set("steady_session", "token-inventado")
            assert anon.post("/auth/logout").status_code == 200
        db.expire_all()
        assert db.query(AuthSession).count() == before          # a sessão do dono segue de pé
        assert owner.get("/tasks").status_code == 200
        owner.post("/auth/logout")
        assert owner.get("/tasks").status_code == 401           # o logout do dono invalida de verdade
