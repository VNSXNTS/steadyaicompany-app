"""Fase 25: pacote do Steady Payoff ligado a um produto, pela API e pelo painel."""
import shutil
import zipfile

import pytest

from app.models.entities import Product, TaskStatus
from app.services import agent_tools, ceo
from app.services.tasks import TaskError

needs_office = pytest.mark.skipif(not (shutil.which("soffice") or shutil.which("libreoffice")),
                                  reason="LibreOffice ausente")


@pytest.fixture(autouse=True)
def artifacts(tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path / "artifacts"))
    return tmp_path / "artifacts"


def _product(db, name="Steady Payoff"):
    p = Product(name=name, niche="debt payoff", description="Planner", price_cents=1900)
    db.add(p)
    db.commit()
    return p


def test_release_pipeline_links_bundle_step_to_product(db):
    p = _product(db)
    tasks = ceo.plan_goal(db, "pacote", "steady_payoff_release", params={"product_id": p.id})
    assert len(tasks) == 5
    assert tasks[-1].input["tool"] == "release_bundle" and tasks[-1].input["product_id"] == p.id
    assert all("product_id" not in t.input for t in tasks[:-1])


def test_release_pipeline_without_product_keeps_old_shape(db):
    tasks = ceo.plan_goal(db, "pacote", "steady_payoff_release")
    assert "product_id" not in tasks[-1].input


@pytest.mark.parametrize("bad", [0, -1, "3", True, 1.5])
def test_release_pipeline_rejects_bad_product_id(db, bad):
    _product(db)  # produto nº 1 existe: o erro tem de vir da validação, não da busca
    with pytest.raises(TaskError, match="deve ser o número"):
        ceo.plan_goal(db, "pacote", "steady_payoff_release", params={"product_id": bad})


def test_release_pipeline_rejects_missing_product(db):
    with pytest.raises(TaskError, match="Produto não encontrado"):
        ceo.plan_goal(db, "pacote", "steady_payoff_release", params={"product_id": 999})


def test_pipelines_endpoint_lists_product_id_param(client):
    r = client.get("/ceo/pipelines")
    rel = next(p for p in r.json() if p["key"] == "steady_payoff_release")
    assert rel["params"] == ["product_id"]


@needs_office
def test_build_release_runs_all_steps_and_links_bundle(db, artifacts):
    p = _product(db)
    tasks = ceo.build_release(db, p.id)
    assert [t.status for t in tasks] == [TaskStatus.COMPLETED] * 5, [t.error for t in tasks]
    rec = tasks[-1].output["files"][0]
    with zipfile.ZipFile(artifacts / rec["path"]) as z:
        names = z.namelist()
    assert any(n.endswith(".xlsx") for n in names) and any(n.endswith(".pdf") for n in names)
    assert "CHECKSUMS.txt" in names
    assert agent_tools.resolve_artifact(rec).exists()


def test_build_release_stops_at_first_failure(db, monkeypatch):
    p = _product(db)

    def boom(db_, task):
        raise agent_tools.ToolError("falha de propósito")
    monkeypatch.setitem(agent_tools.TOOLS, ("product_creator", "steady_payoff_xlsx"), boom)
    tasks = ceo.build_release(db, p.id)
    assert tasks[0].status == TaskStatus.FAILED
    assert tasks[1].status == TaskStatus.PENDING  # não roda o resto depois da falha
    assert all(t.status == TaskStatus.PENDING for t in tasks[2:])


@needs_office
def test_api_build_then_get_release_and_download(client, db):
    p = _product(db)
    r = client.post(f"/products/{p.id}/release")
    assert r.status_code == 201, r.text
    assert [t["status"] for t in r.json()] == ["completed"] * 5
    g = client.get(f"/products/{p.id}/release")
    assert g.status_code == 200
    body = g.json()
    assert body["download_url"] == f"/tasks/{body['task_id']}/files/0"
    d = client.get(body["download_url"])
    assert d.status_code == 200 and d.content[:2] == b"PK"
    assert db.get(Product, p.id).status == "draft"  # empacotar não publica


def test_api_build_release_unknown_product(client):
    assert client.post("/products/999/release").status_code == 404


def test_api_build_release_requires_login(db):
    from fastapi.testclient import TestClient
    from app.main import app
    p = _product(db)
    with TestClient(app) as anon:
        assert anon.post(f"/products/{p.id}/release").status_code in (401, 403)
