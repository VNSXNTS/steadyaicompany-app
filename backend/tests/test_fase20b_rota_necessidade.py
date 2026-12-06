"""Fase 20b: Route Scout (mais do mesmo × rota alternativa) e Need Validator (necessidade real)."""
from app.models.entities import TaskStatus
from app.services import agent_tools
from app.services.tasks import create_task, run_task

CRITERIA = {"necessidade_reconhecida": True, "sinais_de_procura": True, "publico_alcancavel": True,
            "diferenca_util": True}
OWN = {"promise": "Fazer mechas sozinha em casa", "format": "Guia visual em PDF",
       "differential": "Passo a passo para quem nunca fez, sem cabeleireira"}
CONCEPT = {
    "nicho": "Saúde", "subnicho": "Odontologia", "persona": "Estudante de odontologia",
    "dor": "Não consegue memorizar a anatomia de cabeça e pescoço", "desejo": "Ir bem na prova",
    "pensamento_interno": "É muita coisa para decorar", "resultado_final": "Revisar a matéria em menos tempo",
    "mecanismo": "Resumos esquematizados e ilustrados", "formato": "PDF de consulta",
}
EVIDENCE = {"already_does": True, "difficulty": "Matéria extensa e complexa",
            "current_alternative": "Vídeos soltos no YouTube e livros grossos",
            "demand_source": "Busca 'anatomia cabeça e pescoço' no YouTube", "demand_views": 3_200_000}


def _run(db, agent, tool, **extra):
    t = create_task(db, agent, f"ferramenta {tool}", input={"tool": tool, **extra})
    run_task(db, t)
    return t


def _scout(db, **over):
    data = {"niche": "Cabelo", "own_offer": OWN, "competitors": [], "criteria": CRITERIA, **over}
    return _run(db, "route_scout", "saturation_check", **data)


def _need(db, **over):
    data = {"concept": CONCEPT, "evidence": EVIDENCE, **over}
    return _run(db, "need_validator", "real_need_check", **data)


def _comp(n, **c):
    return [{"name": f"Oferta {k}", "promise": f"Promessa {k}", "format": "PDF", **c} for k in range(n)]


def test_agents_and_tools_registered(client):
    keys = {a["key"] for a in client.get("/agents").json()}
    assert {"route_scout", "need_validator"} <= keys
    tools = {(t["agent_key"], t["tool"]) for t in agent_tools.list_tools()}
    assert {("route_scout", "saturation_check"), ("need_validator", "real_need_check")} <= tools


# --------------------------------------------------------------------------------------- route_scout
def test_alternative_route_with_few_competitors(db):
    r = _scout(db, competitors=_comp(2)).output["result"]
    assert r["verdict"] == "rota_alternativa" and r["saturation"] == "moderado" and r["issues"] == []


def test_saturated_without_real_differential_is_herd(db):
    for diff in ("", "Capa nova e versão premium", "Mais bônus"):
        r = _scout(db, competitors=_comp(5), own_offer={**OWN, "differential": diff}).output["result"]
        assert r["verdict"] == "mais_do_mesmo" and r["saturation"] == "saturado", diff


def test_saturated_with_useful_differential_can_pass(db):
    r = _scout(db, competitors=_comp(6)).output["result"]
    assert r["saturation"] == "saturado" and r["verdict"] == "rota_alternativa"


def test_four_competitors_is_not_saturated(db):
    r = _scout(db, competitors=_comp(4), own_offer={**OWN, "differential": ""}).output["result"]
    assert r["saturation"] == "moderado" and r["verdict"] == "revisar"


def test_same_promise_and_format_is_herd_even_with_differential(db):
    copy = [{"name": "Concorrente", "promise": "fazer MECHAS sozinha em casa", "format": "guia visual em pdf"}]
    r = _scout(db, competitors=copy).output["result"]
    assert r["verdict"] == "mais_do_mesmo" and r["same_as"] == ["Concorrente"]


