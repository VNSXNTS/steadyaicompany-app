import mimetypes
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import require_admin
from app.database.session import get_db
from app.models.entities import Agent, Approval, Expense, Experiment, Product, Sale, Task, TaskLog, TaskStatus
from app.schemas import schemas as s
from app.services import agent_tools, ceo, communication, costs, experiments, metrics, policy, reports
from app.services.llm import get_provider
from app.services.tasks import TaskError, audit, create_task, decide_approval, run_task

router = APIRouter(dependencies=[Depends(require_admin)])


def _bad(exc: TaskError):
    raise HTTPException(400, str(exc))


# ---- agentes ----
@router.get("/agents", response_model=list[s.AgentOut])
def list_agents(db: Session = Depends(get_db)):
    return db.scalars(select(Agent).order_by(Agent.key)).all()


@router.post("/agents/{key}/{action}", response_model=s.AgentOut)
def set_agent_status(key: str, action: str, db: Session = Depends(get_db)):
    if action not in ("pause", "activate"):
        raise HTTPException(404, "Ação inválida (use pause ou activate)")
    agent = db.get(Agent, key)
    if agent is None:
        raise HTTPException(404, "Agente não encontrado")
    agent.status = "paused" if action == "pause" else "active"
    audit(db, "admin", f"agent_{action}", {"agent": key})
    db.commit()
    return agent


# ---- ferramentas, roteiros e arquivos (painel) ----
@router.get("/agent-tools")
def get_agent_tools():
    return agent_tools.list_tools()


@router.get("/ceo/pipelines")
def get_pipelines():
    return [{"key": k, "label": ceo.PIPELINE_LABELS.get(k, k),
             "steps": [{"agent_key": st[0], "risky": policy.is_risky(st[3])} for st in steps],
             "uses_tools": any(len(st) > 4 and "tool" in st[4] for st in steps),
             "params": list(ceo.PIPELINE_PARAMS.get(k, ()))}
            for k, steps in ceo.PIPELINES.items()]


@router.get("/products/{product_id}/release")
def product_release(product_id: int, db: Session = Depends(get_db)):
    """Pacote de entrega mais recente ligado ao produto (tarefa release_bundle concluída com input.product_id).
    Devolve só o caminho de download autenticado; o arquivo é conferido por SHA-256 ao baixar."""
    if db.get(Product, product_id) is None:
        raise HTTPException(404, "Produto não encontrado")
    tasks = db.scalars(select(Task).where(Task.agent_key == "product_creator", Task.status == TaskStatus.COMPLETED)
                       .order_by(Task.id.desc())).all()
    for t in tasks:
        out = t.output or {}
        if out.get("tool") == "release_bundle" and (t.input or {}).get("product_id") == product_id and out.get("files"):
            rec = out["files"][0]
            return {"product_id": product_id, "task_id": t.id, "file": rec,
                    "download_url": f"/tasks/{t.id}/files/0", "members": (out.get("result") or {}).get("members", [])}
    raise HTTPException(404, "Nenhum pacote de entrega aprovado para este produto")


@router.post("/products/{product_id}/release", response_model=list[s.TaskOut], status_code=201)
def build_product_release(product_id: int, db: Session = Depends(get_db)):
    """Gera planilha + guia, revisa os dois e monta o pacote ligado ao produto. Não publica nem envia nada."""
    if db.get(Product, product_id) is None:
        raise HTTPException(404, "Produto não encontrado")
    try:
        return ceo.build_release(db, product_id)
    except TaskError as e:
        _bad(e)


