"""Fase 17: fluxos completos pela API, entrando só com login real (cookie), sem a chave de API.

Provedor de IA = mock (nenhum modelo é chamado). Não prova Ollama, Telegram, n8n nem Docker: ver docs/TESTES.md.
"""
import hashlib
import io
import shutil
import zipfile

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.main import app
from app.models.entities import AuditLog

needs_office = pytest.mark.skipif(not (shutil.which("soffice") or shutil.which("libreoffice")),
                                  reason="LibreOffice ausente")


@pytest.fixture(autouse=True)
def artifacts(tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path / "artifacts"))


@pytest.fixture()
def owner(db):
    """Cliente autenticado SÓ por cookie de sessão (a chave de API não é enviada)."""
    with TestClient(app) as c:
        r = c.post("/auth/login", json={"email": "owner@example.com", "password": "test-password"})
        assert r.status_code == 200
        assert "X-API-Key" not in c.headers and "x-api-key" not in c.headers
        # Fase 19: como o painel, devolve o token CSRF (do cookie legível) nos métodos que mudam estado.
        c.headers["X-CSRF-Token"] = c.cookies["steady_csrf"]
        yield c


def test_new_product_pipeline_stops_at_risky_step_until_the_owner_approves(owner, db):
    plan = owner.post("/ceo/plan", json={"goal": "Planner de dívidas para renda variável", "pipeline": "new_product"})
    assert plan.status_code == 201
    tasks = plan.json()
    assert len(tasks) == 10 and any(t["requires_approval"] for t in tasks)

    first = owner.post("/ceo/run-all").json()
    assert first, "a fila deveria ter avançado até o passo de risco"
    assert all(t["status"] == "completed" for t in first)
    pending = owner.get("/approvals").json()
    assert len(pending) == 1 and pending[0]["status"] == "pending"
    blocked = next(t for t in owner.get("/tasks", params={"status": "awaiting_approval"}).json())
    assert owner.post(f"/tasks/{blocked['id']}/run").status_code == 400      # não roda sem aprovar
    assert owner.post("/ceo/run-all").json() == []                            # fila parada: nada além do bloqueio

    # recusar mantém o passo parado; pedir alterações idem
    decided = owner.post(f"/approvals/{pending[0]['id']}/decide", json={"decision": "approved", "note": "ok"})
    assert decided.status_code == 200 and decided.json()["status"] == "approved"
    rest = owner.post("/ceo/run-all").json()
    final = {t["id"]: t["status"] for t in owner.get("/tasks").json()}
    assert len(final) == 10 and set(final.values()) == {"completed"}, final
    assert rest, "depois da aprovação o restante da fila deveria rodar"

    db.expire_all()
    actions = [a.action for a in db.query(AuditLog)]
    assert "login_success" in actions or any("login" in a for a in actions)
    assert any("approval" in a for a in actions)


def test_rejected_approval_keeps_the_pipeline_blocked(owner):
    owner.post("/ceo/plan", json={"goal": "Planner de dívidas para renda variável", "pipeline": "new_product"})
    owner.post("/ceo/run-all")
    appr = owner.get("/approvals").json()[0]
    assert owner.post(f"/approvals/{appr['id']}/decide", json={"decision": "rejected", "note": "não"}).status_code == 200
    owner.post("/ceo/run-all")
    statuses = [t["status"] for t in owner.get("/tasks").json()]
    assert "completed" not in [s for s in statuses if s == "awaiting_approval"]
    assert statuses.count("completed") < 10
    assert owner.get("/approvals").json() == []                              # nada pendente, nada reaberto sozinho


@needs_office
def test_steady_payoff_release_pipeline_makes_a_verifiable_bundle(owner):
    owner.post("/ceo/plan", json={"goal": "Steady Payoff", "pipeline": "steady_payoff_release"})
    ran = owner.post("/ceo/run-all").json()
    assert len(ran) == 5 and {t["status"] for t in ran} == {"completed"}, [(t["agent_key"], t["status"], t["error"]) for t in ran]
    bundle = next(t for t in ran if (t["output"] or {}).get("tool") == "release_bundle")
    dl = owner.get(f"/tasks/{bundle['id']}/files/0")
    assert dl.status_code == 200 and dl.headers["content-type"] == "application/zip"
    assert hashlib.sha256(dl.content).hexdigest() == bundle["output"]["files"][0]["sha256"]
    names = zipfile.ZipFile(io.BytesIO(dl.content)).namelist()
    assert sorted(n.split("/")[-1] for n in names) == ["CHECKSUMS.txt", "Steady-Payoff-Debt-Planner.xlsx",
                                                       "Steady-Payoff-Guide.pdf"]
    assert owner.get(f"/tasks/{bundle['id']}/files/9").status_code == 404
    with TestClient(app) as anon:
        assert anon.get(f"/tasks/{bundle['id']}/files/0").status_code == 401   # sem login não baixa


def test_finance_flow_to_report_exports_and_logout(owner):
    p = owner.post("/products", json={"name": "Steady Payoff", "niche": "debt", "description": "d", "price_cents": 1900}).json()
    assert owner.post("/sales", json={"product_id": p["id"], "gross_cents": 1900, "fee_cents": 100,
                                      "refunded_cents": 0}).status_code == 201
    assert owner.post("/expenses", json={"category": "tools", "description": "domínio", "amount_cents": 500}).status_code == 201
    assert owner.post("/sales", json={"gross_cents": 100, "fee_cents": 90, "refunded_cents": 20}).status_code == 400

    d = owner.get("/dashboard").json()
    rep = owner.get("/reports/summary", params={"start": "2000-01-01", "end": "2000-12-31"}).json()
    assert rep["sales_count"] == 0                                              # fora do período: vazio, não inventado
    today = owner.get("/reports/summary").json()
    assert today["net_revenue_cents"] == d["net_revenue_cents"] == 1800 and today["profit_cents"] == 1300
    pdf = owner.get("/reports/export.pdf")
    assert pdf.content[:5] == b"%PDF-" and "18,00" in "\n".join(pg.extract_text() for pg in PdfReader(io.BytesIO(pdf.content)).pages)
    assert owner.get("/reports/export.csv", params={"kind": "sales"}).content.startswith(b"\xef\xbb\xbf")

    token = owner.cookies.get("steady_session")
    assert token
    assert owner.post("/auth/logout").status_code == 200
    for path in ("/dashboard", "/reports/summary", "/reports/export.pdf", "/tasks"):
        assert owner.get(path).status_code == 401, path                         # o navegador largou o cookie
    # o servidor também invalidou: reaproveitar o cookie antigo (roubado, por exemplo) não funciona mais
    with TestClient(app) as thief:
        thief.cookies.set("steady_session", token)
        for path in ("/dashboard", "/reports/export.pdf"):
            assert thief.get(path).status_code == 401, path