def test_shallow_word_matches_whole_words_only(db):
    r = _scout(db, own_offer={**OWN, "differential": "Explica a coloração com nomenclatura simples"}).output["result"]
    assert r["shallow_differential"] is False  # "coloração"/"nomenclatura" contêm "cor"/"nome", mas não são as palavras


def test_failed_criteria_and_notes(db):
    t = _scout(db, criteria={**CRITERIA, "publico_alcancavel": False}, audience_size="pequeno")
    r = t.output["result"]
    assert r["verdict"] == "revisar" and r["failed_criteria"] == ["publico_alcancavel"]
    notes = " ".join(t.output["notes"])
    assert "não escalar" in notes and "nada foi buscado" in notes
    none = _scout(db).output["result"]
    assert none["saturation"] == "sem_concorrencia"


def test_no_competitor_note_says_not_proof(db):
    t = _scout(db)
    assert any("não comprova oportunidade" in n for n in t.output["notes"])


def test_scout_rejects_bad_input(db):
    for over in ({"niche": ""}, {"own_offer": {"promise": "x"}}, {"competitors": "x"}, {"competitors": [{}]},
                 {"criteria": {**CRITERIA, "diferenca_util": "sim"}}, {"audience_size": "enorme"}):
        assert _scout(db, **over).status == TaskStatus.FAILED, over


# ------------------------------------------------------------------------------------ need_validator
def test_real_need_passes(db):
    r = _need(db).output["result"]
    assert r["verdict"] == "necessidade_real" and r["issues"] == [] and r["demand_views"] == 3_200_000


def test_person_not_doing_it_yet_has_no_base(db):
    r = _need(db, evidence={**EVIDENCE, "already_does": False}).output["result"]
    assert r["verdict"] == "sem_base" and any("momento de uso" in x for x in r["issues"])


def test_missing_demand_or_alternative_is_weak(db):
    for k in ("demand_source", "current_alternative"):
        r = _need(db, evidence={**EVIDENCE, k: ""}).output["result"]
        assert r["verdict"] == "fraca", k


def test_vague_promise_has_no_base(db):
    r = _need(db, concept={**CONCEPT, "mecanismo": "Ative a energia e descubra o SEGREDO"}).output["result"]
    assert r["verdict"] == "sem_base" and any("mistério" in x for x in r["issues"])
    ok = _need(db, concept={**CONCEPT, "formato": "Fichas de energia elétrica"}).output["result"]
    assert ok["verdict"] == "necessidade_real"  # tema técnico legítimo não é promessa vaga
    fine = _need(db, concept={**CONCEPT, "mecanismo": "Resumos que destravam a memorização"}).output["result"]
    assert fine["verdict"] == "necessidade_real"  # "destravam" não é a palavra "destrave"


def test_incomplete_concept_or_no_difficulty_has_no_base(db):
    assert _need(db, concept={**CONCEPT, "dor": ""}).output["result"]["verdict"] == "sem_base"
    assert _need(db, evidence={**EVIDENCE, "difficulty": " "}).output["result"]["verdict"] == "sem_base"


def test_seasonal_date_window(db):
    ev = {**EVIDENCE, "seasonal_date": "2026-10-12"}
    assert _need(db, evidence=ev, today="2026-09-01").output["result"]["days_until_season"] == 41
    assert _need(db, evidence=ev, today="2026-09-28").output["result"]["verdict"] == "necessidade_real"  # 14 dias
    r = _need(db, evidence=ev, today="2026-09-29").output["result"]
    assert r["verdict"] == "fraca" and r["days_until_season"] == 13
    past = _need(db, evidence=ev, today="2026-10-13").output["result"]
    assert past["verdict"] == "fraca" and any("já passou" in x for x in past["issues"])


def test_need_rejects_bad_input(db):
    for over in ({"evidence": "x"}, {"evidence": {**EVIDENCE, "already_does": "sim"}},
                 {"evidence": {**EVIDENCE, "demand_views": -5}}, {"evidence": {**EVIDENCE, "seasonal_date": "12/10"}},
                 {"today": "amanhã"}, {"concept": None}):
        assert _need(db, **over).status == TaskStatus.FAILED, over
