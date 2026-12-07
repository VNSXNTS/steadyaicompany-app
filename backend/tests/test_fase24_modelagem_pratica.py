"""Fase 24: modelagem prática (Módulo 3, Aula 2): comparar ideias, descartar, sugerir e checagem final."""
from app.models.entities import TaskStatus
from app.services.low_ticket import COMPARE_CHECKS, FINAL_CHECK

from tests.test_fase20_low_ticket import CONCEPT, _run

OK = {k: True for k in COMPARE_CHECKS}


def _idea(name, changes, means="especificacao", checks=None, views=None, **extra):
    d = {"name": name, "means": means, "new_concept": dict(CONCEPT, **changes), "checks": checks or OK}
    if views is not None:
        d["demand"] = {"source": "YouTube", "views": views}
    d.update(extra)
    return d


def _cmp(db, ideas, **extra):
    return _run(db, "adjacency_modeler", "modeling_compare", reference_concept=CONCEPT, ideas=ideas, **extra)


def test_compare_ranks_by_demand_then_fidelity(db):
    a = _idea("Alicate amperímetro", {"subnicho": "Alicate amperímetro"}, views=917_000)
    b = _idea("Multímetro no split", {"subnicho": "Ar-condicionado split"}, views=4_000)
    r = _cmp(db, [b, a]).output["result"]
    assert [x["name"] for x in r["ranking"]] == ["Alicate amperímetro", "Multímetro no split"]
    assert r["suggested"]["name"] == "Alicate amperímetro" and r["decision"] is None and r["plan_b"] is None
    assert "Alicate amperímetro" in r["demand_prompt"] and "10 palavras-chave" in r["demand_prompt"]


def test_compare_without_demand_prefers_fewer_changes(db):
    near = _idea("Perto", {"subnicho": "X"})
    far = _idea("Longe", {"subnicho": "Y", "formato": "Planilha"}, means="formato")
    r = _cmp(db, [far, near]).output["result"]
    assert r["ranking"][0]["name"] == "Perto"
    assert any("sem procura medida" in n for n in _cmp(db, [far, near]).output["notes"])


def test_compare_discards_failed_check_copy_and_too_far(db):
    fail = _idea("Sem necessidade", {"subnicho": "Z"}, checks=dict(OK, existe_necessidade=False))
    copy = _idea("Cópia", {})
    too_far = _idea("Distante", {"nicho": "a", "persona": "b", "dor": "c", "mecanismo": "d"}, means="nicho")
    good = _idea("Boa", {"subnicho": "W"})
    r = _cmp(db, [fail, copy, too_far, good]).output["result"]
    assert [x["name"] for x in r["ranking"]] == ["Boa"]
    reasons = {x["name"]: x["discard_reason"] for x in r["discarded"]}
    assert "existe_necessidade" in reasons["Sem necessidade"]
    assert "cópia" in reasons["Cópia"] and "Passou do ponto" in reasons["Distante"]


def test_compare_plan_b_when_nothing_fits(db):
    r = _cmp(db, [_idea("A", {}), _idea("B", {"subnicho": "Q"}, checks=dict(OK, publico_proximo=False))]).output
    assert r["result"]["ranking"] == [] and r["result"]["suggested"] is None
    assert "especificacao" in r["result"]["plan_b"]


def test_compare_records_human_decision_with_concept_prompt(db):
    ideas = [_idea("Alicate amperímetro", {"subnicho": "Alicate"}), _idea("Split", {"subnicho": "Split"})]
    r = _cmp(db, ideas, chosen_index=0,
             justification="Modelagem fiel, nome próprio e muita procura no YouTube").output["result"]
    assert r["decision"]["name"] == "Alicate amperímetro"
    assert "Não transforme o material em outra coisa" in r["decision"]["concept_prompt"]


def test_compare_rejects_bad_input(db):
    good = _idea("A", {"subnicho": "X"})
    discarded = _idea("C", {})
    cases = [dict(ideas=[good]), dict(ideas=[good] * 6), dict(ideas=[good, {"means": "nicho"}]),
             dict(ideas=[good, _idea("B", {"subnicho": "Y"}, means="outro")]),
             dict(ideas=[good, {**_idea("B", {"subnicho": "Y"}), "checks": {"situacao_parecida": True}}]),
             dict(ideas=[good, {k: v for k, v in _idea("B", {"subnicho": "Y"}).items() if k != "checks"}]),
             dict(ideas=[good, _idea("B", {"subnicho": "Y"}, demand={"views": 1})]),
             dict(ideas=[good, discarded], chosen_index=1, justification="x" * 30),
             dict(ideas=[good, _idea("B", {"subnicho": "Y"})], chosen_index=0, justification="curta")]
    for kw in cases:
        t = _run(db, "adjacency_modeler", "modeling_compare", reference_concept=CONCEPT, **kw)
        assert t.status == TaskStatus.FAILED, kw


def test_adjacency_final_check(db):
    new = dict(CONCEPT, subnicho="Alicate amperímetro")
    fc = {k: True for k in FINAL_CHECK}
    ok = _run(db, "adjacency_modeler", "adjacency_check", means="especificacao", reference_concept=CONCEPT,
              new_concept=new, final_check=fc).output["result"]
    assert ok["status"] == "aprovada" and ok["final_check"] == fc
    bad = _run(db, "adjacency_modeler", "adjacency_check", means="especificacao", reference_concept=CONCEPT,
               new_concept=new, final_check=dict(fc, dor_especifica=False)).output["result"]
    assert bad["status"] == "revisar" and any("dor_especifica" in x for x in bad["issues"])
    t = _run(db, "adjacency_modeler", "adjacency_check", means="especificacao", reference_concept=CONCEPT,
             new_concept=new, final_check={"publico_claro": True})
    assert t.status == TaskStatus.FAILED


def test_demand_beats_fidelity(db):
    # Ambas aprovadas no meio 'especificacao'. A mais fiel (1 mudança) tem pouca procura; a outra muda 2 elementos
    # (subnicho e persona), mas tem muita procura medida: a procura decide antes da distância.
    fiel = _idea("Fiel", {"subnicho": "X"}, views=1_000)
    procurada = _idea("Procurada", {"subnicho": "Y", "persona": "Técnicos de refrigeração"}, views=500_000)
    r = _cmp(db, [fiel, procurada]).output["result"]
    assert [x["status"] for x in r["ranking"]] == ["aprovada", "aprovada"]
    assert [x["name"] for x in r["ranking"]] == ["Procurada", "Fiel"]
