"""Fase 22: escolha da oferta (Módulo 2, Aula 3) e modelagem por adjacência (Módulo 3, Aula 1)."""
from app.models.entities import TaskStatus
from app.services.low_ticket import ELECTION_CRITERIA, PRODUCT_CHECKS

from tests.test_fase20_low_ticket import CONCEPT, _offer, _run

ALL_PRODUCT = {k: True for k in PRODUCT_CHECKS}


def _triage(db, name="Oferta", signals=None, **offer_extra):
    offer = _offer(name=name, signals=signals)
    offer.update(offer_extra)
    return _run(db, "concept_analyst", "offer_triage", offer=offer)


# ------------------------------------------------------------------------------- triagem: produto
def test_triage_product_checks_all_true_keeps(db):
    r = _triage(db, product_checks=ALL_PRODUCT, persona_level="intermediario").output["result"]
    assert r["verdict"] == "MANTER" and r["product_failed"] == [] and r["persona_level"] == "intermediario"


def test_triage_product_check_false_blocks_manter(db):
    checks = dict(ALL_PRODUCT, facil_de_demonstrar=False)
    r = _triage(db, product_checks=checks).output["result"]
    assert r["verdict"] == "INVESTIGAR"
    assert r["product_failed"] == ["facil_de_demonstrar"]
    assert any("facil_de_demonstrar" in x for x in r["reasons"])


def test_triage_advanced_persona_blocks_manter(db):
    r = _triage(db, persona_level="avancado").output["result"]
    assert r["verdict"] == "INVESTIGAR" and any("avançada" in x for x in r["reasons"])


def test_triage_without_new_fields_behaves_as_before(db):
    r = _triage(db).output["result"]
    assert r["verdict"] == "MANTER" and r["product_checks"] is None and r["demand"] is None


def test_triage_records_demand_evidence(db):
    r = _triage(db, demand={"source": "YouTube: como usar multímetro", "views": 5_800_000}).output["result"]
    assert r["demand"] == {"source": "YouTube: como usar multímetro", "views": 5_800_000}


def test_triage_rejects_bad_new_fields(db):
    for extra in ({"product_checks": {"pronto_pratico_rapido": True}}, {"product_checks": "sim"},
                  {"persona_level": "expert"}, {"demand": {"views": 10}}, {"demand": {"source": "x", "views": -1}}):
        t = _triage(db, **extra)
        assert t.status == TaskStatus.FAILED, extra


def test_trancas_example_from_class(db):
    """Tranças Nagô: 55 mil visualizações, 14 dias de 16 a 29/09 → R$ 1.650 e cerca de R$ 118 por dia."""
    r = _triage(db, name="Tranças Nagô", signals={"views": 55_000, "days_active": 14, "ads_count": 14,
                                                   "page_active": True}).output["result"]
    assert r["verdict"] == "MANTER"
    assert r["estimated_spend_cents"] == 165_000
    assert r["estimated_spend_per_day_cents"] == round(165_000 / 14) == 11_786


# ---------------------------------------------------------------------------------------- eleição
def test_election_tiebreak_by_spend_per_day_before_views(db):
    # Mesma força de concepção; B tem menos visualizações no total, mas gasta mais por dia (está escalando).
    a = _triage(db, name="A", signals={"views": 60_000, "days_active": 59, "ads_count": 8, "page_active": True})
    b = _triage(db, name="B", signals={"views": 50_000, "days_active": 9, "ads_count": 8, "page_active": True})
    r = _run(db, "concept_analyst", "offer_election", triage_task_ids=[a.id, b.id]).output["result"]
    assert r["suggested"]["name"] == "B"
    assert r["criteria"] == list(ELECTION_CRITERIA) and len(r["criteria"]) == 10


def test_election_product_failure_ranks_below(db):
    a = _triage(db, name="Falha produto", product_checks=dict(ALL_PRODUCT, tarefa_especifica=False))
    b = _triage(db, name="Ok", signals={"views": 12_000, "days_active": 8, "ads_count": 5, "page_active": True})
    r = _run(db, "concept_analyst", "offer_election", triage_task_ids=[a.id, b.id]).output["result"]
    assert [x["name"] for x in r["ranking"]] == ["Ok", "Falha produto"]


# -------------------------------------------------------------------------------------- adjacência
def _adj(db, new_changes, means="nicho", **extra):
    new = dict(CONCEPT, **new_changes)
    return _run(db, "adjacency_modeler", "adjacency_check", means=means, reference_concept=CONCEPT,
                new_concept=new, **extra)


PROX_OK = {"situacao_parecida": True, "uso_semelhante": True, "mesmo_mecanismo_resolve": True}
CORE_OK = {"logica_de_compra": True, "principio_da_solucao": True, "tipo_de_ajuda": True, "forma_de_uso": True}


def test_adjacency_proximity_and_core_pass(db):
    r = _adj(db, {"subnicho": "Mechas e luzes"}, means="especificacao", proximity=PROX_OK,
             core_kept=CORE_OK).output["result"]
    assert r["status"] == "aprovada" and r["proximity"] == PROX_OK and r["core_kept"] == CORE_OK


def test_adjacency_proximity_failure_needs_review(db):
    r = _adj(db, {"subnicho": "Mechas e luzes"}, means="especificacao",
             proximity=dict(PROX_OK, mesmo_mecanismo_resolve=False)).output["result"]
    assert r["status"] == "revisar" and any("mesmo_mecanismo_resolve" in x for x in r["issues"])


def test_adjacency_core_changed_needs_review(db):
    r = _adj(db, {"subnicho": "Mechas e luzes"}, means="especificacao",
             core_kept=dict(CORE_OK, logica_de_compra=False)).output["result"]
    assert r["status"] == "revisar" and any("logica_de_compra" in x for x in r["issues"])


def test_adjacency_returns_prompt_for_five_ideas(db):
    r = _adj(db, {"subnicho": "Mechas e luzes"}, means="especificacao").output["result"]
    p = r["ideas_prompt"]
    assert "5 ideias" in p and CONCEPT["mecanismo"] in p and "\n- nicho: " in p


def test_adjacency_rejects_bad_proximity(db):
    for extra in ({"proximity": {"situacao_parecida": True}}, {"core_kept": "sim"}):
        t = _adj(db, {"subnicho": "X"}, means="especificacao", **extra)
        assert t.status == TaskStatus.FAILED, extra
