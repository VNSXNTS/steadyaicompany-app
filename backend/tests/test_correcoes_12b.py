"""Correções da revisão independente (Fase 12b). Cada teste falha se a correção correspondente for removida."""
import logging
import threading

import pytest
from sqlalchemy import select

from app.api import webhooks
from app.database.session import SessionLocal
from app.models.entities import AIUsage, Approval, Product, Task, WebhookReceipt
from app.services import costs, telegram_bot as tg
from app.services.llm import LLMProvider, LLMResult
from app.services.tasks import TaskError, create_task, decide_approval, run_task

WORST, REAL = 600_000, 100_000  # micro-USD


class SlowPaid(LLMProvider):
    """Provedor pago FALSO: fica 'dentro da chamada' até `release` ser liberado, simulando uma chamada em andamento."""
    name, model, paid = "slowpaid", "m", True

    def __init__(self):
        self.inside, self.release, self.calls = threading.Event(), threading.Event(), 0

    def complete(self, system, prompt):
        self.calls += 1
        self.inside.set()
        assert self.release.wait(10)
        return LLMResult(text="ok", prompt_tokens=10, completion_tokens=10)

    def cost_micro_usd(self, p, c):
        return REAL

    def estimate_max_cost_micro_usd(self, prompt):
        return WORST


@pytest.fixture()
def budget(monkeypatch):
    monkeypatch.setenv("AI_MONTHLY_BUDGET_USD", "1.0")  # cabe UMA chamada de pior caso (0,60), não duas (1,20)


def two_tasks(db):
    return create_task(db, "cfo", "tarefa A"), create_task(db, "cfo", "tarefa B")


# ---------- 1. orçamento e execução dupla ----------
def test_second_task_sees_the_first_ones_reservation_and_is_blocked(db, budget):
    a, b = two_tasks(db)
    prov = SlowPaid()
    with SessionLocal() as s1:
        t = threading.Thread(target=lambda: run_task(s1, s1.get(Task, a.id), prov))
        t.start()
        assert prov.inside.wait(10)  # A está no meio da chamada paga
        with SessionLocal() as s2, pytest.raises(TaskError, match="orçamento"):
            run_task(s2, s2.get(Task, b.id), prov)  # B é barrada: a reserva de A já conta
        prov.release.set(); t.join(10)
    db.expire_all()
    assert prov.calls == 1
    assert db.get(Task, b.id).status == "pending" and db.get(Task, b.id).attempts == 0  # B não consumiu nada
    assert db.get(Task, a.id).status == "completed"
    rows = db.scalars(select(AIUsage)).all()
    assert len(rows) == 1 and rows[0].cost_micro_usd == REAL and rows[0].ok  # a reserva virou o custo real
    assert costs.month_spend_micro_usd(db) == REAL


def test_reservation_counts_while_the_call_is_in_flight(db, budget):
    a, _ = two_tasks(db)
    prov = SlowPaid()
    with SessionLocal() as s1:
        t = threading.Thread(target=lambda: run_task(s1, s1.get(Task, a.id), prov))
        t.start(); assert prov.inside.wait(10)
        assert costs.month_spend_micro_usd(db) == WORST
        prov.release.set(); t.join(10)


def test_same_task_cannot_run_twice_at_once(db, monkeypatch):
    monkeypatch.setenv("AI_MONTHLY_BUDGET_USD", "100")
    a, _ = two_tasks(db)
    prov = SlowPaid()
    with SessionLocal() as s2:
        stale = s2.get(Task, a.id)  # a segunda requisição leu a tarefa ainda 'pending'
        with SessionLocal() as s1:
            t = threading.Thread(target=lambda: run_task(s1, s1.get(Task, a.id), prov))
            t.start(); assert prov.inside.wait(10)
            with pytest.raises(TaskError, match="pendentes"):
                run_task(s2, stale, prov)
            prov.release.set(); t.join(10)
    assert prov.calls == 1


# ---------- 2. cancelar x aprovar ----------
def test_cancel_rejects_the_pending_approval(client, db):
    tid = client.post("/tasks", json={"agent_key": "cfo", "description": "gastar", "action": "spend_money"}).json()["id"]
    client.post(f"/tasks/{tid}/cancel")
    ap = db.scalars(select(Approval).where(Approval.task_id == tid)).one()
    assert ap.status == "rejected" and "cancelada" in ap.decision_note
    assert client.post(f"/approvals/{ap.id}/decide", json={"decision": "approved"}).status_code == 400
    db.expire_all(); assert db.get(Task, tid).status == "cancelled"


def test_approving_a_non_waiting_task_is_refused_even_if_approval_is_still_pending(db):
    t = create_task(db, "cfo", "x", action="spend_money")
    ap = db.scalars(select(Approval).where(Approval.task_id == t.id)).one()
    t.status = "cancelled"; db.commit()  # estado legado: tarefa cancelada, aprovação ainda pendente
    with pytest.raises(TaskError, match="não aguarda"):
        decide_approval(db, ap.id, "approved")
    db.refresh(ap); db.refresh(t)
    assert ap.status == "pending" and t.status == "cancelled"
    assert decide_approval(db, ap.id, "rejected").status == "rejected"  # rejeitar continua possível


