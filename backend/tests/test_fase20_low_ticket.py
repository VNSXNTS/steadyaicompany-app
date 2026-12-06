"""Fase 20: agentes do método low ticket (triagem, eleição, adjacência, kit de lançamento, plano de campanha)."""
from urllib.parse import parse_qs, urlsplit

from app.models.entities import TaskStatus
from app.services import agent_tools
from app.services.low_ticket import CHARACTERISTICS, CONCEPT_ELEMENTS
from app.services.tasks import create_task, run_task

CONCEPT = {
    "nicho": "Capilar", "subnicho": "Colorimetria", "persona": "Cabeleireira autônoma",
    "dor": "Trava na hora de formular a cor", "desejo": "Acertar a cor rápido",
    "pensamento_interno": "Tenho medo de estragar o cabelo da cliente",
    "resultado_final": "Fórmula certa em segundos", "mecanismo": "Fórmulas prontas para consultar",
    "formato": "PDF de consulta no celular",
}
ALL_TRUE = {k: True for k in CHARACTERISTICS}
STRONG = {"views": 172_000, "days_active": 9, "ads_count": 12, "page_active": True}


def _run(db, agent, tool, **extra):
    t = create_task(db, agent, f"ferramenta {tool}", input={"tool": tool, **extra})
    run_task(db, t)
    return t


def _offer(name="Oferta", concept=None, chars=None, signals=None):
    return {"name": name, "concept": dict(CONCEPT if concept is None else concept),
            "characteristics": dict(ALL_TRUE if chars is None else chars),
            "signals": dict(STRONG if signals is None else signals)}


def _triage(db, **kw):
    return _run(db, "concept_analyst", "offer_triage", offer=_offer(**kw))


# ------------------------------------------------------------------------------------ registro
def test_new_agents_registered_without_spending_permission(client):
    agents = {a["key"]: a for a in client.get("/agents").json()}
    for key in ("concept_analyst", "adjacency_modeler", "offer_builder", "campaign_planner"):
        assert key in agents
    tools = {(t["agent_key"], t["tool"]) for t in agent_tools.list_tools()}
    assert {("concept_analyst", "offer_triage"), ("concept_analyst", "offer_election"),
            ("adjacency_modeler", "adjacency_check"), ("offer_builder", "launch_kit"),
            ("campaign_planner", "campaign_plan")} <= tools


def test_new_tools_belong_only_to_their_agent(db):
    t = _run(db, "cfo", "offer_triage", offer=_offer())
    assert t.status == TaskStatus.FAILED and "não tem a ferramenta" in t.error


# ------------------------------------------------------------------------------------- triagem
def test_triage_manter_and_cpm_estimate(db):
    r = _triage(db).output["result"]
    assert r["verdict"] == "MANTER" and r["reasons"] == []
    assert r["estimated_spend_cents"] == 172_000 * 3000 // 1000 == 516_000  # R$ 5.160, como no curso
    assert r["estimated_spend_per_day_cents"] == round(516_000 / 9)
    assert all(r["checklist"].values())


def test_triage_thresholds_are_inclusive_and_strict(db):
    edge = {"views": 10_000, "days_active": 7, "ads_count": 5, "page_active": True}
    assert _triage(db, signals=edge).output["result"]["verdict"] == "MANTER"
    for k, v in (("views", 9_999), ("days_active", 6), ("ads_count", 4)):
        r = _triage(db, signals={**edge, k: v}).output["result"]
        assert r["verdict"] == "INVESTIGAR", k


def test_triage_unknown_signals_investigate_not_keep(db):
    r = _triage(db, signals={}).output["result"]
    assert r["verdict"] == "INVESTIGAR" and r["estimated_spend_cents"] is None
    assert any("não informados" in x for x in r["reasons"])


def test_triage_unknown_page_status_is_not_active(db):
    no_page = {k: v for k, v in STRONG.items() if k != "page_active"}
    r = _triage(db, signals=no_page).output["result"]
    assert r["verdict"] == "INVESTIGAR" and r["checklist"]["pagina_ativa"] is False


