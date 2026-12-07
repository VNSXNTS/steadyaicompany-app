"""Fase 20: agentes do método low ticket (curso "A Rota do Low Ticket"), por regras, sem IA, rede nem custo.

- concept_analyst / offer_triage: confere os 9 elementos da concepção, as 10 características do low ticket e os
  sinais de tração informados; estima o investimento pelo CPM de referência; decide MANTER, INVESTIGAR ou DESCARTAR.
- concept_analyst / offer_election: compara de 2 a 5 triagens já concluídas e indica uma oferta; a escolha final e a
  justificativa são do proprietário.
- adjacency_modeler / adjacency_check: compara a concepção de referência com a nova e diz se a modelagem ficou
  próxima (adjacente), se é cópia ou se passou do ponto, e se o meio declarado bate com o que mudou.
- offer_builder / launch_kit: gera o kit de lançamento (prompts de produto, copy e mockups + checklist de checkout)
  em Markdown, preenchido com a concepção modelada.
- campaign_planner / campaign_plan: gera o esqueleto dos 3 criativos (dor, desejo, resultado), os links com UTM e o
  checklist de Meta + UTMify; confere os ganchos contra frases de promessa garantida.
- route_scout / saturation_check (Fase 20b, Aula 4): diz se a ideia é "mais do mesmo" ou uma rota alternativa, a
  partir das ofertas parecidas que você encontrou e dos critérios de escolha do curso.
- need_validator / real_need_check (Fase 20b, Aula 5): confere se a concepção tem necessidade real e motivo de
  compra (a pessoa já faz aquilo, tem dificuldade, hoje procura conteúdo solto) e a urgência de uma data sazonal.

Nada aqui busca ofertas na internet, publica anúncio ou gasta dinheiro. Os números de corte (10 mil visualizações,
7 dias, 5 anúncios, CPM de R$ 30) vêm do curso e são heurísticas, não regras de mercado nem prova de venda.
"""
import re
import unicodedata
from datetime import date
from urllib.parse import urlencode, urlsplit, urlunsplit

from sqlalchemy.orm import Session

from app.models.entities import Task, TaskStatus
from app.services.tool_base import ToolError, artifacts_dir, file_record

# Os 9 elementos da concepção (Módulo 1, Aula 1).
CONCEPT_ELEMENTS = ("nicho", "subnicho", "persona", "dor", "desejo", "pensamento_interno", "resultado_final",
                    "mecanismo", "formato")
# As 10 características obrigatórias de um produto low ticket (Módulo 1, Aula 2).
CHARACTERISTICS = ("especifico", "melhoria", "tangivel", "organizado", "visual", "pratico", "rapido_de_consumir",
                   "facil_de_entender", "ferramental", "economiza_tempo")
# Sinais de tração do checklist do Módulo 2 (heurísticas do curso).
MIN_VIEWS = 10_000
MIN_DAYS_ACTIVE = 7
MIN_ADS = 5
CPM_REFERENCE_CENTS = 3000  # R$ 30 por mil visualizações: estimativa para comparar candidatas, não gasto real
# Exemplo de descarte do curso: ~1 mil visualizações em 10 dias com 1 anúncio.
WEAK_VIEWS, WEAK_ADS = 1_000, 1
VERDICTS = ("MANTER", "INVESTIGAR", "DESCARTAR")
# Perguntas do produto na escolha da oferta (Módulo 2, Aula 3). Opcionais na triagem; quando informadas, valem.
PRODUCT_CHECKS = ("pronto_pratico_rapido", "visual_consultavel_ferramental", "facil_de_demonstrar", "tarefa_especifica")
PERSONA_LEVELS = ("iniciante", "intermediario", "avancado")
# Critérios da comparação entre candidatas (Módulo 2, Aula 3), na ordem em que o curso os lista.
ELECTION_CRITERIA = ("clareza da concepção", "necessidade real", "facilidade de entender o que é vendido",
                     "formato do produto", "utilidade prática", "facilidade de demonstrar no anúncio",
                     "visualizações", "tempo no ar", "quantidade e continuidade dos anúncios",
                     "estimativa com CPM de referência de R$ 30")
MEANS = ("comunicacao", "formato", "mecanismo", "nicho", "especificacao")
ANGLES = ("dor", "desejo", "resultado")
MIN_GUARANTEE_DAYS = 7  # direito de arrependimento (CDC, art. 49)
# Frases de promessa garantida ou mistério que o método não usa. Lista NOSSA, não é revisão jurídica.
RISKY_PHRASES_PT = ("garantido", "sem esforço", "enquanto você dorme", "enquanto dorme", "segredo", "dinheiro fácil",
                    "fique rico", "cura", "100% de certeza", "milagre")


# ---------------------------------------------------------------------------------------- utilidades
def _input(task: Task) -> dict:
    return task.input or {}


