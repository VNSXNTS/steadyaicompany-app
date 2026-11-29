"""Fase 14: landing page, políticas e checklist de 20 itens."""
import pytest

from app.models.entities import TaskStatus
from app.services import agent_tools, landing
from app.services.tasks import create_task, run_task

BASE = dict(price_cents=1900, refund_days=14, business_name="Acme Tools LLC", contact_email="help@acme.example",
            checkout_url="https://pay.example.com/steady", updated_on="2026-11-29")
BOTH = {"professional_review": True, "test_purchase": True}


@pytest.fixture(autouse=True)
def artifacts(tmp_path, monkeypatch):
    monkeypatch.setenv("ARTIFACTS_DIR", str(tmp_path / "artifacts"))
    return tmp_path / "artifacts"


def _status(files, inp=BASE, attested=BOTH):
    return {r["id"]: r["status"] for r in landing.run_checklist(files, landing.validate_params(inp), attested)}


def test_generated_site_passes_all_20_when_owner_attests():
    st = _status(landing.render_site(BASE))
    assert len(st) == 20 and set(st.values()) == {"pass"}


def test_manual_items_are_skipped_without_attestation_never_passed():
    st = _status(landing.render_site(BASE), attested={})
    assert st[19] == "skipped" and st[20] == "skipped" and all(v == "pass" for k, v in st.items() if k < 19)
    assert _status(landing.render_site(BASE), attested={"professional_review": "yes", "test_purchase": 1})[19] == "skipped"


def test_no_checkout_means_notice_and_no_buy_button():
    inp = {**BASE, "checkout_url": None}
    site = landing.render_site(inp)
    assert "Checkout is not open yet" in site["index.html"] and 'class="buy"' not in site["index.html"]
    assert set(_status(site, inp).values()) == {"pass"}


@pytest.mark.parametrize("field", ["price_cents", "refund_days", "business_name", "contact_email", "updated_on"])
def test_owner_decisions_have_no_defaults(field):
    inp = {k: v for k, v in BASE.items() if k != field}
    with pytest.raises(landing.LandingError):
        landing.render_site(inp)


@pytest.mark.parametrize("bad", [{"price_cents": 5}, {"price_cents": True}, {"price_cents": 19.5}, {"refund_days": 0},
                                 {"refund_days": 400}, {"contact_email": "nao-e-email"}, {"business_name": "x"},
                                 {"checkout_url": "http://pay.example.com"}, {"checkout_url": 'https://a.b/"x'},
                                 {"checkout_url": "javascript:alert(1)"}, {"updated_on": "29/11/2026"}])
def test_invalid_params_are_refused(bad):
    with pytest.raises(landing.LandingError):
        landing.render_site({**BASE, **bad})


def test_owner_text_is_html_escaped():
    site = landing.render_site({**BASE, "business_name": 'A<script>alert(1)</script> & Co'})
    assert "<script>" not in site["index.html"] and "A&lt;script&gt;" in site["index.html"]


def test_price_is_formatted_from_cents():
    assert landing.format_price(1900) == "$19" and landing.format_price(1950) == "$19.50"
    assert landing.format_price(123456) == "$1,234.56"
    assert "$19.50" in landing.render_site({**BASE, "price_cents": 1950})["index.html"]


# ------------------------------------------- cada item do checklist tem de PEGAR a violação (testes de mutação)
def _mutate(page, old, new, count=1000):
    site = landing.render_site(BASE)
    assert old in site[page], old
    site[page] = site[page].replace(old, new, count)
    return site


CASES = [
    (1, "index.html", "not financial, legal or tax advice", "financial help"),
    (2, "index.html", "Plan your debt payoff", "Guaranteed results: plan your debt payoff"),
    (2, "index.html", "Plan your debt payoff", "Risk-free: plan your debt payoff"),
    (3, "index.html", "<h2>Price</h2>", "<h2>Price</h2><p>Trusted by 2,000 customers</p>"),
    (3, "index.html", "<h2>Price</h2>", "<h2>Price</h2><p>Rated 5 stars</p>"),
    (3, "index.html", "<h2>Price</h2>", "<h2>Price</h2><p>Save 50% today</p>"),
    (4, "index.html", "Results vary", "Results differ"),
    (5, "index.html", "<h2>Price</h2>", "<h2>Price</h2><p>Hurry, limited time!</p>"),
    (6, "index.html", "EXAMPLE data", "sample data"),
    (7, "index.html", "<h2>Price</h2>", "<h2>Price</h2><p>Was $99</p>"),
    (7, "index.html", "<strong>$19</strong>", "<strong>$29</strong>"),
    (8, "index.html", "PDF guide", "booklet"),
    (9, "index.html", 'href="refund.html"', 'href="index.html"'),
    (9, "index.html", "within 14 days of purchase", "within 30 days of purchase"),
    (9, "refund.html", "within 14 days", "within 90 days"),
    (10, "privacy.html", "We do not sell", "We may share"),
    (10, "index.html", 'href="privacy.html"', 'href="index.html"'),
    (11, "refund.html", 'href="mailto:help@acme.example"', 'href="mailto:other@x.example"'),
    (12, "privacy.html", "&copy; Acme Tools LLC", "&copy; Someone Else"),
    (13, "index.html", "is not affiliated with any bank, lender", "is a bank"),
    (14, "index.html", "<h1>Steady Payoff: a debt payoff planner for variable income</h1>",
     "<h1>A</h1><h1>B</h1>"),
    (14, "refund.html", '<meta name="description" content="Refund policy for Steady Payoff.">', ""),
    (14, "privacy.html", "<title>Privacy policy - Steady Payoff</title>", "<title></title>"),
    (15, "index.html", '<html lang="en">', '<html lang="pt">'),
    (15, "refund.html", '<meta name="viewport" content="width=device-width, initial-scale=1">', ""),
    (16, "index.html", 'href="https://pay.example.com/steady"', 'href="https://evil.example.com/pay"'),
    (17, "index.html", "<h2>Price</h2>", '<script>x()</script><h2>Price</h2>'),
    (17, "index.html", "<h2>Price</h2>", '<iframe src="x"></iframe><h2>Price</h2>'),
    (17, "refund.html", "<style>", '<link rel="stylesheet" href="https://cdn.example.com/a.css"><style>'),
    (18, "index.html", "<h2>Price</h2>", '<img src="a.png"><h2>Price</h2>'),
    (18, "index.html", 'href="refund.html">refund policy', 'href="refunds.html">refund policy'),
    (18, "index.html", 'href="refund.html">refund policy', 'href="#">refund policy'),
]