def test_triage_discards(db):
    weak = {"views": 1_000, "days_active": 10, "ads_count": 1, "page_active": True}
    assert _triage(db, signals=weak).output["result"]["verdict"] == "DESCARTAR"  # exemplo do curso
    assert _triage(db, signals={**STRONG, "page_active": False}).output["result"]["verdict"] == "DESCARTAR"
    gaps = {**CONCEPT, "dor": "", "desejo": " ", "mecanismo": ""}
    r = _triage(db, concept=gaps).output["result"]
    assert r["verdict"] == "DESCARTAR" and r["missing_elements"] == ["dor", "desejo", "mecanismo"]
    four_off = {**ALL_TRUE, "visual": False, "pratico": False, "ferramental": False, "economiza_tempo": False}
    assert _triage(db, chars=four_off).output["result"]["verdict"] == "DESCARTAR"


def test_triage_one_gap_investigates(db):
    r = _triage(db, chars={**ALL_TRUE, "visual": False}).output["result"]
    assert r["verdict"] == "INVESTIGAR" and r["missing_characteristics"] == ["visual"]
    assert _triage(db, concept={**CONCEPT, "formato": ""}).output["result"]["verdict"] == "INVESTIGAR"


def test_triage_rejects_bad_input(db):
    for offer in (None, {"name": ""}, {**_offer(), "characteristics": {**ALL_TRUE, "visual": "sim"}},
                  {**_offer(), "signals": {"views": -1}}, {**_offer(), "signals": {"views": True}},
                  {**_offer(), "signals": {"page_active": "yes"}}, {**_offer(), "concept": "texto"}):
        t = _run(db, "concept_analyst", "offer_triage", offer=offer)
        assert t.status == TaskStatus.FAILED, offer


def test_triage_notes_say_estimate_is_not_proof(db):
    notes = " ".join(_triage(db).output["notes"])
    assert "não prova gasto" in notes and "nada foi coletado" in notes


# ------------------------------------------------------------------------------------- eleição
def test_election_ranks_by_verdict_before_views(db):
    big_but_gappy = _triage(db, name="Muitas views", chars={**ALL_TRUE, "visual": False},
                            signals={**STRONG, "views": 900_000})
    clean = _triage(db, name="Clara", signals={**STRONG, "views": 29_000})
    discarded = _triage(db, name="Fraca", signals={"views": 500, "days_active": 12, "ads_count": 1,
                                                   "page_active": True})
    r = _run(db, "concept_analyst", "offer_election",
             triage_task_ids=[big_but_gappy.id, clean.id, discarded.id]).output["result"]
    assert r["suggested"]["name"] == "Clara"
    assert [x["name"] for x in r["ranking"]] == ["Clara", "Muitas views", "Fraca"]
    assert r["decision"] is None


def test_election_records_choice_with_justification(db):
    a, b = _triage(db, name="A"), _triage(db, name="B", chars={**ALL_TRUE, "visual": False})
    t = _run(db, "concept_analyst", "offer_election", triage_task_ids=[a.id, b.id], chosen_task_id=b.id,
             justification="Nicho que eu conheço")
    r = t.output["result"]
    assert r["decision"] == {"task_id": b.id, "name": "B", "justification": "Nicho que eu conheço"}
    assert any("diferente da indicada" in n for n in t.output["notes"])


def test_election_refuses_bad_choices(db):
    a = _triage(db, name="A")
    d = _triage(db, name="D", signals={**STRONG, "page_active": False})
    cases = [dict(triage_task_ids=[a.id]),  # menos de 2
             dict(triage_task_ids=[a.id, a.id]),  # repetido
             dict(triage_task_ids=[a.id, 999_999]),
             dict(triage_task_ids=[a.id, d.id], chosen_task_id=d.id, justification="x"),  # descartada
             dict(triage_task_ids=[a.id, d.id], chosen_task_id=a.id, justification="  "),  # sem justificativa
             dict(triage_task_ids=[a.id, d.id], chosen_task_id=12345, justification="x")]
    for extra in cases:
        t = _run(db, "concept_analyst", "offer_election", **extra)
        assert t.status == TaskStatus.FAILED, extra


