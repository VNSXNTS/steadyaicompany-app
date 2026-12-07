"""CEO Agent: delega tarefas aos especialistas e gera o relatório executivo.

Nesta versão o CEO segue um roteiro fixo (sem decidir com IA). Ele cria tarefas
encadeadas por dependência e nunca executa o trabalho dos especialistas.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import Agent, Approval, Product, Task, TaskStatus
from app.services.tasks import TaskError, audit, create_task, next_runnable, run_task
from app.services.llm import LLMProvider

# (agente, descrição, índices das etapas das quais depende, ação de risco)
NEW_PRODUCT_PIPELINE = [
    ("market_hunter", "Pesquisar dores e sinais de demanda do público para: {goal}", [], None),
    ("competitor_analyst", "Analisar ofertas, preços, bônus e posicionamento dos concorrentes para: {goal}", [0], None),
    ("strategy", "Avaliar a oportunidade, riscos, custos e nível de confiança; recomendar produto para: {goal}", [0, 1], None),
    ("product_architect", "Definir estrutura, módulos, formato e especificação do produto para: {goal}", [2], None),
    ("product_creator", "Produzir os arquivos do produto (rascunho em ambiente de teste) para: {goal}", [3], None),
    ("quality_guardian", "Revisar os arquivos contra os critérios de aprovação; barrar se incompleto: {goal}", [4], None),
    ("creative_director", "Criar rascunhos de conceitos, roteiros e textos de anúncio (sem publicar) para: {goal}", [5], None),
    ("growth_strategist", "Planejar canais, funil e orçamento de teste para: {goal}", [5], None),
    ("sales_manager", "Preparar revisão da página de vendas e plano de acompanhamento de conversão para: {goal}", [6, 7], None),
    ("growth_strategist", "Publicar anúncios pagos para: {goal}", [8], "publish_paid_ads"),
]

# Roteiro com FERRAMENTAS reais (sem IA, rede nem custo): gera a planilha Steady Payoff, manda o Quality
# Guardian revisá-la e fecha com os números registrados. Itens: (agente, descrição, dependências, ação, entrada
# extra). "$step:N" na entrada vira o id da tarefa da etapa N. Não há etapa de risco: nada é publicado nem gasto.
STEADY_PAYOFF_BUILD_PIPELINE = [
    ("product_creator", "Gerar a planilha Steady Payoff (dados de exemplo identificados) para: {goal}", [], None,
     {"tool": "steady_payoff_xlsx"}),
    ("quality_guardian", "Revisar a planilha gerada: hash, fórmulas, recálculo e valores para: {goal}", [0], None,
     {"tool": "review_xlsx", "product_task_id": "$step:0"}),
    ("sales_manager", "Relatório de vendas e reembolsos registrados para: {goal}", [1], None,
     {"tool": "sales_report"}),
    ("cfo", "Resumo financeiro registrado (receita líquida, lucro) para: {goal}", [1], None,
     {"tool": "financial_summary"}),
]

# Fase 13: planilha + guia PDF, as duas revisões e o pacote de entrega. Só vai para o pacote o que as duas revisões
# aprovaram. Sem etapa de risco: nada é publicado, enviado a cliente nem gasto.
STEADY_PAYOFF_RELEASE_PIPELINE = [
    ("product_creator", "Gerar a planilha Steady Payoff para: {goal}", [], None, {"tool": "steady_payoff_xlsx"}),
    ("product_creator", "Gerar o guia em PDF do Steady Payoff para: {goal}", [], None,
     {"tool": "steady_payoff_guide"}),
    ("quality_guardian", "Revisar a planilha (hash, fórmulas, recálculo, valores) para: {goal}", [0], None,
     {"tool": "review_xlsx", "product_task_id": "$step:0"}),
    ("quality_guardian", "Revisar o guia PDF (seções, avisos, números, frases proibidas) para: {goal}", [1], None,
     {"tool": "review_pdf", "product_task_id": "$step:1"}),
    ("product_creator", "Montar o pacote de entrega (planilha + guia + checksums) para: {goal}", [2, 3], None,
     {"tool": "release_bundle", "xlsx_task_id": "$step:0", "guide_task_id": "$step:1",
      "xlsx_review_task_id": "$step:2", "pdf_review_task_id": "$step:3"}),
]


def low_ticket_mining_pipeline(n: int = 3) -> list:
    """Fase 23: mineração → concepção de cada candidata (Ollama) → triagem → eleição sugerida.

    A mineração gasta crédito do Apify, então é marcada como `spend_money` e espera a sua aprovação. A escolha final
    (chosen_task_id + justification) continua sendo sua: o roteiro só deixa a eleição com a sugestão.
    """
    steps = [("market_hunter", "Minerar ofertas na Biblioteca de Anúncios para: {goal}", [], "spend_money",
              {"tool": "ad_library_mining", "terms": "$param:terms", "country": "$param:country", "top": n})]
    for k in range(n):
        steps.append(("concept_analyst", f"Ler a página da candidata {k + 1} e preencher a concepção para: {{goal}}",
                      [0], None, {"tool": "concept_extraction", "mining_task_id": "$step:0", "candidate": k}))
    for k in range(n):
        steps.append(("concept_analyst", f"Triagem da candidata {k + 1} para: {{goal}}", [1 + k], None,
                      {"tool": "offer_triage", "extraction_task_id": f"$step:{1 + k}"}))
    steps.append(("concept_analyst", "Comparar as triagens e sugerir uma oferta para: {goal}",
                  list(range(1 + n, 1 + 2 * n)), None,
                  {"tool": "offer_election", "triage_task_ids": [f"$step:{1 + n + k}" for k in range(n)]}))
    return steps


PIPELINE_PARAMS = {"low_ticket_mining": ("terms",), "steady_payoff_release": ("product_id",)}

PIPELINES = {"new_product": NEW_PRODUCT_PIPELINE, "steady_payoff_build": STEADY_PAYOFF_BUILD_PIPELINE,
             "steady_payoff_release": STEADY_PAYOFF_RELEASE_PIPELINE,
             "low_ticket_mining": low_ticket_mining_pipeline(3)}
PIPELINE_LABELS = {
    "new_product": "Novo produto (agentes com IA; a última etapa, anúncio pago, para e pede sua aprovação)",
    "steady_payoff_build": "Steady Payoff: gerar e revisar a planilha (ferramentas, sem IA, sem custo, sem risco)",
    "steady_payoff_release": "Steady Payoff: planilha + guia PDF, duas revisões e pacote de entrega (ferramentas, "
                             "sem IA, sem custo, sem risco)",
    "low_ticket_mining": "Low ticket: minerar, ler as páginas, triar e sugerir uma oferta (a mineração gasta "
                         "crédito do Apify e pede sua aprovação; a escolha final é sua)",
}


def _params_for(pipeline: str, params: dict | None) -> tuple[list, dict]:
    params = dict(params or {})
    if pipeline == "steady_payoff_release":
        return _release_steps(params)
    if pipeline != "low_ticket_mining":
        return PIPELINES[pipeline], params
    terms = params.get("terms")
    if (not isinstance(terms, list) or not 1 <= len(terms) <= 6
            or any(not isinstance(t, str) or not t.strip() for t in terms)):
        raise TaskError("Informe params.terms: de 1 a 6 termos de busca")
    n = params.get("candidates", 3)
    if isinstance(n, bool) or not isinstance(n, int) or not 2 <= n <= 5:
        raise TaskError("params.candidates deve ser inteiro de 2 a 5")
    country = params.get("country", "BR")
    if not isinstance(country, str) or len(country) != 2 or not country.isupper():
        raise TaskError("params.country deve ter 2 letras maiúsculas (ex.: BR)")
    return low_ticket_mining_pipeline(n), {"terms": [t.strip() for t in terms], "country": country}


def _release_steps(params: dict) -> tuple[list, dict]:
    """Pacote do Steady Payoff; com params.product_id o pacote fica ligado ao produto (GET /products/{id}/release)."""
    pid = params.get("product_id")
    if pid is None:
        return STEADY_PAYOFF_RELEASE_PIPELINE, {}
    if isinstance(pid, bool) or not isinstance(pid, int) or pid < 1:
        raise TaskError("params.product_id deve ser o número de um produto")
    steps = list(STEADY_PAYOFF_RELEASE_PIPELINE)
    last = steps[-1]
    steps[-1] = (*last[:4], {**last[4], "product_id": "$param:product_id"})
    return steps, {"product_id": pid}


def _resolve(v, created: list, params: dict):
    if isinstance(v, list):
        return [_resolve(x, created, params) for x in v]
    if isinstance(v, str) and v.startswith("$step:"):
        return created[int(v.split(":")[1])].id
    if isinstance(v, str) and v.startswith("$param:"):
        return params[v.split(":")[1]]
    return v


def plan_goal(db: Session, goal: str, pipeline: str = "new_product", priority: int = 3,
              params: dict | None = None) -> list[Task]:
    if pipeline not in PIPELINES:
        raise TaskError(f"Roteiro desconhecido: {pipeline}")
    if not goal.strip():
        raise TaskError("O objetivo não pode ser vazio")
    steps, params = _params_for(pipeline, params)
    if "product_id" in params and db.get(Product, params["product_id"]) is None:
        raise TaskError("Produto não encontrado")
    created: list[Task] = []
    for step in steps:
        agent_key, template, dep_idx, action = step[:4]
        extra = {k: _resolve(v, created, params) for k, v in (step[4] if len(step) > 4 else {}).items()}
        task = create_task(
            db, agent_key, template.format(goal=goal.strip()),
            priority=priority, action=action,
            depends_on=[created[i].id for i in dep_idx],
            input={"goal": goal.strip(), "pipeline": pipeline, **extra},
            actor="ceo",
        )
        created.append(task)
    audit(db, "ceo", "goal_planned", {"goal": goal, "tasks": [t.id for t in created]})
    db.commit()
    return created


def run_next(db: Session, provider: LLMProvider | None = None) -> Task | None:
    task = next_runnable(db)
    if task is None:
        return None
    return run_task(db, task, provider)


def build_release(db: Session, product_id: int) -> list[Task]:
    """Gera e roda, em ordem, o pacote do Steady Payoff ligado ao produto. Só ferramentas: sem IA, custo nem
    etapa de risco. Para na primeira etapa que falhar; as seguintes ficam pendentes e aparecem em Tarefas."""
    product = db.get(Product, product_id)
    if product is None:
        raise TaskError("Produto não encontrado")
    tasks = plan_goal(db, f"pacote de entrega do produto #{product.id} ({product.name})",
                      "steady_payoff_release", params={"product_id": product.id})
    for t in tasks:
        db.refresh(t)
        if t.status != TaskStatus.PENDING:
            break
        run_task(db, t)
        if t.status != TaskStatus.COMPLETED:
            break
    return tasks


def run_until_blocked(db: Session, provider: LLMProvider | None = None, limit: int = 50) -> list[Task]:
    """Roda tarefas prontas até não restar nenhuma (ou o limite). Para nas aprovações."""
    ran = []
    for _ in range(limit):
        try:
            task = run_next(db, provider)
        except TaskError:  # ex.: orçamento de IA não autorizado. Para aqui; o resto segue pendente.
            break
        if task is None:
            break
        ran.append(task)
    return ran


def executive_report(db: Session) -> dict:
    counts = dict(db.execute(select(Task.status, func.count()).group_by(Task.status)).all())
    pending_approvals = db.scalar(
        select(func.count()).select_from(Approval).where(Approval.status == "pending")) or 0
    failed = db.scalars(select(Task).where(Task.status == TaskStatus.FAILED)).all()
    blocked = db.scalars(
        select(Task).where(Task.status == TaskStatus.PENDING)
    ).all()
    paused = [a.key for a in db.scalars(select(Agent).where(Agent.status == "paused"))]
    reviews = [t for t in db.scalars(select(Task).where(Task.status == TaskStatus.COMPLETED,
                                                        Task.agent_key == "quality_guardian")).all()
               if ((t.output or {}).get("result") or {}).get("verdict")]
    rejected = [t.id for t in reviews if t.output["result"]["verdict"] == "rejected"]
    with_gaps = [t.id for t in reviews if t.output["result"]["verdict"] == "approved_with_gaps"]
    return {
        "tasks_by_status": {s: counts.get(s, 0) for s in TaskStatus.ALL},
        "pending_approvals": pending_approvals,
        "failed_tasks": [{"id": t.id, "agent": t.agent_key, "error": t.error} for t in failed],
        "waiting_tasks": len(blocked),
        "paused_agents": paused,
        "quality_rejected_tasks": rejected,  # revisão do Quality Guardian que barrou o produto
        "quality_gap_tasks": with_gaps,  # aprovado, mas com verificações que não puderam rodar
        "attention_needed": bool(failed or pending_approvals or paused or rejected or with_gaps),
    }
