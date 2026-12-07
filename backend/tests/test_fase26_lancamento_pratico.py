"""Fase 26: lançamento na prática (Módulo 4 e 5): kit com dois planos e conferência antes de publicar."""
import copy

import pytest

from app.models.entities import TaskStatus
from tests.test_fase20_low_ticket import CONCEPT, _run

B = "https://pay.hotmart.com/B123"
C = "https://pay.hotmart.com/C456"
OK = {
    "material": {"capa_separada": True, "paginas_numeradas": True, "pdf_completo": True},
    "members_area": {"pdf_na_area_de_membros": True, "area_publicada": True},
    "tests": {"conferida_no_computador": True, "conferida_no_celular": True, "links_abertos": True,
              "compra_teste": True},
    "plans": [{"name": "Plano básico", "price_cents": 1790, "checkout_url": B, "button_urls": [B, B]},
              {"name": "Plano completo", "price_cents": 2790, "checkout_url": C, "button_urls": [C]}],
    "old_links": ["https://pay.hotmart.com/ANTIGO"],
    "page_refund_days": 7, "platform_refund_days": 7,
    "bonuses": [{"name": f"Bônus {n}", "image": f"bonus{n}.webp"} for n in range(1, 5)],
    "page_images": ["mockup.webp", "mockup-completo.webp"],
    "carousel_pages": list(range(2, 12)), "print_pages": list(range(1, 14)),
}


def _check(db, **changes):
    data = copy.deepcopy(OK)
    data.update(changes)
    t = _run(db, "offer_builder", "launch_check", **data)
    assert t.status == TaskStatus.COMPLETED, t.error
    return t.output["result"]


def test_launch_check_ready_when_everything_is_right(db):
    r = _check(db)
    assert r["ready"] is True and r["blocking"] == [] and r["warnings"] == []


def test_refund_days_must_match_page_and_platform(db):
    r = _check(db, page_refund_days=15, platform_refund_days=7)
    assert r["ready"] is False
    assert any("15 dias" in b and "7" in b for b in r["blocking"])


def test_refund_below_legal_minimum_blocks(db):
    r = _check(db, page_refund_days=5, platform_refund_days=5)
    assert any("abaixo de 7" in b for b in r["blocking"])


def test_button_with_other_plan_link_blocks(db):
    plans = copy.deepcopy(OK["plans"])
    plans[0]["button_urls"] = [B, C]
    r = _check(db, plans=plans)
    assert r["ready"] is False and any("Plano básico: 1 botão" in b for b in r["blocking"])


def test_same_checkout_on_two_plans_blocks(db):
    plans = copy.deepcopy(OK["plans"])
    plans[1]["checkout_url"] = B
    plans[1]["button_urls"] = [B]
    r = _check(db, plans=plans)
    assert any("planos misturados" in b for b in r["blocking"])


def test_old_link_blocks(db):
    old = "https://pay.hotmart.com/ANTIGO"
    plans = copy.deepcopy(OK["plans"])
    plans[0]["checkout_url"] = old
    plans[0]["button_urls"] = [old]
    r = _check(db, plans=plans)
    assert any("link antigo" in b for b in r["blocking"])


def test_checkout_without_https_blocks(db):
    plans = copy.deepcopy(OK["plans"])
    plans[0]["checkout_url"] = "http://x"
    plans[0]["button_urls"] = ["http://x"]
    r = _check(db, plans=plans)
    assert any("sem https" in b for b in r["blocking"])


@pytest.mark.parametrize("field,key", [("material", "pdf_completo"), ("members_area", "area_publicada"),
                                       ("tests", "conferida_no_celular")])
def test_unconfirmed_step_blocks(db, field, key):
    r = _check(db, **{field: {**OK[field], key: False}})
    assert r["ready"] is False and any(key.replace("_", " ") in b for b in r["blocking"])


def test_missing_test_purchase_only_warns(db):
    r = _check(db, tests={**OK["tests"], "compra_teste": False})
    assert r["ready"] is True and any("Compra-teste" in w for w in r["warnings"])


def test_bonus_image_reused_blocks(db):
    bonuses = copy.deepcopy(OK["bonuses"])
    bonuses[1]["image"] = bonuses[0]["image"]
    r = _check(db, bonuses=bonuses)
    assert any("mesma imagem" in b for b in r["blocking"])


def test_images_carousel_and_print_only_warn(db):
    r = _check(db, page_images=["mockup.png"], carousel_pages=[1, 2, 3], print_pages=[1, 2])
    assert r["ready"] is True
    w = " ".join(r["warnings"])
    assert "WebP" in w and "Carrossel com 3" in w and "capa + 12" in w and "capa (página 1" in w


@pytest.mark.parametrize("bad", [{"material": {"capa_separada": True}}, {"plans": []},
                                 {"page_refund_days": "7"}, {"plans": [{"name": "X", "price_cents": 100,
                                                                        "checkout_url": B, "button_urls": []}]}])
def test_launch_check_rejects_bad_input(db, bad):
    data = copy.deepcopy(OK)
    data.update(bad)
    t = _run(db, "offer_builder", "launch_check", **data)
    assert t.status == TaskStatus.FAILED


def _kit(db, **extra):
    return _run(db, "offer_builder", "launch_kit", concept=CONCEPT, product_name="Guia Visual X",
                price_cents=1790, bonuses=["A", "B", "C", "D"], **extra)


def test_launch_kit_two_plans_and_lesson_steps(db, tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path))
    t = _kit(db, complete_price_cents=2790, guarantee_days=7)
    assert t.status == TaskStatus.COMPLETED, t.error
    from app.services import agent_tools
    md = agent_tools.resolve_artifact(t.output["files"][0]).read_text(encoding="utf-8")
    assert "plano básico R$ 17,90" in md and "plano completo R$ 27,90" in md
    assert "complementos" in md and "como arquivo" in md and "WebP" in md
    assert "Prazo de reembolso igual" in md and "Baixe o material aqui" in md and "launch_check" in md
    assert t.output["result"]["complete_price_cents"] == 2790


def test_launch_kit_complete_price_must_be_higher(db):
    assert _kit(db, complete_price_cents=1790).status == TaskStatus.FAILED


def test_launch_kit_single_plan_still_works(db, tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path))
    t = _kit(db)
    assert t.status == TaskStatus.COMPLETED and t.output["result"]["complete_price_cents"] is None
