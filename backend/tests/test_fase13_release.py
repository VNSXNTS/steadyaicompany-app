"""Fase 13: guia PDF, revisão do PDF e pacote de entrega do Steady Payoff."""
import shutil
import zipfile

import pytest

from app.models.entities import Approval, Product, Task, TaskStatus
from app.services import agent_tools, ceo
from app.services.tasks import create_task, run_task

needs_office = pytest.mark.skipif(not (shutil.which("soffice") or shutil.which("libreoffice")),
                                  reason="LibreOffice ausente")


@pytest.fixture(autouse=True)
def artifacts(tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path / "artifacts"))
    return tmp_path / "artifacts"


def _run(db, agent, tool, **extra):
    t = create_task(db, agent, f"f13 {tool}", input={"tool": tool, **extra})
    run_task(db, t)
    return t


def _guide(db):
    t = _run(db, "product_creator", "steady_payoff_guide")
    assert t.status == TaskStatus.COMPLETED, t.error
    return t


def _review(db, g):
    return _run(db, "quality_guardian", "review_pdf", product_task_id=g.id)


def test_guide_is_a_real_pdf_with_sections_numbers_and_disclaimer(db, artifacts):
    g = _guide(db)
    rec = g.output["files"][0]
    assert rec["path"].endswith("Steady-Payoff-Guide.pdf") and len(rec["sha256"]) == 64
    pages, text = agent_tools._pdf_text(artifacts / rec["path"])
    assert pages >= 3
    e = agent_tools._expected()
    for must in agent_tools.GUIDE_SECTIONS + [agent_tools.GUIDE_DISCLAIMER, "EXAMPLE", e["target"],
                                              f"{e['months']:.1f}", agent_tools._money(e["total_debt"])]:
        assert must in text, must
    assert not [p for p in agent_tools.RISKY_PHRASES if p in text.lower()]


def test_review_pdf_approves_good_guide_with_all_checks_passing(db):
    res = _review(db, _guide(db)).output["result"]
    assert res["verdict"] == "approved", res["checks"]
    assert len(res["checks"]) == 8 and all(c["status"] == "pass" for c in res["checks"])


def test_review_pdf_rejects_tampered_file(db, artifacts):
    g = _guide(db)
    p = artifacts / g.output["files"][0]["path"]
    p.write_bytes(p.read_bytes() + b"x")
    res = _review(db, g).output["result"]
    assert res["verdict"] == "rejected"
    assert res["checks"][0]["status"] == "fail" and "SHA-256" in res["checks"][0]["detail"]


def _rewrite_guide(db, artifacts, g, mutate):
    """Troca o texto do guia, regenera o PDF com hash VÁLIDO e devolve a tarefa (a revisão tem de pegar pelo conteúdo)."""
    original = agent_tools._guide_paragraphs
    agent_tools._guide_paragraphs = lambda: mutate(original())
    try:
        agent_tools.steady_payoff_guide(db, g)
    finally:
        agent_tools._guide_paragraphs = original
    rec = agent_tools._file_record(artifacts / g.output["files"][0]["path"])
    g.output = {**g.output, "files": [rec]}
    db.commit()
    return g


def test_review_pdf_rejects_missing_disclaimer_wrong_number_and_risky_claim(db, artifacts):
    g = _guide(db)
    _rewrite_guide(db, artifacts, g, lambda secs: [
        (t, [x.replace(agent_tools.GUIDE_DISCLAIMER, "tool").replace("Total debt: $12,850.00", "Total debt: $1.00")
             + (" Guaranteed results, risk-free." if t == "Welcome" else "") for x in ps]) for t, ps in secs])
    res = _review(db, g).output["result"]
    failed = {c["name"] for c in res["checks"] if c["status"] == "fail"}
    assert res["verdict"] == "rejected"
    assert {"aviso de que não é aconselhamento financeiro", "números do exemplo batem com o cálculo independente",
            "sem frases de promessa/prova social"} <= failed


