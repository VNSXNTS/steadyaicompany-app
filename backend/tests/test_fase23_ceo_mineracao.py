"""Fase 23: o CEO roda a sequência low ticket (mineração → concepção → triagem → eleição) com servidores falsos."""
import httpx
import pytest
from sqlalchemy import select

from app.models.entities import Approval, TaskStatus
from app.services import ceo, low_ticket_coleta
from app.services.tasks import TaskError, decide_approval

from tests.test_fase21_coleta import (PAGE, FakeLLM, _ad, _apify_env, _apify_ok, _llm_reply, fake_http,  # noqa: F401
                                      public_dns)


def _plan(db, **params):
    return ceo.plan_goal(db, "guias visuais", "low_ticket_mining", params={"terms": ["guia visual"], **params})


def test_plan_builds_chain_and_waits_for_approval(db):
    tasks = _plan(db, candidates=3)
    assert len(tasks) == 1 + 3 + 3 + 1
    mining, extractions, triages, election = tasks[0], tasks[1:4], tasks[4:7], tasks[7]
    assert mining.status == TaskStatus.AWAITING_APPROVAL and mining.action == "spend_money"
    assert mining.input["terms"] == ["guia visual"] and mining.input["country"] == "BR" and mining.input["top"] == 3
    assert [t.input["candidate"] for t in extractions] == [0, 1, 2]
    assert all(t.input["mining_task_id"] == mining.id and t.depends_on == [mining.id] for t in extractions)
    assert [t.input["extraction_task_id"] for t in triages] == [t.id for t in extractions]
    assert election.input["triage_task_ids"] == [t.id for t in triages]
    assert sorted(election.depends_on) == sorted(t.id for t in triages)
    # Sem aprovação, nada roda (a mineração gasta crédito do Apify).
    assert ceo.run_until_blocked(db) == []


@pytest.mark.parametrize("params", [{}, {"terms": []}, {"terms": ["a"] * 7}, {"terms": [" "]},
                                    {"terms": ["a"], "candidates": 1}, {"terms": ["a"], "candidates": 6},
                                    {"terms": ["a"], "candidates": True}, {"terms": ["a"], "country": "br"}])
def test_plan_rejects_bad_params(db, params):
    with pytest.raises(TaskError):
        ceo.plan_goal(db, "x y z", "low_ticket_mining", params=params)


def test_other_pipelines_ignore_params(db):
    assert len(ceo.plan_goal(db, "Steady Payoff", "steady_payoff_build", params={"terms": ["a"]})) == 4


def test_whole_chain_runs_after_approval(db, fake_http, monkeypatch, public_dns):
    _apify_env(monkeypatch)
    calls, routes = fake_http
    # Página 1: 6 anúncios há 40 dias; página 2: 1 anúncio, sem link https; página 3: 5 anúncios há 20 dias.
    ads = ([_ad("1", n, 40) for n in range(6)] + [{**_ad("2", 0, 3), "linkUrl": "http://loja2.com/x"}]
           + [_ad("3", n, 20) for n in range(5)])
    _apify_ok(routes, ads)
    routes["https://loja1.com/"] = lambda r: httpx.Response(200, html=PAGE)
    routes["https://loja3.com/"] = lambda r: httpx.Response(200, html=PAGE)
    llm = FakeLLM(_llm_reply())
    monkeypatch.setattr(low_ticket_coleta, "local_llm", lambda: llm)

    tasks = _plan(db, candidates=3)
    approval = db.scalars(select(Approval).where(Approval.task_id == tasks[0].id)).one()
    decide_approval(db, approval.id, "approved", "teste")
    ran = ceo.run_until_blocked(db)
    assert [t.status for t in tasks] == [TaskStatus.COMPLETED] * 8 and len(ran) == 8
    names = [c["page_name"] for c in tasks[0].output["result"]["candidates"]]
    assert names == ["Página 1", "Página 3", "Página 2"]
    assert tasks[3].output["result"]["skipped"] is True  # Página 2 sem https: pulada, sem chamar o modelo
    assert len(llm.prompts) == 2
    verdicts = [t.output["result"]["verdict"] for t in tasks[4:7]]
    # Página ativa e visualizações não vêm da Biblioteca: as boas ficam em INVESTIGAR, nunca MANTER sozinhas.
    assert verdicts == ["INVESTIGAR", "INVESTIGAR", "DESCARTAR"]
    el = tasks[7].output["result"]
    assert el["suggested"]["name"] == "Página 1" and el["decision"] is None


def test_chain_stops_when_mining_is_rejected(db):
    tasks = _plan(db)
    approval = db.scalars(select(Approval).where(Approval.task_id == tasks[0].id)).one()
    decide_approval(db, approval.id, "rejected", "não gastar")
    assert tasks[0].status == TaskStatus.CANCELLED and ceo.run_until_blocked(db) == []


def test_fewer_candidates_than_planned_are_skipped(db, fake_http, monkeypatch, public_dns):
    _apify_env(monkeypatch)
    _apify_ok(fake_http[1], [_ad("1", n, 40) for n in range(6)])
    fake_http[1]["https://loja1.com/"] = lambda r: httpx.Response(200, html=PAGE)
    monkeypatch.setattr(low_ticket_coleta, "local_llm", lambda: FakeLLM(_llm_reply()))
    tasks = _plan(db, candidates=2)
    decide_approval(db, db.scalars(select(Approval).where(Approval.task_id == tasks[0].id)).one().id, "approved")
    ceo.run_until_blocked(db)
    assert tasks[2].output["result"]["skipped"] is True and tasks[2].output["result"]["name"] is None
    assert tasks[4].output["result"]["verdict"] == "DESCARTAR"
    assert tasks[5].output["result"]["suggested"]["name"] == "Página 1"


def test_tools_refuse_wrong_upstream_task(db):
    other = ceo.plan_goal(db, "Steady Payoff", "steady_payoff_build")[0]
    from tests.test_fase20_low_ticket import _run
    t = _run(db, "concept_analyst", "concept_extraction", mining_task_id=other.id, candidate=0)
    assert t.status == TaskStatus.FAILED and "ad_library_mining" in t.error
    t = _run(db, "concept_analyst", "offer_triage", extraction_task_id=other.id)
    assert t.status == TaskStatus.FAILED and "concept_extraction" in t.error


def test_pipeline_listed_with_params(client):
    d = {p["key"]: p for p in client.get("/ceo/pipelines").json()}
    lt = d["low_ticket_mining"]
    assert lt["params"] == ["terms"] and lt["steps"][0]["risky"] is True and lt["uses_tools"] is True
    assert d["steady_payoff_build"]["params"] == []


def test_plan_endpoint_passes_params(client):
    r = client.post("/ceo/plan", json={"goal": "guias visuais", "pipeline": "low_ticket_mining",
                                       "params": {"terms": ["guia visual", "mapa"], "candidates": 2}})
    assert r.status_code == 201 and len(r.json()) == 6
    assert client.post("/ceo/plan", json={"goal": "guias visuais", "pipeline": "low_ticket_mining"}).status_code == 400