@router.get("/tasks/{task_id}/files/{index}")
def download_task_file(task_id: int, index: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    files = ((task.output or {}).get("files") or []) if task else []
    if not 0 <= index < len(files):
        raise HTTPException(404, "Arquivo não encontrado")
    try:
        path = agent_tools.resolve_artifact(files[index])
    except agent_tools.ToolError as e:
        raise HTTPException(409, str(e)) from e
    return FileResponse(path, filename=path.name, media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream")


# ---- comunicação entre agentes ----
@router.post("/agent-messages", response_model=s.MessageOut, status_code=201)
def post_message(body: s.MessageIn, db: Session = Depends(get_db)):
    try:
        return communication.send_message(db, body.from_agent, body.to_agent, body.subject, body.body,
                                          task_id=body.task_id, parent_id=body.parent_id, actor="admin")
    except TaskError as e:
        _bad(e)


@router.post("/handoffs", response_model=s.MessageOut, status_code=201)
def post_handoff(body: s.HandoffIn, db: Session = Depends(get_db)):
    try:
        return communication.handoff(db, body.from_task_id, body.to_agent, body.description, subject=body.subject,
                                     input=body.input, priority=body.priority, actor="admin")
    except TaskError as e:
        _bad(e)


@router.get("/agent-messages", response_model=list[s.MessageOut])
def list_agent_messages(agent: str | None = None, task_id: int | None = None, kind: str | None = None,
                        limit: int = 100, db: Session = Depends(get_db)):
    return communication.list_messages(db, agent=agent, task_id=task_id, kind=kind, limit=limit)


# ---- tarefas ----
@router.post("/tasks", response_model=s.TaskOut, status_code=201)
def post_task(body: s.TaskCreate, db: Session = Depends(get_db)):
    try:
        return create_task(db, body.agent_key, body.description, priority=body.priority,
                           action=body.action, depends_on=body.depends_on, input=body.input,
                           due_at=body.due_at, actor="admin")
    except TaskError as e:
        _bad(e)


@router.get("/tasks", response_model=list[s.TaskOut])
def list_tasks(status: str | None = None, agent_key: str | None = None,
               db: Session = Depends(get_db)):
    q = select(Task).order_by(Task.id.desc())
    if status:
        q = q.where(Task.status == status)
    if agent_key:
        q = q.where(Task.agent_key == agent_key)
    return db.scalars(q).all()


@router.get("/tasks/{task_id}", response_model=s.TaskOut)
def get_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(404, "Tarefa não encontrada")
    return task


@router.get("/tasks/{task_id}/logs", response_model=list[s.TaskLogOut])
def task_logs(task_id: int, db: Session = Depends(get_db)):
    return db.scalars(select(TaskLog).where(TaskLog.task_id == task_id).order_by(TaskLog.id)).all()


@router.post("/tasks/{task_id}/run", response_model=s.TaskOut)
def run_one(task_id: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(404, "Tarefa não encontrada")
    try:
        return run_task(db, task)
    except TaskError as e:
        _bad(e)


@router.post("/tasks/{task_id}/cancel", response_model=s.TaskOut)
def cancel_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(404, "Tarefa não encontrada")
    if task.status in ("completed", "cancelled"):
        raise HTTPException(400, f"Tarefa já está {task.status}")
    task.status = "cancelled"
    for ap in db.scalars(select(Approval).where(Approval.task_id == task.id, Approval.status == "pending")):
        ap.status, ap.decision_note, ap.decided_at = "rejected", "Tarefa cancelada", datetime.now(timezone.utc)
    audit(db, "admin", "task_cancelled", {"task_id": task.id})
    db.commit()
    return task


# ---- CEO ----
@router.post("/ceo/plan", response_model=list[s.TaskOut], status_code=201)
def ceo_plan(body: s.GoalIn, db: Session = Depends(get_db)):
    try:
        return ceo.plan_goal(db, body.goal, body.pipeline, body.priority, body.params)
    except TaskError as e:
        _bad(e)


@router.post("/ceo/run-next", response_model=s.TaskOut | None)
def ceo_run_next(db: Session = Depends(get_db)):
    return ceo.run_next(db)


@router.post("/ceo/run-all", response_model=list[s.TaskOut])
def ceo_run_all(db: Session = Depends(get_db)):
    return ceo.run_until_blocked(db)


@router.get("/ceo/report")
def ceo_report(db: Session = Depends(get_db)):
    return ceo.executive_report(db)


# ---- aprovações ----
@router.get("/approvals", response_model=list[s.ApprovalOut])
def list_approvals(status: str | None = "pending", db: Session = Depends(get_db)):
    q = select(Approval).order_by(Approval.id.desc())
    if status:
        q = q.where(Approval.status == status)
    return db.scalars(q).all()


@router.post("/approvals/{approval_id}/decide", response_model=s.ApprovalOut)
def decide(approval_id: int, body: s.DecisionIn, db: Session = Depends(get_db)):
    try:
        return decide_approval(db, approval_id, body.decision, body.note)
    except TaskError as e:
        _bad(e)


# ---- produtos ----
@router.post("/products", response_model=s.ProductOut, status_code=201)
def post_product(body: s.ProductIn, db: Session = Depends(get_db)):
    p = Product(**body.model_dump())
    db.add(p)
    audit(db, "admin", "product_created", {"name": body.name})
    db.commit()
    return p


@router.get("/products", response_model=list[s.ProductOut])
def list_products(db: Session = Depends(get_db)):
    return db.scalars(select(Product).order_by(Product.id)).all()


@router.post("/products/{product_id}/publish", response_model=s.ApprovalOut, status_code=202)
def request_publish(product_id: int, db: Session = Depends(get_db)):
    """Pede aprovação para publicar. O produto só vira 'published' depois de aprovado."""
    p = db.get(Product, product_id)
    if p is None:
        raise HTTPException(404, "Produto não encontrado")
    if p.status == "published":
        raise HTTPException(400, "Produto já publicado")
    approval = Approval(
        action="publish_commercial_change",
        details={"product_id": p.id, "product": p.name, "price_cents": p.price_cents},
        consequences="Publica o produto para venda ao público.",
    )
    p.status = "in_review"
    db.add(approval)
    audit(db, "admin", "publish_requested", {"product_id": p.id})
    db.commit()
    return approval


# ---- financeiro (registros feitos pelo proprietário; agentes não gastam) ----
@router.post("/sales", status_code=201)
def post_sale(body: s.SaleIn, db: Session = Depends(get_db)):
    if body.fee_cents + body.refunded_cents > body.gross_cents:
        raise HTTPException(400, "Taxas + reembolsos não podem passar do valor bruto")
    sale = Sale(**body.model_dump())
    db.add(sale)
    db.commit()
    return {"id": sale.id}


@router.post("/expenses", status_code=201)
def post_expense(body: s.ExpenseIn, db: Session = Depends(get_db)):
    e = Expense(**body.model_dump())
    db.add(e)
    audit(db, "admin", "expense_recorded", body.model_dump())
    db.commit()
    return {"id": e.id}


# ---- experimentos de validação de oferta (o sistema não gasta: o proprietário registra gasto e vendas) ----
def _experiment(db: Session, experiment_id: int) -> Experiment:
    exp = db.get(Experiment, experiment_id)
    if exp is None:
        raise HTTPException(404, "Experimento não encontrado")
    return exp


def _experiment_out(db: Session, exp: Experiment) -> s.ExperimentOut:
    out = s.ExperimentOut.model_validate(exp)
    out.metrics = experiments.metrics(db, exp)
    return out


@router.post("/experiments", response_model=s.ExperimentOut, status_code=201)
def post_experiment(body: s.ExperimentIn, db: Session = Depends(get_db)):
    if body.product_id is not None and db.get(Product, body.product_id) is None:
        raise HTTPException(404, "Produto não encontrado")
    exp = Experiment(**body.model_dump())
    db.add(exp)
    db.flush()
    audit(db, "admin", "experiment_created", {"experiment_id": exp.id, "budget_cap_cents": exp.budget_cap_cents})
    db.commit()
    return _experiment_out(db, exp)


@router.get("/experiments", response_model=list[s.ExperimentOut])
def list_experiments(db: Session = Depends(get_db)):
    return [_experiment_out(db, e) for e in db.scalars(select(Experiment).order_by(Experiment.id.desc()))]


@router.get("/experiments/launch-checklist")
def get_launch_checklist():
    return {"items": experiments.LAUNCH_CHECKLIST, "min_creative_angles": experiments.MIN_CREATIVE_ANGLES}


@router.get("/experiments/{experiment_id}", response_model=s.ExperimentOut)
def get_experiment(experiment_id: int, db: Session = Depends(get_db)):
    return _experiment_out(db, _experiment(db, experiment_id))


@router.put("/experiments/{experiment_id}/launch-plan", response_model=s.ExperimentOut)
def put_launch_plan(experiment_id: int, body: s.LaunchPlanIn, db: Session = Depends(get_db)):
    """Ângulos de criativo e checklist atestado pelo proprietário. Só em rascunho: depois de pedir aprovação,
    o plano aprovado não muda. O sistema não verifica o checklist no mundo real."""
    exp = _experiment(db, experiment_id)
    if exp.status != "draft":
        raise HTTPException(409, f"O plano de lançamento só muda em rascunho (status atual: {exp.status})")
    unknown = set(body.checklist) - set(experiments.LAUNCH_CHECKLIST)
    if unknown:
        raise HTTPException(422, f"Itens de checklist desconhecidos: {sorted(unknown)}")
    exp.creative_angles = [a.model_dump() for a in body.creative_angles]
    exp.launch_checklist = {k: bool(v) for k, v in body.checklist.items()}
    audit(db, "admin", "experiment_launch_plan_updated",
          {"experiment_id": exp.id, "angles": len(exp.creative_angles),
           "checklist_done": sum(exp.launch_checklist.values())})
    db.commit()
    return _experiment_out(db, exp)


@router.post("/experiments/{experiment_id}/scale", response_model=s.ExperimentOut, status_code=201)
def scale_experiment(experiment_id: int, body: s.ExperimentScaleIn, db: Session = Depends(get_db)):
    """Cria a etapa de escala (rascunho) a partir de um experimento VALIDADO. Não gasta nada: precisa de
    checklist novo e de nova aprovação, como qualquer experimento."""
    parent = _experiment(db, experiment_id)
    try:
        child = experiments.create_scale_stage(db, parent, **body.model_dump())
    except experiments.ExperimentError as e:
        raise HTTPException(409, str(e))
    audit(db, "admin", "experiment_scale_created",
          {"experiment_id": child.id, "parent_experiment_id": parent.id, "budget_cap_cents": child.budget_cap_cents})
    db.commit()
    return _experiment_out(db, child)


@router.post("/experiments/{experiment_id}/request-approval", response_model=s.ApprovalOut, status_code=202)
def request_experiment_approval(experiment_id: int, db: Session = Depends(get_db)):
    """Pede aprovação para o teste começar. Sem aprovação o experimento não autoriza nenhum gasto."""
    exp = _experiment(db, experiment_id)
    try:
        experiments.assert_can_request_approval(db, exp)
    except experiments.ExperimentError as e:
        raise HTTPException(409, str(e))
    details, consequences = experiments.request_approval_details(exp)
    approval = Approval(action="activate_campaign", details=details, consequences=consequences)
    exp.status = "pending_approval"
    db.add(approval)
    audit(db, "admin", "experiment_approval_requested", {"experiment_id": exp.id})
    db.commit()
    return approval


@router.post("/experiments/{experiment_id}/spend", status_code=201)
def post_experiment_spend(experiment_id: int, body: s.ExperimentSpendIn, db: Session = Depends(get_db)):
    exp = _experiment(db, experiment_id)
    if exp.status == "closed":
        raise HTTPException(409, "Experimento encerrado: não aceita novos registros")
    e = Expense(category="ads", description=body.note or f"Experimento #{exp.id}: {exp.name}",
                amount_cents=body.amount_cents, experiment_id=exp.id)
    db.add(e)
    audit(db, "admin", "experiment_spend_recorded", {"experiment_id": exp.id, "amount_cents": body.amount_cents})
    db.commit()
    return {"id": e.id, "metrics": experiments.metrics(db, exp)}


@router.post("/experiments/{experiment_id}/sales", status_code=201)
def post_experiment_sale(experiment_id: int, body: s.ExperimentSaleIn, db: Session = Depends(get_db)):
    exp = _experiment(db, experiment_id)
    if exp.status == "closed":
        raise HTTPException(409, "Experimento encerrado: não aceita novos registros")
    if body.fee_cents + body.refunded_cents > body.gross_cents:
        raise HTTPException(400, "Taxas + reembolsos não podem passar do valor bruto")
    sale = Sale(product_id=exp.product_id, experiment_id=exp.id, **body.model_dump())
    db.add(sale)
    db.commit()
    return {"id": sale.id, "metrics": experiments.metrics(db, exp)}


@router.post("/experiments/{experiment_id}/close", response_model=s.ExperimentOut)
def close_experiment(experiment_id: int, body: s.ExperimentCloseIn, db: Session = Depends(get_db)):
    exp = _experiment(db, experiment_id)
    try:
        experiments.close(db, exp, body.outcome, body.note)
    except experiments.ExperimentError as e:
        raise HTTPException(409, str(e))
    audit(db, "admin", "experiment_closed", {"experiment_id": exp.id, "outcome": body.outcome})
    db.commit()
    return _experiment_out(db, exp)


@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db)):
    return metrics.dashboard(db)


@router.get("/dashboard/series")
def get_series(days: int = 30, db: Session = Depends(get_db)):
    return metrics.series(db, days)


def _period(start: date | None, end: date | None) -> tuple[date, date]:
    d0, d1 = reports.month_range()
    return start or d0, end or d1


@router.get("/reports/summary")
def report_summary(start: date | None = None, end: date | None = None, db: Session = Depends(get_db)):
    """Resumo financeiro do período (padrão: mês corrente, em UTC)."""
    a, b = _period(start, end)
    try:
        return reports.build_summary(db, a, b)
    except reports.ReportError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/reports/export.csv")
def report_csv(kind: str = "summary", start: date | None = None, end: date | None = None,
               db: Session = Depends(get_db)):
    a, b = _period(start, end)
    try:
        data = reports.build_csv(db, kind, a, b)
    except reports.ReportError as e:
        raise HTTPException(400, str(e)) from e
    audit(db, "admin", "report_exported", {"format": "csv", "kind": kind, "start": str(a), "end": str(b)})
    db.commit()
    return Response(data, media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="steady-{kind}-{a}_{b}.csv"', "Cache-Control": "no-store"})


@router.get("/reports/export.pdf")
def report_pdf(start: date | None = None, end: date | None = None, db: Session = Depends(get_db)):
    a, b = _period(start, end)
    try:
        data = reports.build_pdf(db, a, b)
    except reports.ReportError as e:
        raise HTTPException(400, str(e)) from e
    audit(db, "admin", "report_exported", {"format": "pdf", "start": str(a), "end": str(b)})
    db.commit()
    return Response(data, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="steady-relatorio-{a}_{b}.pdf"', "Cache-Control": "no-store"})


@router.get("/agents-stats")
def agents_stats(db: Session = Depends(get_db)):
    return metrics.agent_stats(db)


# ---- custos de IA, provedores e configuração (somente leitura) ----
@router.get("/costs")
def get_costs(db: Session = Depends(get_db)):
    return costs.summary(db)


@router.get("/providers/status")
def provider_status():
    """Verifica o provedor de IA configurado agora. Não consome tokens."""
    try:
        provider = get_provider()
    except ValueError as exc:
        return {"provider": get_settings().llm_provider, "ok": False, "detail": str(exc), "model": ""}
    ok, detail = provider.check()
    return {"provider": provider.name, "model": provider.model, "ok": ok, "detail": detail,
            "paid": provider.paid}


def _telegram_state(st) -> str:
    if not st.telegram_bot_token:
        return "desligado (sem TELEGRAM_BOT_TOKEN)"
    if not st.telegram_allowed_user_ids:
        return "token configurado, mas sem usuários autorizados: o bot ignora todos"
    return f"configurado ({len(st.telegram_allowed_user_ids)} usuário(s) autorizado(s)); rode o bot: python -m app.services.telegram_bot"


def _paid_state(key: str, model: str, in_price: float, out_price: float) -> str:
    """Só diz o que está configurado, nunca o valor da chave. Não prova que o serviço responde."""
    missing = [n for n, ok in (("chave", bool(key)), ("modelo", bool(model)), ("preços", in_price > 0 and out_price > 0))
               if not ok]
    base = "implementado; " + ("configuração completa, ainda não testado contra o serviço" if not missing
                               else "faltam " + ", ".join(missing))
    return base + "; só roda com orçamento mensal maior que zero"


def _redact_url(url: str) -> str:
    """Tira usuário/senha e query da URL antes de mostrá-la (um proxy autenticado poderia ter credenciais nela)."""
    from urllib.parse import urlsplit, urlunsplit
    p = urlsplit(url)
    host = p.hostname or ""
    if p.port:
        host += f":{p.port}"
    return urlunsplit((p.scheme, host, p.path, "", "")) if host else "(URL inválida)"


@router.get("/settings")
def get_app_settings():
    """Configuração atual, sem segredos. Para alterar, edite as variáveis de ambiente e reinicie."""
    st = get_settings()
    return {
        "llm_provider": st.llm_provider,
        "ollama_url": _redact_url(st.ollama_url),
        "ollama_model": st.ollama_model,
        "llm_fallback_provider": st.llm_fallback_provider or None,
        "max_task_attempts": st.max_task_attempts,
        "ai_monthly_budget_usd": st.ai_monthly_budget_usd,
        "database_dialect": st.database_url.split(":", 1)[0].split("+", 1)[0],
        "admin_key_configured": bool(st.admin_api_key),
        "owner_account_configured": bool(st.owner_email and st.owner_password),
        "integrations": {
            "telegram": _telegram_state(st),
            "n8n": "workflow de mineração pronto para importar; webhooks do backend não implementados",
            "claude": _paid_state(st.anthropic_api_key, st.anthropic_model, st.anthropic_input_usd_per_mtok,
                                  st.anthropic_output_usd_per_mtok),
            "gemini": _paid_state(st.gemini_api_key, st.gemini_model, st.gemini_input_usd_per_mtok,
                                  st.gemini_output_usd_per_mtok),
        },
    }