def test_review_pdf_rejects_missing_section_and_short_document(db, artifacts):
    g = _guide(db)
    _rewrite_guide(db, artifacts, g, lambda secs: [(t, ps) for t, ps in secs if t != "Worked example"][:2])
    failed = {c["name"] for c in _review(db, g).output["result"]["checks"] if c["status"] == "fail"}
    assert "todas as seções esperadas" in failed


def test_review_pdf_needs_a_completed_guide_task(db):
    t = _run(db, "quality_guardian", "review_pdf", product_task_id=999)
    assert t.status == TaskStatus.FAILED and "steady_payoff_guide" in t.error


def test_corrupt_pdf_is_rejected_not_crashing(db, artifacts):
    g = _guide(db)
    p = artifacts / g.output["files"][0]["path"]
    p.write_bytes(b"not a pdf")
    g.output = {**g.output, "files": [agent_tools._file_record(p)]}
    db.commit()
    res = _review(db, g).output["result"]
    assert res["verdict"] == "rejected" and any(c["name"] == "PDF legível" and c["status"] == "fail"
                                                 for c in res["checks"])


# ----------------------------------------------------------------------------------- pacote de entrega
def _full(db, monkeypatch=None):
    x = _run(db, "product_creator", "steady_payoff_xlsx")
    g = _guide(db)
    rx = _run(db, "quality_guardian", "review_xlsx", product_task_id=x.id)
    rg = _review(db, g)
    return x, g, rx, rg


def _bundle(db, x, g, rx, rg, **extra):
    return _run(db, "product_creator", "release_bundle", xlsx_task_id=x.id, guide_task_id=g.id,
                xlsx_review_task_id=rx.id, pdf_review_task_id=rg.id, **extra)


@needs_office
def test_bundle_contains_both_files_and_matching_checksums(db, artifacts):
    x, g, rx, rg = _full(db)
    assert rx.output["result"]["verdict"] == "approved"
    b = _bundle(db, x, g, rx, rg)
    assert b.status == TaskStatus.COMPLETED, b.error
    z = artifacts / b.output["files"][0]["path"]
    with zipfile.ZipFile(z) as zf:
        assert sorted(zf.namelist()) == ["CHECKSUMS.txt", "Steady-Payoff-Debt-Planner.xlsx", "Steady-Payoff-Guide.pdf"]
        import hashlib
        sums = dict(line.split("  ")[::-1] for line in zf.read("CHECKSUMS.txt").decode().splitlines())
        for name, h in sums.items():
            assert hashlib.sha256(zf.read(name)).hexdigest() == h
        assert sums["Steady-Payoff-Guide.pdf"] == g.output["files"][0]["sha256"]
        assert sums["Steady-Payoff-Debt-Planner.xlsx"] == x.output["files"][0]["sha256"]


def test_bundle_refuses_when_a_review_is_not_approved(db, monkeypatch):
    monkeypatch.setattr(agent_tools, "_recalculate", lambda p: None)  # revisão da planilha fica 'approved_with_gaps'
    x, g, rx, rg = _full(db)
    assert rx.output["result"]["verdict"] == "approved_with_gaps"
    b = _bundle(db, x, g, rx, rg)
    assert b.status == TaskStatus.FAILED and "planilha" in b.error and "approved" in b.error


def test_bundle_refuses_review_of_another_file(db, monkeypatch, artifacts):
    monkeypatch.setattr(agent_tools, "_recalculate", lambda p: None)
    monkeypatch.setattr(agent_tools, "_verdict", lambda checks, record: {
        "result": {"verdict": "approved", "checks": checks, "reviewed_file": record}, "notes": [], "files": []})
    x, g, rx, rg = _full(db)
    other = _rewrite_guide(db, artifacts, _guide(db),  # outro guia (conteúdo diferente): a revisão de g não vale
                           lambda secs: [(t, ps + ["Extra line."]) for t, ps in secs])
    b = _run(db, "product_creator", "release_bundle", xlsx_task_id=x.id, guide_task_id=other.id,
             xlsx_review_task_id=rx.id, pdf_review_task_id=rg.id)
    assert b.status == TaskStatus.FAILED and "outro arquivo" in b.error