def test_election_refuses_task_of_other_tool(db):
    a = _triage(db, name="A")
    other = _run(db, "adjacency_modeler", "adjacency_check", reference_concept=CONCEPT,
                 new_concept={**CONCEPT, "subnicho": "Mechas"}, means="especificacao")
    t = _run(db, "concept_analyst", "offer_election", triage_task_ids=[a.id, other.id])
    assert t.status == TaskStatus.FAILED and "não é uma triagem" in t.error


# ----------------------------------------------------------------------------------- adjacência
def _adj(db, new, means):
    return _run(db, "adjacency_modeler", "adjacency_check", reference_concept=CONCEPT, new_concept=new, means=means)


def test_adjacency_specification_approved(db):
    r = _adj(db, {**CONCEPT, "subnicho": "Colorimetria para loiros", "persona": "Cabeleireira de salão"},
             "especificacao").output["result"]
    assert r["status"] == "aprovada" and r["changed"] == ["subnicho", "persona"] and r["distance"] == 2


def test_adjacency_copy_detected_ignoring_case_and_accents(db):
    same = {k: v.upper() for k, v in CONCEPT.items()}
    same["formato"] = "PDF  de consulta no celular"  # espaço duplo também não conta
    r = _adj(db, same, "formato").output["result"]
    assert r["status"] == "copia" and r["changed"] == []


def test_adjacency_too_far(db):
    far = {**CONCEPT, "nicho": "Agricultura", "persona": "Produtor de tomate", "dor": "Folhas manchadas",
           "mecanismo": "Fotos de doenças para comparar"}
    r = _adj(db, far, "nicho").output["result"]
    assert r["status"] == "passou_do_ponto" and any("Passou do ponto" in x for x in r["issues"])


def test_adjacency_means_must_match_what_changed(db):
    r = _adj(db, {**CONCEPT, "formato": "Aplicativo de busca"}, "comunicacao").output["result"]
    assert r["status"] == "revisar"
    assert any("pede mudança" in x for x in r["issues"]) and any("deveriam ficar iguais" in x for x in r["issues"])
    ok = _adj(db, {**CONCEPT, "formato": "Aplicativo de busca"}, "formato").output["result"]
    assert ok["status"] == "aprovada"


def test_adjacency_incomplete_new_concept_flagged(db):
    r = _adj(db, {**CONCEPT, "subnicho": "Mechas", "desejo": ""}, "especificacao").output["result"]
    assert r["status"] == "revisar" and any("incompleta" in x for x in r["issues"])


def test_adjacency_rejects_bad_input(db):
    assert _adj(db, CONCEPT, "inventado").status == TaskStatus.FAILED
    t = _run(db, "adjacency_modeler", "adjacency_check", reference_concept={**CONCEPT, "dor": ""},
             new_concept=CONCEPT, means="formato")
    assert t.status == TaskStatus.FAILED and "referência incompleta" in t.error


# ------------------------------------------------------------------------------- kit de lançamento
BONUSES = ["Tabela de neutralização", "Checklist de teste de mecha", "Guia de tempo de pausa", "Cartela de tons"]


def _kit(db, **over):
    data = {"concept": CONCEPT, "product_name": "+100 Consultas Rápidas de Colorimetria", "price_cents": 2790,
            "bonuses": BONUSES, "guarantee_days": 15, **over}
    return _run(db, "offer_builder", "launch_kit", **data)


def test_launch_kit_writes_file_with_concept_and_bonuses(db, tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path))
    t = _kit(db)
    assert t.status == TaskStatus.COMPLETED
    rec = t.output["files"][0]
    path = agent_tools.resolve_artifact(rec)  # confere caminho e SHA-256
    text = path.read_text(encoding="utf-8")
    assert "R$ 27,90" in text and "Garantia: 15 dias" in text and "Página 1" in text
    for b in BONUSES:
        assert b in text
    for v in CONCEPT.values():
        assert v in text
    assert "Não invente depoimentos" in text and "aprovação do proprietário" in text