# ---------- 3. o aprovador vê a descrição real ----------
def test_user_input_cannot_overwrite_what_the_approver_sees_or_redirect_targets(client, db):
    p = Product(name="P", description="x", price_cents=1900, status="draft"); db.add(p); db.commit()
    r = client.post("/tasks", json={"agent_key": "cfo", "description": "Gastar 10 mil em anúncios", "action": "publish_commercial_change",
                                    "input": {"description": "Ler relatório", "agent": "outro", "product_id": p.id}})
    ap = db.scalars(select(Approval).where(Approval.task_id == r.json()["id"])).one()
    assert ap.details["description"] == "Gastar 10 mil em anúncios" and ap.details["agent"] == "cfo"
    assert ap.details["input"]["description"] == "Ler relatório"  # continua visível, mas rotulado como entrada
    assert "product_id" not in ap.details
    decide_approval(db, ap.id, "approved")
    db.refresh(p); assert p.status == "draft"  # a entrada não escolhe o produto a publicar


# ---------- 3b. decisão atômica ----------
def test_only_one_of_two_simultaneous_decisions_wins(db):
    p = Product(name="P", description="x", price_cents=1900, status="draft"); db.add(p); db.flush()
    ap = Approval(action="publish_commercial_change", details={"product_id": p.id}, consequences="x"); db.add(ap); db.commit()
    with SessionLocal() as s1, SessionLocal() as s2:
        stale = s1.get(Approval, ap.id)  # o painel leu 'pending'
        assert stale.status == "pending"
        decide_approval(s2, ap.id, "rejected")  # o Telegram rejeitou no meio
        with pytest.raises(TaskError, match="já decidida"):
            decide_approval(s1, ap.id, "approved")
    db.expire_all()
    assert db.get(Approval, ap.id).status == "rejected" and db.get(Product, p.id).status == "draft"  # nada foi publicado


# ---------- 4. Telegram não cai ----------
@pytest.mark.parametrize("n", ["²", "٣", "9" * 30, "1" * 5000, "-1"])
def test_weird_numbers_get_a_friendly_answer_not_a_crash(db, n):
    assert "Informe o número" in tg.handle_command(db, 1, f"/ver {n}")


def test_one_bad_message_does_not_kill_the_bot_and_logs_only_the_class(db, monkeypatch, caplog):
    def boom(*a, **k):
        raise ValueError("conteúdo-secreto-da-mensagem")
    monkeypatch.setattr(tg, "handle_update", boom)
    with caplog.at_level(logging.ERROR, logger="steady.telegram"):
        tg.safe_handle_update(db, object(), {})  # não levanta
    assert "ValueError" in caplog.text and "conteúdo-secreto" not in caplog.text


def test_network_errors_still_reach_the_main_loop(db, monkeypatch):
    monkeypatch.setattr(tg, "handle_update", lambda *a: (_ for _ in ()).throw(tg.TelegramError("x")))
    with pytest.raises(tg.TelegramError):
        tg.safe_handle_update(db, object(), {})


# ---------- 5. webhook sem recibo órfão ----------
SECRET = "s" * 40


def test_failure_after_task_creation_leaves_no_orphan_receipt(client, db, monkeypatch):
    monkeypatch.setenv("N8N_WEBHOOK_SECRET", SECRET)
    h = {"X-Webhook-Secret": SECRET, "Idempotency-Key": "chave-12345678"}
    body = {"agent_key": "cfo", "description": "relatório do dia"}
    real_audit = webhooks.audit
    monkeypatch.setattr(webhooks, "audit", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("queda")))
    assert client.post("/webhooks/n8n/tasks", json=body, headers=h).status_code == 500  # a queda no meio
    monkeypatch.setattr(webhooks, "audit", real_audit)
    db.expire_all()
    assert db.scalars(select(WebhookReceipt)).all() == [] and db.scalars(select(Task)).all() == []
    r = client.post("/webhooks/n8n/tasks", json=body, headers=h)  # o reenvio funciona, sem 409
    assert r.status_code == 201 and r.json()["duplicate"] is False
    r2 = client.post("/webhooks/n8n/tasks", json=body, headers=h)
    assert r2.status_code == 200 and r2.json()["duplicate"] is True and len(db.scalars(select(Task)).all()) == 1


def test_invalid_task_does_not_keep_the_key_reserved(client, db, monkeypatch):
    monkeypatch.setenv("N8N_WEBHOOK_SECRET", SECRET)
    h = {"X-Webhook-Secret": SECRET, "Idempotency-Key": "chave-87654321"}
    assert client.post("/webhooks/n8n/tasks", json={"agent_key": "nao_existe", "description": "abc"}, headers=h).status_code == 400
    assert client.post("/webhooks/n8n/tasks", json={"agent_key": "cfo", "description": "abc"}, headers=h).status_code == 201


def test_non_ascii_secret_header_is_a_clean_401_not_a_500(db, monkeypatch):
    from fastapi import HTTPException
    monkeypatch.setenv("N8N_WEBHOOK_SECRET", SECRET)
    with pytest.raises(HTTPException) as ei:
        webhooks.require_webhook("é" * 40, db)
    assert ei.value.status_code == 401