def test_bundle_refuses_file_changed_after_approval(db, monkeypatch, artifacts):
    monkeypatch.setattr(agent_tools, "_recalculate", lambda p: None)
    monkeypatch.setattr(agent_tools, "_verdict", lambda checks, record: {
        "result": {"verdict": "approved", "checks": checks, "reviewed_file": record}, "notes": [], "files": []})
    x, g, rx, rg = _full(db)
    p = artifacts / g.output["files"][0]["path"]
    p.write_bytes(p.read_bytes() + b"x")  # mudou depois da revisão
    b = _bundle(db, x, g, rx, rg)
    assert b.status == TaskStatus.FAILED and "SHA-256" in b.error


def test_bundle_rejects_unknown_product(db, monkeypatch):
    monkeypatch.setattr(agent_tools, "_verdict", lambda checks, record: {
        "result": {"verdict": "approved", "checks": checks, "reviewed_file": record}, "notes": [], "files": []})
    x, g, rx, rg = _full(db)
    b = _bundle(db, x, g, rx, rg, product_id=999)
    assert b.status == TaskStatus.FAILED and "product_id" in b.error


# ----------------------------------------------------------------------------------------- roteiro + API
def test_release_pipeline_shape_has_no_risk_and_wires_steps(db):
    t = ceo.plan_goal(db, "Steady Payoff", "steady_payoff_release")
    assert len(t) == 5 and all(x.action is None for x in t)
    assert t[4].depends_on == [t[2].id, t[3].id]
    assert t[4].input["xlsx_task_id"] == t[0].id and t[4].input["guide_task_id"] == t[1].id
    assert t[4].input["xlsx_review_task_id"] == t[2].id and t[4].input["pdf_review_task_id"] == t[3].id


@needs_office
def test_release_pipeline_end_to_end_and_download_over_api(client, db, artifacts):
    p = Product(name="Steady Payoff", price_cents=1900)
    db.add(p); db.commit()
    assert client.get(f"/products/{p.id}/release").status_code == 404
    tasks = ceo.plan_goal(db, "Steady Payoff", "steady_payoff_release")
    tasks[4].input = {**tasks[4].input, "product_id": p.id}
    db.commit()
    ceo.run_until_blocked(db)
    assert all(db.get(Task, x.id).status == TaskStatus.COMPLETED for x in tasks), [db.get(Task, x.id).error for x in tasks]
    assert db.query(Approval).count() == 0
    r = client.get(f"/products/{p.id}/release")
    assert r.status_code == 200 and r.json()["download_url"] == f"/tasks/{tasks[4].id}/files/0"
    d = client.get(r.json()["download_url"])
    assert d.status_code == 200 and d.content[:2] == b"PK"
    db.refresh(p)
    assert p.status == "draft"  # empacotar não publica
    # arquivo adulterado: download recusado
    path = artifacts / r.json()["file"]["path"]
    path.write_bytes(path.read_bytes() + b"x")
    assert client.get(r.json()["download_url"]).status_code == 409


def test_release_endpoint_unknown_product_404(client):
    assert client.get("/products/999/release").status_code == 404


def test_review_pdf_rejects_short_document(db, monkeypatch):
    g = _guide(db)
    real = agent_tools._pdf_text
    monkeypatch.setattr(agent_tools, "_pdf_text", lambda p: (2, real(p)[1]))  # só o número de páginas muda
    failed = {c["name"] for c in _review(db, g).output["result"]["checks"] if c["status"] == "fail"}
    assert failed == {"tem pelo menos 3 páginas"}


def test_release_is_only_returned_for_the_product_it_was_built_for(client, db, monkeypatch):
    monkeypatch.setattr(agent_tools, "_verdict", lambda checks, record: {
        "result": {"verdict": "approved", "checks": checks, "reviewed_file": record}, "notes": [], "files": []})
    a, other = Product(name="A", price_cents=1900), Product(name="B", price_cents=1900)
    db.add_all([a, other]); db.commit()
    b = _bundle(db, *_full(db), product_id=a.id)
    assert b.status == TaskStatus.COMPLETED, b.error
    assert client.get(f"/products/{a.id}/release").json()["task_id"] == b.id
    assert client.get(f"/products/{other.id}/release").status_code == 404