@pytest.mark.parametrize("item,page,old,new", CASES)
def test_checklist_catches_violation(item, page, old, new):
    st = _status(_mutate(page, old, new))
    assert st[item] == "fail", (item, st)


def test_buy_button_without_checkout_and_missing_page_are_caught():
    inp = {**BASE, "checkout_url": None}
    site = landing.render_site(inp)
    site["index.html"] = site["index.html"].replace("Checkout is not open yet. Check back soon.",
                                                    '<a href="https://pay.example.com">Buy now</a>')
    assert _status(site, inp)[16] == "fail"
    site = landing.render_site(BASE)
    del site["privacy.html"]
    st = _status(site)
    assert st[11] == st[12] == st[14] == st[15] == "fail"


def test_a_clean_site_has_no_false_positive_on_any_item():
    # contrapartida das mutações: sem alteração, NENHUM item falha (evita checagem que reprova tudo)
    assert "fail" not in _status(landing.render_site(BASE)).values()


# ------------------------------------------------------------------------------------- ferramentas
def _run(db, agent, tool, **inp):
    t = create_task(db, agent, f"f14 {tool}", input={"tool": tool, **inp})
    run_task(db, t)
    return t


def _gen(db, **over):
    return _run(db, "sales_manager", "steady_payoff_landing", **{**BASE, **over})


def test_landing_tool_writes_three_pages_with_hashes_and_policy_warning(db, artifacts):
    t = _gen(db)
    assert t.status == TaskStatus.COMPLETED, t.error
    recs = t.output["files"]
    assert [r["path"].rsplit("/", 1)[1] for r in recs] == ["index.html", "refund.html", "privacy.html"]
    assert all(len(r["sha256"]) == 64 and (artifacts / r["path"]).is_file() for r in recs)
    assert any("revisão de um profissional" in n for n in t.output["notes"])


def test_landing_tool_refuses_without_owner_decisions(db):
    t = _gen(db, refund_days=None)
    assert t.status == TaskStatus.FAILED and "refund_days" in t.error


def test_review_landing_approves_only_with_both_attestations(db):
    g = _gen(db)
    gaps = _run(db, "quality_guardian", "review_landing", product_task_id=g.id).output["result"]
    assert gaps["verdict"] == "approved_with_gaps" and len(gaps["checks"]) == 20
    assert [c["status"] for c in gaps["checks"]].count("skipped") == 2
    ok = _run(db, "quality_guardian", "review_landing", product_task_id=g.id, attested=BOTH).output["result"]
    assert ok["verdict"] == "approved" and all(c["status"] == "pass" for c in ok["checks"])
    one = _run(db, "quality_guardian", "review_landing", product_task_id=g.id,
               attested={"professional_review": True}).output["result"]
    assert one["verdict"] == "approved_with_gaps"


def test_review_landing_rejects_tampered_file_by_hash(db, artifacts):
    g = _gen(db)
    p = artifacts / g.output["files"][0]["path"]
    p.write_text(p.read_text() + "<!-- x -->")
    res = _run(db, "quality_guardian", "review_landing", product_task_id=g.id, attested=BOTH).output["result"]
    assert res["verdict"] == "rejected" and "SHA-256" in res["checks"][0]["detail"]


def test_review_landing_rejects_edited_content_even_with_valid_hash(db, artifacts):
    g = _gen(db)
    p = artifacts / g.output["files"][0]["path"]
    p.write_text(p.read_text().replace("Results vary", "Results are certain"))
    g.output = {**g.output, "files": [agent_tools._file_record(p)] + g.output["files"][1:]}
    db.commit()
    res = _run(db, "quality_guardian", "review_landing", product_task_id=g.id, attested=BOTH).output["result"]
    assert res["verdict"] == "rejected"
    assert [c["name"] for c in res["checks"] if c["status"] == "fail"] == ["04. Aviso de que os resultados variam"]


def test_review_landing_needs_a_landing_task(db):
    t = _run(db, "quality_guardian", "review_landing", product_task_id=999)
    assert t.status == TaskStatus.FAILED and "steady_payoff_landing" in t.error


def test_landing_file_download_over_api(client, db):
    g = _gen(db)
    r = client.get(f"/tasks/{g.id}/files/0")
    assert r.status_code == 200 and b"<h1>" in r.content and b"Acme Tools LLC" in r.content