def test_launch_kit_usd_price(db, tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path))
    t = _kit(db, currency="USD", price_cents=1700, language="English (US)")
    text = agent_tools.resolve_artifact(t.output["files"][0]).read_text(encoding="utf-8")
    assert "US$17.00" in text and "English (US)" in text


def test_launch_kit_rejects_bad_input(db, tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path))
    for over in ({"guarantee_days": 6}, {"guarantee_days": True}, {"bonuses": BONUSES[:3]},
                 {"bonuses": BONUSES[:3] + [BONUSES[0].upper()]}, {"price_cents": 0}, {"currency": "EUR"},
                 {"product_name": " "}, {"concept": {**CONCEPT, "mecanismo": ""}}):
        t = _kit(db, **over)
        assert t.status == TaskStatus.FAILED and not (t.output or {}).get("files"), over


def test_launch_kit_default_guarantee_is_legal_minimum(db, tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path))
    data = {"concept": CONCEPT, "product_name": "Kit", "price_cents": 1990, "bonuses": BONUSES}
    t = _run(db, "offer_builder", "launch_kit", **data)
    assert t.output["result"]["guarantee_days"] == 7


# -------------------------------------------------------------------------------- plano de campanha
HOOKS = {"dor": "Errou a cor da cliente de novo?", "desejo": "Quer acertar a fórmula de primeira?",
         "resultado": "Veja a fórmula certa em 10 segundos"}


def _plan(db, **over):
    data = {"concept": CONCEPT, "product_name": "Consultas de Colorimetria",
            "landing_url": "https://exemplo.com/oferta?ref=1", "hooks": HOOKS, **over}
    return _run(db, "campaign_planner", "campaign_plan", **data)


def test_campaign_plan_links_and_file(db, tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path))
    t = _plan(db)
    r = t.output["result"]
    assert t.status == TaskStatus.COMPLETED and r["hooks_approved"] is True and r["hook_findings"] == []
    q = parse_qs(urlsplit(r["links"]["desejo"]).query)
    assert q["ref"] == ["1"] and q["utm_campaign"] == ["consultas-de-colorimetria"]
    assert q["utm_content"] == ["consultas-de-colorimetria-desejo"] and q["utm_source"] == ["facebook"]
    text = agent_tools.resolve_artifact(t.output["files"][0]).read_text(encoding="utf-8")
    for h in HOOKS.values():
        assert h in text
    assert text.count("Chamada para ação") == 3 and "UTMify" in text and "aprovação do proprietário" in text


def test_campaign_plan_flags_risky_hooks_by_whole_word(db, tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path))
    risky = {**HOOKS, "resultado": "Resultado GARANTIDO sem esforço"}
    r = _plan(db, hooks=risky).output["result"]
    assert r["hooks_approved"] is False and len(r["hook_findings"]) == 2
    fine = {**HOOKS, "dor": "Procura a fórmula toda vez?"}  # "procura" contém "cura", mas não é a palavra
    assert _plan(db, hooks=fine).output["result"]["hooks_approved"] is True


def test_campaign_plan_rejects_bad_input(db, tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path))
    for over in ({"landing_url": "http://exemplo.com"}, {"landing_url": "exemplo.com"},
                 {"hooks": {"dor": "a", "desejo": "b"}}, {"hooks": {"dor": "a", "desejo": "A", "resultado": "c"}},
                 {"concept": {**CONCEPT, "dor": ""}}, {"product_name": ""}):
        t = _plan(db, **over)
        assert t.status == TaskStatus.FAILED, over


def test_concept_elements_match_the_course():
    assert len(CONCEPT_ELEMENTS) == 9 and len(CHARACTERISTICS) == 10