def _text(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def _norm(v) -> str:
    """Compara textos sem diferença de maiúsculas, acentos e espaços repetidos."""
    s = unicodedata.normalize("NFKD", _text(v)).encode("ascii", "ignore").decode().lower()
    return " ".join(s.split())


def _concept(obj, label: str) -> dict:
    if not isinstance(obj, dict):
        raise ToolError(f"Informe {label}: objeto com os 9 elementos ({', '.join(CONCEPT_ELEMENTS)})")
    return {k: _text(obj.get(k)) for k in CONCEPT_ELEMENTS}


def _missing(concept: dict) -> list[str]:
    return [k for k in CONCEPT_ELEMENTS if not concept[k]]


def _require_complete(concept: dict, label: str) -> None:
    missing = _missing(concept)
    if missing:
        raise ToolError(f"{label} incompleta: faltam {', '.join(missing)}")


def _opt_int(v, name: str):
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise ToolError(f"{name} deve ser inteiro >= 0 (ou ausente, se desconhecido)")
    return v


def _positive_int(v, name: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
        raise ToolError(f"Informe {name}: inteiro maior que zero")
    return v


def _slug(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", _norm(s)).strip("-")
    return s or "oferta"


def _write(task: Task, name: str, text: str):
    out = artifacts_dir() / f"task-{task.id}"
    out.mkdir(parents=True, exist_ok=True)
    path = out / name
    path.write_text(text, encoding="utf-8")
    return file_record(path)


def _concept_md(c: dict) -> str:
    labels = {"nicho": "Nicho", "subnicho": "Subnicho", "persona": "Persona", "dor": "Dor", "desejo": "Desejo",
              "pensamento_interno": "Pensamento interno", "resultado_final": "Resultado final",
              "mecanismo": "Mecanismo da solução", "formato": "Formato"}
    return "\n".join(f"- **{labels[k]}:** {c[k]}" for k in CONCEPT_ELEMENTS)


# ------------------------------------------------------------------------------- concept_analyst
def completed_output(db: Session, task_id, tool: str, label: str) -> dict:
    """Saída de uma tarefa concluída da ferramenta indicada (usado quando o CEO encadeia as etapas)."""
    t = db.get(Task, task_id) if isinstance(task_id, int) and not isinstance(task_id, bool) else None
    if t is None or t.status != TaskStatus.COMPLETED or (t.output or {}).get("tool") != tool:
        raise ToolError(f"{label}: a tarefa {task_id!r} não é uma {tool} concluída")
    return t.output["result"]


def _offer_from_extraction(db: Session, task_id) -> dict:
    r = completed_output(db, task_id, "concept_extraction", "extraction_task_id")
    if r.get("skipped"):  # candidata sem página https: vai à triagem vazia e é descartada, sem travar a eleição
        return {"name": r.get("name") or "Candidata sem página", "concept": {k: "" for k in CONCEPT_ELEMENTS},
                "characteristics": {k: False for k in CHARACTERISTICS}, "signals": {}}
    return r["offer"]


def offer_triage(db: Session, task: Task) -> dict:
    """Concept Analyst: triagem de uma oferta minerada (9 elementos, 10 características, sinais e CPM de referência)."""
    i = _input(task)
    offer = (_offer_from_extraction(db, i["extraction_task_id"]) if i.get("extraction_task_id") is not None
             else i.get("offer"))
    if not isinstance(offer, dict) or not _text(offer.get("name")):
        raise ToolError("Informe input.offer com name, concept, characteristics e signals")
    concept = _concept(offer.get("concept"), "offer.concept")
    missing = _missing(concept)

    chars = offer.get("characteristics")
    if not isinstance(chars, dict):
        raise ToolError(f"Informe offer.characteristics: true/false para {', '.join(CHARACTERISTICS)}")
    for k in CHARACTERISTICS:
        if not isinstance(chars.get(k), bool):
            raise ToolError(f"offer.characteristics.{k} deve ser true ou false")
    chars_ok = [k for k in CHARACTERISTICS if chars[k]]
    chars_missing = [k for k in CHARACTERISTICS if not chars[k]]

    sig = offer.get("signals") or {}
    if not isinstance(sig, dict):
        raise ToolError("offer.signals deve ser objeto")
    views = _opt_int(sig.get("views"), "signals.views")
    days = _opt_int(sig.get("days_active"), "signals.days_active")
    ads = _opt_int(sig.get("ads_count"), "signals.ads_count")
    page_active = sig.get("page_active")
    if page_active is not None and not isinstance(page_active, bool):
        raise ToolError("signals.page_active deve ser true, false ou ausente")
    # A Biblioteca de Anúncios não mostra visualizações de anúncios comerciais no Brasil: quem coleta pelo Apify marca
    # views_unavailable=true e o corte de visualizações deixa de valer (os outros três sinais continuam valendo).
    views_unavailable = sig.get("views_unavailable", False)
    if not isinstance(views_unavailable, bool):
        raise ToolError("signals.views_unavailable deve ser true ou false")
    if views_unavailable and views is not None:
        raise ToolError("signals.views_unavailable=true não combina com signals.views informado")

    pchecks = offer.get("product_checks")
    if pchecks is not None:
        if not isinstance(pchecks, dict):
            raise ToolError(f"offer.product_checks deve ser objeto com {', '.join(PRODUCT_CHECKS)}")
        for k in PRODUCT_CHECKS:
            if not isinstance(pchecks.get(k), bool):
                raise ToolError(f"offer.product_checks.{k} deve ser true ou false")
    product_failed = [k for k in PRODUCT_CHECKS if pchecks is not None and not pchecks[k]]
    level = offer.get("persona_level")
    if level is not None and level not in PERSONA_LEVELS:
        raise ToolError(f"offer.persona_level deve ser um de {', '.join(PERSONA_LEVELS)}")
    demand = offer.get("demand")
    demand_views = None
    if demand is not None:
        if not isinstance(demand, dict) or not _text(demand.get("source")):
            raise ToolError("offer.demand deve ter source (onde pesquisou) e views (soma das visualizações)")
        demand_views = _opt_int(demand.get("views"), "demand.views")

    checklist = {
        "concepcao_clara": not missing,
        "dez_caracteristicas": not chars_missing,
        f"visualizacoes_{MIN_VIEWS}+": views_unavailable or (views is not None and views >= MIN_VIEWS),
        f"{MIN_DAYS_ACTIVE}+_dias_no_ar": days is not None and days >= MIN_DAYS_ACTIVE,
        f"{MIN_ADS}+_anuncios": ads is not None and ads >= MIN_ADS,
        "pagina_ativa": page_active is True,
    }
    signals_pass = all(v for k, v in checklist.items() if k not in ("concepcao_clara", "dez_caracteristicas"))
    unknown = [n for n, v in (("views", None if views_unavailable else views), ("days_active", days),
                              ("ads_count", ads), ("page_active", page_active)) if v is None
               and not (n == "views" and views_unavailable)]
    weak = (views is not None and days is not None and ads is not None
            and days >= MIN_DAYS_ACTIVE and views <= WEAK_VIEWS and ads <= WEAK_ADS)

    estimate = per_day = None
    if views is not None:
        estimate = round(views * CPM_REFERENCE_CENTS / 1000)
        if days:
            per_day = round(estimate / days)

    reasons = []
    if missing:
        reasons.append(f"Concepção com lacunas: {', '.join(missing)}")
    if chars_missing:
        reasons.append(f"Faltam características: {', '.join(chars_missing)}")
    if page_active is False:
        reasons.append("Página de vendas inativa")
    if weak:
        reasons.append(f"Tração fraca: até {WEAK_VIEWS} visualizações e {WEAK_ADS} anúncio após {days} dias")
    if unknown:
        reasons.append(f"Sinais não informados: {', '.join(unknown)}")
    if product_failed:
        reasons.append(f"Produto não passou em: {', '.join(product_failed)}")
    if level == "avancado":
        reasons.append("Persona avançada: quem já domina o assunto não compra guia de consulta (o curso mira "
                       "iniciante e intermediário)")

    if len(missing) >= 3 or len(chars_missing) >= 4 or page_active is False or weak:
        verdict = "DESCARTAR"
    elif not missing and not chars_missing and signals_pass and not product_failed and level != "avancado":
        verdict = "MANTER"
    else:
        verdict = "INVESTIGAR"

    return {"result": {"name": _text(offer["name"]), "verdict": verdict, "reasons": reasons,
                       "concept": concept, "missing_elements": missing,
                       "characteristics_count": len(chars_ok), "missing_characteristics": chars_missing,
                       "checklist": checklist, "signals": {"views": views, "days_active": days, "ads_count": ads,
                                                           "page_active": page_active},
                       "estimated_spend_cents": estimate, "estimated_spend_per_day_cents": per_day,
                       "product_checks": pchecks, "product_failed": product_failed, "persona_level": level,
                       "demand": ({"source": _text(demand["source"]), "views": demand_views} if demand else None),
                       "ad_url": _text(offer.get("ad_url")), "page_url": _text(offer.get("page_url"))},
            "notes": ["Baseado só no que foi informado na tarefa; nada foi coletado nem conferido na internet.",
                      f"Estimativa = visualizações ÷ 1.000 × R$ {CPM_REFERENCE_CENTS // 100} (CPM de referência do "
                      "curso): serve para comparar candidatas, não prova gasto, venda nem lucro.",
                      "Os cortes (10 mil visualizações, 7 dias, 5 anúncios) são heurísticas do curso. As 10 "
                      "características são atestadas por quem preencheu a tarefa."]
                     + (["Visualizações indisponíveis na fonte: o corte de visualizações não foi aplicado."]
                        if views_unavailable else []),
            "files": []}


def offer_election(db: Session, task: Task) -> dict:
    """Concept Analyst: compara de 2 a 5 triagens concluídas e indica uma; a escolha e a justificativa são suas."""
    i = _input(task)
    ids = i.get("triage_task_ids")
    if not isinstance(ids, list) or not 2 <= len(ids) <= 5 or len(set(map(str, ids))) != len(ids):
        raise ToolError("Informe input.triage_task_ids: de 2 a 5 ids diferentes de tarefas offer_triage concluídas")
    rows = []
    for tid in ids:
        t = db.get(Task, tid) if isinstance(tid, int) and not isinstance(tid, bool) else None
        if t is None or t.status != TaskStatus.COMPLETED or (t.output or {}).get("tool") != "offer_triage":
            raise ToolError(f"A tarefa {tid!r} não é uma triagem (offer_triage) concluída")
        r = t.output["result"]
        passed = sum(1 for k, v in r["checklist"].items() if v and k not in ("concepcao_clara", "dez_caracteristicas"))
        rows.append({"task_id": t.id, "name": r["name"], "verdict": r["verdict"],
                     "characteristics_count": r["characteristics_count"],
                     "missing_elements": len(r["missing_elements"]), "signals_passed": passed,
                     "product_failed": len(r.get("product_failed") or []),
                     "spend_per_day_cents": r.get("estimated_spend_per_day_cents"),
                     "views": r["signals"]["views"]})
    # Ordem: veredito > características > concepção completa > produto > sinais > gasto estimado por dia >
    # visualizações. Tração só desempata: no curso o Multímetro venceu o Osciloscópio (ambos com concepção forte)
    # pelo ritmo de gasto estimado, não pela visualização sozinha.
    rank = {"MANTER": 0, "INVESTIGAR": 1, "DESCARTAR": 2}
    ranked = sorted(rows, key=lambda r: (rank[r["verdict"]], -r["characteristics_count"], r["missing_elements"],
                                         r["product_failed"], -r["signals_passed"],
                                         -(r["spend_per_day_cents"] or 0), -(r["views"] or 0)))
    eligible = [r for r in ranked if r["verdict"] != "DESCARTAR"]
    suggested = eligible[0] if eligible else None
    notes = ["A ordem não usa só visualizações: veredito, características e concepção vêm antes (curso, Módulo 2, "
             "Aula 3). Antes de modelar, pesquise a linguagem do público (YouTube, Google, comentários)."]
    if not eligible:
        notes.append("Todas as candidatas foram descartadas: volte à mineração.")

    chosen_id, justification = i.get("chosen_task_id"), _text(i.get("justification"))
    decision = None
    if chosen_id is not None:
        chosen = next((r for r in rows if r["task_id"] == chosen_id), None)
        if chosen is None:
            raise ToolError("chosen_task_id precisa ser uma das triage_task_ids")
        if chosen["verdict"] == "DESCARTAR":
            raise ToolError("A oferta escolhida foi descartada na triagem; escolha outra")
        if not justification:
            raise ToolError("Escreva input.justification: por que esta oferta (uma frase)")
        decision = {"task_id": chosen["task_id"], "name": chosen["name"], "justification": justification}
        if suggested and chosen["task_id"] != suggested["task_id"]:
            notes.append(f"Escolha diferente da indicada ({suggested['name']}); a justificativa fica registrada.")
    else:
        notes.append("Nenhuma escolha registrada: informe chosen_task_id e justification para fechar a etapa.")
    return {"result": {"ranking": ranked, "suggested": suggested, "decision": decision,
                       "criteria": list(ELECTION_CRITERIA)},
            "notes": notes, "files": []}


# ----------------------------------------------------------------------------- adjacency_modeler
# O que pode mudar em cada meio de modelagem (Módulo 3, Aula 1) e o que precisa ficar igual.
MEANS_RULES = {
    "comunicacao": ({"persona", "dor", "desejo", "pensamento_interno", "resultado_final"}, {"mecanismo", "formato"}),
    "formato": ({"formato"}, {"nicho", "dor"}),
    "mecanismo": ({"mecanismo"}, {"nicho", "dor"}),
    "nicho": ({"nicho", "subnicho"}, {"mecanismo"}),
    "especificacao": ({"subnicho", "persona"}, {"nicho", "mecanismo"}),
}
# Público, problema e solução trocados juntos = outra concepção, não modelagem por adjacência.
TOO_FAR = {"nicho", "persona", "dor", "mecanismo"}
# Teste de proximidade e núcleo que permanece (Módulo 3, Aula 1, modelagem por adjacência). Opcionais.
PROXIMITY = ("situacao_parecida", "uso_semelhante", "mesmo_mecanismo_resolve")
CORE = ("logica_de_compra", "principio_da_solucao", "tipo_de_ajuda", "forma_de_uso")
# Módulo 3, Aula 2 (modelagem prática): etapa 8 (comparar as oportunidades) e etapa 12 (checagem final).
COMPARE_CHECKS = ("situacao_parecida", "publico_proximo", "mecanismo_funciona", "formato_faz_sentido",
                  "existe_necessidade", "identidade_propria")
FINAL_CHECK = ("publico_claro", "dor_especifica", "mecanismo_coerente", "formato_adequado",
               "resultado_compreensivel", "logica_preservada", "identidade_propria")


def _bool_map(obj, keys, label):
    if obj is None:
        return None
    if not isinstance(obj, dict) or any(not isinstance(obj.get(k), bool) for k in keys):
        raise ToolError(f"{label} deve ter true/false para {', '.join(keys)}")
    return {k: obj[k] for k in keys}


def adjacent_ideas_prompt(c: dict) -> str:
    """Pedido para o assistente de IA levantar 5 concepções vizinhas (a avaliação continua sendo sua)."""
    return ("Esta concepção de produto low ticket está vendendo:\n"
            + "\n".join(f"- {k.replace('_', ' ')}: {c[k]}" for k in CONCEPT_ELEMENTS)
            + "\n\nMe dê 5 ideias de concepções próximas que mantenham a mesma lógica de compra, o mesmo princípio de "
              "solução e a mesma forma prática de uso. Mude só uma coisa por ideia (ferramenta, aplicação, subnicho, "
              "persona, dor específica, resultado ou comunicação). Não leve para um mercado distante e não repita a "
              "mesma oferta. Para cada ideia, diga o que mudou e responda: a situação é parecida? o uso é semelhante? "
              "o mesmo mecanismo ainda resolve?")


def _adjacency_eval(ref: dict, new: dict, means: str, proximity, core_kept, label: str) -> dict:
    missing = _missing(new)
    changed = [k for k in CONCEPT_ELEMENTS if _norm(ref[k]) != _norm(new[k])]
    kept = [k for k in CONCEPT_ELEMENTS if k not in changed]
    issues = [f"Nova concepção incompleta: faltam {', '.join(missing)}"] if missing else []
    if not changed:
        issues.append("Nada mudou: isto é cópia, não modelagem")
    elif TOO_FAR <= set(changed):
        issues.append("Passou do ponto: nicho, persona, dor e mecanismo mudaram juntos; já é outra concepção")
    expect, keep = MEANS_RULES[means]
    if changed and not expect & set(changed):
        issues.append(f"O meio '{means}' pede mudança em {', '.join(sorted(expect))}, e nada disso mudou")
    broken = sorted(keep & set(changed))
    if broken:
        issues.append(f"No meio '{means}' estes elementos deveriam ficar iguais e mudaram: {', '.join(broken)}")
    prox = _bool_map(proximity, PROXIMITY, f"{label}.proximity")
    core = _bool_map(core_kept, CORE, f"{label}.core_kept")
    if prox and not all(prox.values()):
        issues.append("Teste de proximidade falhou: " + ", ".join(k for k, v in prox.items() if not v))
    if core and not all(core.values()):
        issues.append("O núcleo mudou (deveria ficar): " + ", ".join(k for k, v in core.items() if not v))
    status = "aprovada" if not issues else ("passou_do_ponto" if TOO_FAR <= set(changed) else
                                            "copia" if not changed else "revisar")
    return {"status": status, "changed": changed, "kept": kept, "issues": issues, "proximity": prox, "core_kept": core}


def adjacency_check(db: Session, task: Task) -> dict:
    """Adjacency Modeler: confere se a nova concepção é adjacente à de referência (nem cópia, nem distante)."""
    i = _input(task)
    ref = _concept(i.get("reference_concept"), "input.reference_concept")
    new = _concept(i.get("new_concept"), "input.new_concept")
    means = _text(i.get("means"))
    if means not in MEANS:
        raise ToolError(f"Informe input.means: um de {', '.join(MEANS)}")
    _require_complete(ref, "A concepção de referência")
    ev = _adjacency_eval(ref, new, means, i.get("proximity"), i.get("core_kept"), "input")
    fc = _bool_map(i.get("final_check"), FINAL_CHECK, "input.final_check")
    if fc and not all(fc.values()):
        ev["issues"].append("Checagem final falhou: " + ", ".join(k for k, v in fc.items() if not v))
        if ev["status"] == "aprovada":
            ev["status"] = "revisar"
    status, changed, kept, issues, prox, core = (ev["status"], ev["changed"], ev["kept"], ev["issues"],
                                                 ev["proximity"], ev["core_kept"])
    return {"result": {"status": status, "means": means, "changed": changed, "kept": kept, "issues": issues,
                       "distance": len(changed), "proximity": prox, "core_kept": core, "final_check": fc,
                       "ideas_prompt": adjacent_ideas_prompt(ref)},
            "notes": ["A comparação é por texto: palavras diferentes contam como mudança mesmo com o mesmo sentido; "
                      "confira os elementos marcados.",
                      "O teste não diz se existe demanda para a nova concepção. Plano B do curso: se não achar um "
                      "vizinho, torne a concepção mais específica (meio 'especificacao')."],
            "files": []}


def modeling_compare(db: Session, task: Task) -> dict:
    """Adjacency Modeler: compara 2 a 5 ideias de modelagem (etapas 8 a 10 da aula de modelagem prática).

    Descarta o que não serve (cópia, passou do ponto, alguma pergunta da etapa 8 com "não"), ordena o resto e sugere
    uma direção. A escolha é humana: só vira decisão com chosen_index + justification.
    """
    i = _input(task)
    ref = _concept(i.get("reference_concept"), "input.reference_concept")
    _require_complete(ref, "A concepção de referência")
    ideas = i.get("ideas")
    if not isinstance(ideas, list) or not 2 <= len(ideas) <= 5:
        raise ToolError("Informe input.ideas: de 2 a 5 ideias")
    rows, discarded = [], []
    for n, idea in enumerate(ideas):
        lab = f"ideas[{n}]"
        if not isinstance(idea, dict) or not _text(idea.get("name")):
            raise ToolError(f"{lab}.name é obrigatório")
        means = _text(idea.get("means"))
        if means not in MEANS:
            raise ToolError(f"{lab}.means deve ser um de {', '.join(MEANS)}")
        new = _concept(idea.get("new_concept"), f"{lab}.new_concept")
        checks = _bool_map(idea.get("checks"), COMPARE_CHECKS, f"{lab}.checks")
        if checks is None:
            raise ToolError(f"{lab}.checks é obrigatório: {', '.join(COMPARE_CHECKS)}")
        demand = idea.get("demand")
        views = None
        if demand is not None:
            if not isinstance(demand, dict) or not _text(demand.get("source")):
                raise ToolError(f"{lab}.demand deve ter source (onde pesquisou) e views (soma das visualizações)")
            views = _opt_int(demand.get("views"), f"{lab}.demand.views")
        ev = _adjacency_eval(ref, new, means, idea.get("proximity"), idea.get("core_kept"), lab)
        failed = [k for k in COMPARE_CHECKS if not checks[k]]
        row = {"index": n, "name": _text(idea["name"]), "means": means, "status": ev["status"],
               "changed": ev["changed"], "distance": len(ev["changed"]), "issues": ev["issues"],
               "checks_failed": failed, "demand_views": views}
        if ev["status"] in ("copia", "passou_do_ponto") or failed:
            row["discard_reason"] = ("; ".join(ev["issues"]) if ev["status"] in ("copia", "passou_do_ponto")
                                     else "Etapa 8 com 'não': " + ", ".join(failed))
            discarded.append(row)
        else:
            rows.append(row)
    # Ordem: aprovada antes de revisar > procura medida (visualizações) > mais fiel à original (menos mudanças).
    ranked = sorted(rows, key=lambda r: (r["status"] != "aprovada", -(r["demand_views"] or 0), r["distance"]))
    suggested = ranked[0] if ranked else None
    plan_b = None if ranked else ("Nenhuma ideia próxima serviu. Plano B: torne a concepção de referência mais "
                                  "específica dentro do mesmo núcleo (meio 'especificacao').")
    notes = ["A sugestão segue regras; a escolha é sua (etapa 10). Valide a procura antes: peça 10 palavras-chave "
             "por ideia e veja as visualizações no YouTube."]
    if any(r["demand_views"] is None for r in rows):
        notes.append("Há ideias sem procura medida: a ordem entre elas usa só o status e a distância.")
    decision = None
    chosen = i.get("chosen_index")
    if chosen is not None:
        if isinstance(chosen, bool) or not isinstance(chosen, int) or chosen not in [r["index"] for r in rows]:
            raise ToolError("chosen_index deve ser o índice de uma ideia que não foi descartada")
        just = _text(i.get("justification"))
        if len(just) < 20:
            raise ToolError("Escreva a justification da escolha (pelo menos 20 caracteres)")
        pick = next(r for r in rows if r["index"] == chosen)
        decision = {"index": chosen, "name": pick["name"], "justification": just,
                    "concept_prompt": (f"Me dê a concepção completa de \"{pick['name']}\", 100% alinhada à persona, "
                                       "às dores, aos desejos, ao resultado final, ao pensamento interno, ao nicho e ao "
                                       "subnicho, no mesmo modelo de concepção. Não transforme o material em outra "
                                       "coisa.")}
    names = [_text(x["name"]) for x in ideas]
    return {"result": {"ranking": ranked, "discarded": discarded, "suggested": suggested, "plan_b": plan_b,
                       "decision": decision,
                       "demand_prompt": ("Me dê 10 palavras-chave para cada uma destas ideias, para eu pesquisar no "
                                         "YouTube se as pessoas procuram por isso: " + "; ".join(names) + ".")},
            "notes": notes, "files": []}


# --------------------------------------------------------------------------------- offer_builder
def launch_kit(db: Session, task: Task) -> dict:
    """Offer Builder: gera o kit de lançamento (prompts de produto, copy e mockups + checklist de checkout)."""
    i = _input(task)
    concept = _concept(i.get("concept"), "input.concept")
    _require_complete(concept, "A concepção")
    name = _text(i.get("product_name"))
    if not name:
        raise ToolError("Informe input.product_name")
    price = _positive_int(i.get("price_cents"), "input.price_cents")
    currency = _text(i.get("currency")) or "BRL"
    if currency not in ("BRL", "USD"):
        raise ToolError("currency deve ser BRL ou USD")
    bonuses = i.get("bonuses")
    if (not isinstance(bonuses, list) or len(bonuses) != 4 or any(not _text(b) for b in bonuses)
            or len({_norm(b) for b in bonuses}) != 4):
        raise ToolError("Informe input.bonuses: exatamente 4 nomes de bônus diferentes")
    bonuses = [_text(b) for b in bonuses]
    guarantee = i.get("guarantee_days", MIN_GUARANTEE_DAYS)
    if isinstance(guarantee, bool) or not isinstance(guarantee, int) or guarantee < MIN_GUARANTEE_DAYS:
        raise ToolError(f"guarantee_days deve ser inteiro >= {MIN_GUARANTEE_DAYS} (direito de arrependimento)")
    language = _text(i.get("language")) or "português do Brasil"
    symbol = "R$" if currency == "BRL" else "US$"

    def money(c: int) -> str:
        return f"{symbol} {c // 100},{c % 100:02d}" if currency == "BRL" else f"{symbol}{c / 100:.2f}"
    price_txt = money(price)
    complete = i.get("complete_price_cents")
    if complete is not None:
        complete = _positive_int(complete, "input.complete_price_cents")
        if complete <= price:
            raise ToolError("complete_price_cents (plano completo, com bônus) deve ser maior que price_cents")
    plans_txt = (f"plano básico {price_txt} (só o material) e plano completo {money(complete)} (material + 4 bônus)"
                 if complete else f"{price_txt}")
    bonus_list = "\n".join(f"{n}. {b}" for n, b in enumerate(bonuses, 1))

    md = f"""# Kit de lançamento — {name}

Preço: {plans_txt} · Garantia: {guarantee} dias · Idioma do material: {language}

## Concepção modelada (cole antes de cada prompt)

{_concept_md(concept)}

Bônus:
{bonus_list}

## 1. Prompt — criar o produto (novo chat, com a concepção colada acima)

Crie o material "{name}" seguindo exatamente a concepção acima: não mude o produto, a persona, a dor, o mecanismo,
a promessa nem o formato. Antes de gerar, planeje internamente a sequência de páginas, o conteúdo de cada uma e como
as informações evoluem. O material deve ser visual, prático e fácil de consultar: tabelas, diagramas, comparações e
ilustrações no lugar de textos longos. Ordem: CAPA (separada, com o nome "{name}") → Página 1 → Página 2 → …
Gere cada página como uma imagem com o gerador de imagens (não use código para desenhar as páginas), mantendo a mesma
identidade visual e numerando o rodapé. No final, monte e entregue o PDF na ordem correta. Escreva em {language}.
Se a geração parar, continue exatamente da próxima página, com a mesma identidade.

Checklist: nome na capa · capa separada da Página 1 · ordem das páginas · identidade visual · textos legíveis ·
numeração do rodapé · PDF completo.

## 2. Prompt — copy da página de vendas (novo chat: concepção + copy do seu modelo de página + este prompt)

Use a copy de página que vou colar apenas como modelo de estrutura: mesmos blocos, mesma ordem, nada a mais e nada a
menos, sem escrever onde o modelo não tem texto. Reescreva todo o conteúdo para "{name}", fiel à concepção acima
(persona, dores, desejo, mecanismo, promessa e formato), com preço {plans_txt}, garantia de {guarantee} dias e estes
bônus: {", ".join(bonuses)}. Os bônus são complementos que trabalham junto com o material principal; descreva cada um
assim. Não invente depoimentos, números de alunos ou resultados. Entregue a copy completa, pronta para colar.

Depois, na sua página: peça a troca da copy linha por linha, sem resumir nem reescrever, e confira se nenhum texto
do produto antigo ficou.

## 3. Prompts — mockups (no MESMO chat em que o material foi criado, com 3 imagens de referência anexadas)

Prompt A: crie o mockup principal com a capa real de "{name}" em destaque e 5 páginas internas reais abertas atrás,
fundo branco. Depois, 4 imagens separadas em formato de caixa, uma para cada bônus, com estes nomes exatos:
{", ".join(bonuses)}. Por fim, a composição final: produto em destaque e os 4 bônus ao redor. Use as referências só
como estilo; não invente páginas nem mude o conteúdo.

Antes de enviar o Prompt A: anexe as referências como arquivo (não link), nesta ordem: composição do produto, caixa de
bônus, composição final. Erros comuns da IA: os 4 bônus com o mesmo design (peça um design diferente para cada tema) e
a composição final diferente da referência (reenvie a referência e peça para conferir no final).

Prompt B: escolha as páginas mais fortes e reconhecíveis do material. Impressão: capa + 12 páginas. Carrossel da
página de vendas: 10 páginas. Devolva as duas sequências na numeração do Canva (a capa é a página 1).

Imagens na página: tire o fundo dos mockups (Canva) e exporte mantendo o fundo transparente (Squoosh); converta
tudo para WebP para a página carregar rápido (o conversor comum põe fundo branco). Mockup completo na primeira dobra
e no plano completo; mockup sem bônus no plano básico e em "tudo que você vai receber"; cada bônus no seu card; as
10 páginas no carrossel. Antes de publicar, confira tudo com a ferramenta `launch_check`.

## 4. Checklist — checkout (Hotmart, Cakto ou outra)

- [ ] Produto cadastrado: nome, descrição (a Hotmart pede no mínimo 200 caracteres), imagem, preço {plans_txt} e PDF
- [ ] Área de membros com o nome do produto, um módulo e uma aula "Baixe o material aqui" com o PDF; publicada
- [ ] Prazo de reembolso igual na plataforma e na página ({guarantee} dias)
- [ ] Formas de pagamento ativas; um link de checkout por plano (duplique a página de checkout para o 2º plano)
- [ ] Todos os botões da página com o link novo; nenhum link antigo
- [ ] Página publicada e conferida no computador e no celular
- [ ] Compra-teste feita (quando a plataforma permitir), acesso e download conferidos

Publicar a página, ativar o checkout e definir preço exigem aprovação do proprietário.
"""
    return {"result": {"product_name": name, "price_cents": price, "complete_price_cents": complete,
                       "currency": currency, "bonuses": bonuses, "guarantee_days": guarantee},
            "notes": ["Kit em Markdown para colar no assistente de IA e na plataforma; nada foi gerado, publicado ou "
                      "cadastrado por este sistema.",
                      "O material, a copy e os mockups gerados a partir dele precisam de revisão humana antes de vender."],
            "files": [_write(task, "kit-lancamento.md", md)]}


LAUNCH_MATERIAL = ("capa_separada", "paginas_numeradas", "pdf_completo")
LAUNCH_MEMBERS = ("pdf_na_area_de_membros", "area_publicada")
LAUNCH_TESTS = ("conferida_no_computador", "conferida_no_celular", "links_abertos", "compra_teste")
CAROUSEL_SIZE = 10
PRINT_PAGES = 13  # capa + 12 páginas


def _launch_flags(v, keys: tuple, name: str) -> dict:
    if not isinstance(v, dict) or any(not isinstance(v.get(k), bool) for k in keys):
        raise ToolError(f"Informe input.{name} com true/false em: {', '.join(keys)}")
    return {k: v[k] for k in keys}


def launch_check(db: Session, task: Task) -> dict:
    """Offer Builder: confere o lançamento antes de publicar (Módulo 4 e 5 do curso). Só regras: não abre a página,
    não chama a plataforma e não publica nada. Bloqueios impedem `ready`; avisos não."""
    i = _input(task)
    blocks, warnings = [], []
    material = _launch_flags(i.get("material"), LAUNCH_MATERIAL, "material")
    members = _launch_flags(i.get("members_area"), LAUNCH_MEMBERS, "members_area")
    tests = _launch_flags(i.get("tests"), LAUNCH_TESTS, "tests")
    for k, v in material.items():
        if not v:
            blocks.append(f"Material: {k.replace('_', ' ')} não confirmado")
    for k, v in members.items():
        if not v:
            blocks.append(f"Área de membros: {k.replace('_', ' ')} não confirmado")
    for k in ("conferida_no_computador", "conferida_no_celular", "links_abertos"):
        if not tests[k]:
            blocks.append(f"Teste: {k.replace('_', ' ')} não confirmado")
    if not tests["compra_teste"]:
        warnings.append("Compra-teste não feita: faça uma quando a plataforma permitir.")

    plans = i.get("plans")
    if not isinstance(plans, list) or not 1 <= len(plans) <= 3:
        raise ToolError("Informe input.plans: 1 a 3 planos com name, price_cents, checkout_url e button_urls")
    old = {_text(u) for u in (i.get("old_links") or []) if _text(u)}
    seen_checkout, plan_out = {}, []
    for n, p in enumerate(plans):
        if not isinstance(p, dict) or not _text(p.get("name")):
            raise ToolError(f"plans[{n}] precisa de name")
        pname = _text(p["name"])
        _positive_int(p.get("price_cents"), f"plans[{n}].price_cents")
        url = _text(p.get("checkout_url"))
        buttons = p.get("button_urls")
        if not isinstance(buttons, list) or not buttons:
            raise ToolError(f"plans[{n}].button_urls: liste o link de cada botão desse plano na página")
        if not url.startswith("https://"):
            blocks.append(f"{pname}: link de checkout ausente ou sem https")
        elif url in seen_checkout:
            blocks.append(f"{pname}: mesmo link de checkout do plano {seen_checkout[url]} (planos misturados)")
        else:
            seen_checkout[url] = pname
        wrong = [b for b in buttons if _text(b) != url]
        if wrong:
            blocks.append(f"{pname}: {len(wrong)} botão(ões) com link diferente do checkout deste plano")
        stale = [b for b in buttons + [url] if _text(b) in old]
        if stale:
            blocks.append(f"{pname}: ainda usa link antigo")
        plan_out.append({"name": pname, "price_cents": p["price_cents"], "buttons": len(buttons),
                         "buttons_wrong": len(wrong)})
    prices = [p["price_cents"] for p in plans]
    if len(set(prices)) != len(prices):
        warnings.append("Há planos com o mesmo preço: confira se cada botão leva ao plano certo.")

    page_days, platform_days = i.get("page_refund_days"), i.get("platform_refund_days")
    for v, nm in ((page_days, "page_refund_days"), (platform_days, "platform_refund_days")):
        if isinstance(v, bool) or not isinstance(v, int):
            raise ToolError(f"Informe input.{nm} (inteiro, em dias)")
    if min(page_days, platform_days) < MIN_GUARANTEE_DAYS:
        blocks.append(f"Reembolso abaixo de {MIN_GUARANTEE_DAYS} dias (direito de arrependimento)")
    if page_days != platform_days:
        blocks.append(f"Reembolso diferente: a página promete {page_days} dias e a plataforma tem {platform_days}")

    bonuses = i.get("bonuses") or []
    if not isinstance(bonuses, list):
        raise ToolError("input.bonuses deve ser uma lista de {name, image}")
    if bonuses:
        names = [_norm(b.get("name")) if isinstance(b, dict) else "" for b in bonuses]
        imgs = [_text(b.get("image")) if isinstance(b, dict) else "" for b in bonuses]
        if any(not x for x in names) or len(set(names)) != len(names):
            blocks.append("Bônus: todos precisam de nome, e nomes diferentes")
        if any(not x for x in imgs):
            blocks.append("Bônus: falta a imagem de algum bônus")
        elif len(set(imgs)) != len(imgs):
            blocks.append("Bônus: a mesma imagem foi usada em mais de um bônus")

    images = [_text(x) for x in (i.get("page_images") or []) if _text(x)]
    heavy = [x for x in images if not x.lower().endswith(".webp")]
    if heavy:
        warnings.append(f"{len(heavy)} imagem(ns) da página fora de WebP: a página carrega mais devagar.")
    carousel = i.get("carousel_pages")
    if carousel is not None and (not isinstance(carousel, list) or len(carousel) != CAROUSEL_SIZE):
        warnings.append(f"Carrossel com {len(carousel) if isinstance(carousel, list) else 0} páginas; o método usa "
                        f"{CAROUSEL_SIZE}.")
    prints = i.get("print_pages")
    if prints is not None and (not isinstance(prints, list) or len(prints) != PRINT_PAGES):
        warnings.append(f"Impressão com {len(prints) if isinstance(prints, list) else 0} páginas; o método usa capa + 12.")
    if isinstance(carousel, list) and 1 in carousel:
        warnings.append("A capa (página 1 no Canva) está no carrossel; ela já aparece no mockup.")

    ready = not blocks
    return {"result": {"ready": ready, "blocking": blocks, "warnings": warnings, "plans": plan_out},
            "notes": ["Conferência por regras a partir do que você informou; nada foi aberto, publicado ou cadastrado.",
                      "Publicar a página e ativar o checkout continuam exigindo aprovação do proprietário."
                      if ready else "Corrija os bloqueios e rode de novo antes de publicar."],
            "files": []}


# ------------------------------------------------------------------------------ campaign_planner
def _with_utm(url: str, params: dict) -> str:
    parts = urlsplit(url)
    query = f"{parts.query}&{urlencode(params)}" if parts.query else urlencode(params)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


def campaign_plan(db: Session, task: Task) -> dict:
    """Campaign Planner: esqueleto dos 3 criativos (dor, desejo, resultado), links com UTM e checklist Meta + UTMify."""
    i = _input(task)
    concept = _concept(i.get("concept"), "input.concept")
    _require_complete(concept, "A concepção")
    name = _text(i.get("product_name"))
    if not name:
        raise ToolError("Informe input.product_name")
    url = _text(i.get("landing_url"))
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.netloc:
        raise ToolError("Informe input.landing_url com https://")
    hooks = i.get("hooks")
    if not isinstance(hooks, dict) or any(not _text(hooks.get(a)) for a in ANGLES):
        raise ToolError("Informe input.hooks com os ganchos dor, desejo e resultado (texto seu; o curso não usa "
                        "roteiro pronto)")
    hooks = {a: _text(hooks[a]) for a in ANGLES}
    if len({_norm(h) for h in hooks.values()}) != 3:
        raise ToolError("Os 3 ganchos precisam ser diferentes: cada criativo trabalha um ângulo")

    findings = [f"Gancho '{a}': frase de risco {ph!r}" for a, h in hooks.items()
                for ph in RISKY_PHRASES_PT if re.search(rf"\b{re.escape(ph)}\b", h.lower())]
    slug = _slug(name)
    links = {a: _with_utm(url, {"utm_source": "facebook", "utm_medium": "paid", "utm_campaign": slug,
                                "utm_content": f"{slug}-{a}"}) for a in ANGLES}
    focus = {"dor": f"a dificuldade que a persona já vive: {concept['dor']}",
             "desejo": f"o que ela quer facilitar ou conquistar: {concept['desejo']}",
             "resultado": f"o que muda depois: {concept['resultado_final']}"}

    blocks = []
    for n, a in enumerate(ANGLES, 1):
        blocks.append(f"""### Criativo {n} — ângulo {a}

1. **Gancho (0–3 s):** {hooks[a]}
2. **Aprofundamento:** desenvolva {focus[a]}. Fale como a persona ({concept['persona']}) pensa: {concept['pensamento_interno']}
3. **Solução:** apresente "{name}" como ajuda prática — {concept['mecanismo']}
4. **Demonstração:** mostre a capa, as páginas e o uso ({concept['formato']}); grave mãos manuseando o material impresso
5. **Chamada para ação:** convide para conhecer ou comprar

Link do anúncio: {links[a]}
""")
    md = f"""# Plano de criativos e campanha — {name}

## Os 3 criativos

{chr(10).join(blocks)}
Produção: 3 textos em linguagem simples → 3 áudios (confira voz, pronúncia e pausas) → páginas mais fortes impressas
→ cenas manuseando o produto → montagem em que a cena acompanha a fala e termina na chamada para ação.

## Estrutura na Meta (preparar antes da campanha)

- [ ] Página do Facebook criada e configurada
- [ ] Portfólio empresarial com Página, Conta de anúncios e Pixel
- [ ] Conta de anúncios com forma de pagamento
- [ ] Pixel criado e token da API de Conversões gerado (não cole o token em documentos nem no chat)

## Rastreamento na UTMify (antes de anunciar)

- [ ] Plataforma de vendas (Hotmart, Cakto…) integrada
- [ ] Conta do Facebook integrada e pixel cadastrado
- [ ] Mesmo padrão de nomes: campanha `{slug}`, um conjunto, anúncios `{slug}-dor`, `{slug}-desejo`, `{slug}-resultado`
- [ ] Links acima (ou o código de UTMs da UTMify) nos 3 anúncios
- [ ] Caminho completo testado: anúncio → página → checkout → venda aparece na UTMify

Criar a campanha, definir orçamento e publicar anúncios exigem aprovação do proprietário.
"""
    return {"result": {"product_name": name, "links": links, "hook_findings": findings,
                       "hooks_approved": not findings},
            "notes": ["Esqueleto preenchido com a concepção; o texto final, o áudio e a edição são feitos fora do "
                      "sistema. Nada foi publicado nem gasto.",
                      "Os parâmetros de UTM seguem um padrão nosso; se usar o código da UTMify, ele substitui estes.",
                      "A checagem de frases é uma lista nossa, não substitui as regras da plataforma de anúncios."],
            "files": [_write(task, "plano-criativos-campanha.md", md)]}


# ---------------------------------------------------------------------------------- route_scout
SATURATED_AT = 5  # heurística nossa: 5+ ofertas parecidas achadas na mineração = nicho disputado
SCOUT_CRITERIA = ("necessidade_reconhecida", "sinais_de_procura", "publico_alcancavel", "diferenca_util")
# Diferenciais que o curso diz que não diferenciam (trocar capa, nome, "premium", mais bônus). Lista nossa.
SHALLOW_DIFFERENTIALS = ("capa", "nome", "premium", "bonus", "bônus", "mais barato", "preco menor", "preço menor",
                         "cor", "layout", "design")
AUDIENCE_SIZES = ("pequeno", "medio", "grande")


def saturation_check(db: Session, task: Task) -> dict:
    """Route Scout: diz se a ideia é "mais do mesmo" ou rota alternativa (Módulo 1, Aula 4)."""
    i = _input(task)
    niche = _text(i.get("niche"))
    if not niche:
        raise ToolError("Informe input.niche")
    own = i.get("own_offer")
    if not isinstance(own, dict) or not _text(own.get("promise")) or not _text(own.get("format")):
        raise ToolError("Informe input.own_offer com promise, format e differential")
    differential = _text(own.get("differential"))
    competitors = i.get("competitors", [])
    if not isinstance(competitors, list):
        raise ToolError("input.competitors deve ser lista de {name, promise, format, source?}")
    for c in competitors:
        if not isinstance(c, dict) or not _text(c.get("name")):
            raise ToolError("Cada concorrente precisa de name")
    criteria = i.get("criteria")
    if not isinstance(criteria, dict) or any(not isinstance(criteria.get(k), bool) for k in SCOUT_CRITERIA):
        raise ToolError(f"Informe input.criteria com true/false para {', '.join(SCOUT_CRITERIA)}")
    size = _text(i.get("audience_size")) or None
    if size is not None and size not in AUDIENCE_SIZES:
        raise ToolError(f"audience_size deve ser um de {', '.join(AUDIENCE_SIZES)}")

    count = len(competitors)
    level = "sem_concorrencia" if count == 0 else "saturado" if count >= SATURATED_AT else "moderado"
    same = [_text(c["name"]) for c in competitors
            if _norm(c.get("promise")) == _norm(own["promise"]) and _norm(c.get("format")) == _norm(own["format"])]
    shallow = bool(differential) and any(re.search(rf"\b{re.escape(_norm(w))}\b", _norm(differential))
                                         for w in SHALLOW_DIFFERENTIALS)
    failed = [k for k in SCOUT_CRITERIA if not criteria[k]]

    issues = []
    if same:
        issues.append(f"Mesma promessa e mesmo formato de: {', '.join(same)}")
    if not differential:
        issues.append("Sem diferencial descrito: o cliente tem menos motivo para escolher você")
    elif shallow:
        issues.append("Diferencial superficial (capa, nome, bônus, preço ou visual não diferenciam)")
    if level == "saturado" and not (differential and not shallow):
        issues.append(f"{count} ofertas parecidas e nenhuma diferença útil: é seguir a manada")
    if failed:
        issues.append(f"Critérios não atendidos: {', '.join(failed)}")

    if same or (level == "saturado" and (not differential or shallow)):
        verdict = "mais_do_mesmo"
    elif not issues:
        verdict = "rota_alternativa"
    else:
        verdict = "revisar"
    notes = ["Conta só as ofertas que você informou; nada foi buscado na internet."]
    if level == "sem_concorrencia":
        notes.append("Não achar concorrente não comprova oportunidade: confira se existe procura (ex.: YouTube).")
    if size == "pequeno":
        notes.append("Público pequeno: pode vender, mas tende a não escalar (exemplo do curso: exercícios para surf).")
    notes.append(f"O corte de {SATURATED_AT} ofertas para 'saturado' é heurística nossa; os critérios são atestados.")
    return {"result": {"niche": niche, "verdict": verdict, "saturation": level, "competitors_count": count,
                       "same_as": same, "shallow_differential": shallow, "failed_criteria": failed,
                       "issues": issues, "audience_size": size},
            "notes": notes, "files": []}


# ------------------------------------------------------------------------------- need_validator
VAGUE_WORDS = ("segredo", "secreto", "descubra", "misterio", "mistério", "milagre", "destrave")  # lista nossa
SEASON_MIN_DAYS = 14  # heurística nossa: tempo mínimo para produzir, montar a página e anunciar antes da data


def real_need_check(db: Session, task: Task) -> dict:
    """Need Validator: confere se a concepção tem necessidade real e motivo de compra (Módulo 1, Aula 5)."""
    i = _input(task)
    concept = _concept(i.get("concept"), "input.concept")
    ev = i.get("evidence")
    if not isinstance(ev, dict):
        raise ToolError("Informe input.evidence com already_does, difficulty, current_alternative e demand_source")
    already = ev.get("already_does")
    if not isinstance(already, bool):
        raise ToolError("evidence.already_does deve ser true ou false (a pessoa já estuda ou faz isso hoje?)")
    views = _opt_int(ev.get("demand_views"), "evidence.demand_views")
    season = None
    if ev.get("seasonal_date") is not None:
        try:
            season = date.fromisoformat(str(ev["seasonal_date"]))
        except ValueError:
            raise ToolError("evidence.seasonal_date no formato AAAA-MM-DD") from None
    try:  # input.today só existe para teste e simulação; o padrão é a data de hoje
        today = date.fromisoformat(str(i["today"])) if i.get("today") else date.today()
    except ValueError:
        raise ToolError("input.today no formato AAAA-MM-DD") from None

    missing = _missing(concept)
    issues = [f"Concepção incompleta: faltam {', '.join(missing)}"] if missing else []
    if not already:
        issues.append("A pessoa ainda não faz nem estuda isso: falta o momento de uso")
    for key, msg in (("difficulty", "Sem dificuldade concreta descrita"),
                     ("current_alternative", "Sem a alternativa de hoje (onde ela procura): não dá para dizer que "
                                             "tempo o material poupa"),
                     ("demand_source", "Sem evidência de procura (ex.: busca no YouTube ou no Google)")):
        if not _text(ev.get(key)):
            issues.append(msg)
    text = _norm(" ".join([concept["resultado_final"], concept["mecanismo"], concept["formato"]]))
    vague = [w for w in VAGUE_WORDS if re.search(rf"\b{re.escape(_norm(w))}\b", text)]
    if vague:
        issues.append(f"Promessa vaga ou de mistério: {', '.join(dict.fromkeys(_norm(w) for w in vague))}")

    days_left = None
    if season is not None:
        days_left = (season - today).days
        if days_left < 0:
            issues.append("A data sazonal já passou")
        elif days_left < SEASON_MIN_DAYS:
            issues.append(f"Faltam {days_left} dias para a data: pouco tempo para produzir e anunciar")

    blocking = (missing or not already or vague or not _text(ev.get("difficulty")))
    verdict = "sem_base" if blocking else ("necessidade_real" if not issues else "fraca")
    return {"result": {"verdict": verdict, "issues": issues, "demand_views": views,
                       "demand_source": _text(ev.get("demand_source")), "days_until_season": days_left},
            "notes": ["Baseado nas evidências que você informou; nada foi pesquisado na internet.",
                      "Visualizações de vídeos sobre o tema mostram interesse, não provam que alguém compraria.",
                      f"O prazo mínimo de {SEASON_MIN_DAYS} dias antes da data sazonal é heurística nossa."],
            "files": []}


LOW_TICKET_TOOLS = {
    ("concept_analyst", "offer_triage"): offer_triage,
    ("concept_analyst", "offer_election"): offer_election,
    ("adjacency_modeler", "adjacency_check"): adjacency_check,
    ("adjacency_modeler", "modeling_compare"): modeling_compare,
    ("offer_builder", "launch_kit"): launch_kit,
    ("offer_builder", "launch_check"): launch_check,
    ("campaign_planner", "campaign_plan"): campaign_plan,
    ("route_scout", "saturation_check"): saturation_check,
    ("need_validator", "real_need_check"): real_need_check,
}
