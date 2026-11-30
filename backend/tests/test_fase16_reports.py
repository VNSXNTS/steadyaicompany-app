"""Fase 16: relatório financeiro, CSV e PDF. Números conferidos à mão (centavos), nada fictício."""
import csv
import io
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.main import app
from app.models.entities import AIUsage, AuditLog, Expense, Product, Sale
from app.services import reports


def at(y, m, d, hh=12, mm=0, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=timezone.utc)


def add_sale(db, gross, fee=0, refunded=0, when=None, product_id=None):
    db.add(Sale(gross_cents=gross, fee_cents=fee, refunded_cents=refunded, product_id=product_id,
                created_at=when or at(2026, 3, 10)))
    db.commit()


def add_expense(db, amount, category="ads", desc="", when=None):
    db.add(Expense(category=category, description=desc, amount_cents=amount, created_at=when or at(2026, 3, 10)))
    db.commit()


MARCH = {"start": "2026-03-01", "end": "2026-03-31"}


def rows_of(resp):
    assert resp.content.startswith(b"\xef\xbb\xbf")
    return list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))


def pdf_text(data: bytes) -> str:
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(data)).pages)


# ---- números ----
def test_empty_period_is_zero_with_null_ratios(client):
    r = client.get("/reports/summary", params=MARCH).json()
    assert r["sales_count"] == 0 and r["gross_revenue_cents"] == 0 and r["profit_cents"] == 0
    assert r["margin_percent"] is None and r["roi_percent"] is None
    assert r["expenses_by_category"] == [] and r["sales_by_product"] == []


def test_totals_net_profit_margin_roi(client, db):
    add_sale(db, 2000, fee=100, refunded=300)   # líquida 1600
    add_sale(db, 1000, fee=50)                  # líquida 950
    add_expense(db, 500, "ads")
    add_expense(db, 250, "tools")
    r = client.get("/reports/summary", params=MARCH).json()
    assert (r["sales_count"], r["gross_revenue_cents"], r["fees_cents"], r["refunds_cents"]) == (2, 3000, 150, 300)
    assert r["net_revenue_cents"] == 2550            # 3000 - 150 - 300
    assert r["expenses_cents"] == 750
    assert r["profit_cents"] == 1800                 # 2550 - 750
    assert r["margin_percent"] == round(1800 / 2550 * 100, 2)
    assert r["roi_percent"] == 240.0                 # 1800 / 750
    assert r["expenses_by_category"] == [{"category": "ads", "amount_cents": 500},
                                         {"category": "tools", "amount_cents": 250}]


def test_margin_null_without_net_revenue_roi_null_without_expenses(client, db):
    add_expense(db, 400)
    r = client.get("/reports/summary", params=MARCH).json()
    assert r["profit_cents"] == -400 and r["margin_percent"] is None and r["roi_percent"] == -100.0
    db.query(Expense).delete(); db.commit()
    add_sale(db, 1000)
    r = client.get("/reports/summary", params=MARCH).json()
    assert r["margin_percent"] == 100.0 and r["roi_percent"] is None


def test_period_is_inclusive_in_utc_and_excludes_neighbours(client, db):
    add_sale(db, 100, when=at(2026, 2, 28, 23, 59, 59))   # fora (antes)
    add_sale(db, 200, when=at(2026, 3, 1, 0, 0, 0))       # dentro (primeiro instante)
    add_sale(db, 400, when=at(2026, 3, 31, 23, 59, 59))   # dentro (último instante)
    add_sale(db, 800, when=at(2026, 4, 1, 0, 0, 0))       # fora (depois)
    r = client.get("/reports/summary", params=MARCH).json()
    assert r["sales_count"] == 2 and r["gross_revenue_cents"] == 600


def test_full_range_matches_dashboard(client, db):
    add_sale(db, 1234, fee=34, refunded=100); add_expense(db, 321)
    d = client.get("/dashboard").json()
    r = client.get("/reports/summary", params={"start": "2000-01-01", "end": "2100-01-01"}).status_code
    assert r == 400  # mais de 366 dias: recusado
    r = client.get("/reports/summary", params={"start": "2026-01-01", "end": "2026-12-31"}).json()
    for k in ("gross_revenue_cents", "fees_cents", "refunds_cents", "net_revenue_cents", "expenses_cents",
              "profit_cents", "margin_percent", "roi_percent"):
        assert r[k] == d[k], k


def test_sales_by_product_and_no_product(client, db):
    p = Product(name="Steady Payoff"); db.add(p); db.commit()
    add_sale(db, 1900, fee=100, product_id=p.id)
    add_sale(db, 500)
    r = client.get("/reports/summary", params=MARCH).json()
    assert r["sales_by_product"] == [
        {"product_id": p.id, "product": "Steady Payoff", "sales_count": 1, "gross_cents": 1900, "net_cents": 1800},
        {"product_id": None, "product": "Sem produto", "sales_count": 1, "gross_cents": 500, "net_cents": 500}]


def test_ai_cost_is_reported_apart_from_profit(client, db):
    db.add(AIUsage(provider="gemini", model="m", cost_micro_usd=2_500_000, created_at=at(2026, 3, 5)))
    db.add(AIUsage(provider="ollama", model="q", cost_micro_usd=0, created_at=at(2026, 4, 5)))  # fora do período
    db.commit()
    r = client.get("/reports/summary", params=MARCH).json()
    assert r["ai_calls"] == 1 and r["ai_cost_usd"] == 2.5 and r["expenses_cents"] == 0 and r["profit_cents"] == 0


# ---- validação e acesso ----
def test_bad_periods_and_auth(client):
    assert client.get("/reports/summary", params={"start": "2026-03-31", "end": "2026-03-01"}).status_code == 400
    assert client.get("/reports/summary", params={"start": "2025-01-01", "end": "2026-01-02"}).status_code == 400
    assert client.get("/reports/summary", params={"start": "ontem"}).status_code == 422
    assert client.get("/reports/export.csv", params={"kind": "tudo", **MARCH}).status_code == 400
    ok = client.get("/reports/summary", params={"start": "2026-01-01", "end": "2026-12-31"})  # 365 dias
    assert ok.status_code == 200
    with TestClient(app) as anon:
        for path in ("/reports/summary", "/reports/export.csv", "/reports/export.pdf"):
            assert anon.get(path, params=MARCH).status_code == 401, path


def test_default_period_is_current_month(client):
    r = client.get("/reports/summary").json()["period"]
    first, today = reports.month_range()
    assert (r["start"], r["end"]) == (first.isoformat(), today.isoformat())


def test_summary_does_not_write_but_export_is_audited(client, db):
    before = db.query(AuditLog).count()
    client.get("/reports/summary", params=MARCH)
    assert db.query(AuditLog).count() == before
    client.get("/reports/export.csv", params={"kind": "sales", **MARCH})
    client.get("/reports/export.pdf", params=MARCH)
    db.expire_all()
    acts = [a.detail for a in db.query(AuditLog).filter(AuditLog.action == "report_exported")]
    assert {a["format"] for a in acts} == {"csv", "pdf"}


# ---- CSV ----
def test_csv_sales_content_and_headers(client, db):
    add_sale(db, 2000, fee=100, refunded=300, when=at(2026, 3, 9))
    resp = client.get("/reports/export.csv", params={"kind": "sales", **MARCH})
    assert resp.headers["content-type"].startswith("text/csv")
    assert "attachment" in resp.headers["content-disposition"] and resp.headers["cache-control"] == "no-store"
    rows = rows_of(resp)
    assert rows[0] == ["id", "date", "product_id", "product", "gross_cents", "fee_cents", "refunded_cents",
                       "net_cents", "experiment_id"]
    assert rows[1][1:] == ["2026-03-09", "", "", "2000", "100", "300", "1600", ""]


def test_csv_neutralises_formula_injection(client, db):
    add_expense(db, 100, category="=HYPERLINK(\"http://x\")", desc="=cmd|' /C calc'!A0")
    add_expense(db, 100, desc="+1+1")
    add_expense(db, 100, desc="@SUM(A1)")
    add_expense(db, 100, desc="-2+3")
    add_expense(db, 100, desc="descrição normal, com vírgula")
    rows = rows_of(client.get("/reports/export.csv", params={"kind": "expenses", **MARCH}))[1:]
    for r in rows[:4]:
        assert r[3].startswith("'") or r[2].startswith("'")
    assert rows[0][2].startswith("'=") and rows[0][3].startswith("'=")
    assert rows[1][3] == "'+1+1" and rows[2][3] == "'@SUM(A1)" and rows[3][3] == "'-2+3"
    assert rows[4][3] == "descrição normal, com vírgula"    # acento e vírgula intactos


def test_safe_cell_leaves_numbers_alone():
    assert reports.safe_cell(-5) == -5 and reports.safe_cell(0) == 0 and reports.safe_cell(None) == ""
    assert reports.safe_cell("\t=x") == "'\t=x" and reports.safe_cell("ok") == "ok"


def test_csv_summary_blank_ratio_when_no_base(client, db):
    add_expense(db, 100)
    rows = dict(rows_of(client.get("/reports/export.csv", params={"kind": "summary", **MARCH}))[1:])
    assert rows["margin_percent"] == "" and rows["profit_cents"] == "-100" and rows["expenses_ads_cents"] == "100"


def test_csv_row_cap(client, db, monkeypatch):
    monkeypatch.setattr(reports, "MAX_ROWS", 2)
    for _ in range(3):
        add_sale(db, 100)
    assert client.get("/reports/export.csv", params={"kind": "sales", **MARCH}).status_code == 400


# ---- PDF ----
def test_pdf_has_real_numbers_and_nd(client, db):
    add_sale(db, 123456, fee=456)       # 1.234,56 bruta; líquida 1.230,00
    resp = client.get("/reports/export.pdf", params=MARCH)
    assert resp.content[:5] == b"%PDF-" and "attachment" in resp.headers["content-disposition"]
    t = pdf_text(resp.content)
    assert "Relatório financeiro" in t and "01/03/2026 a 31/03/2026" in t
    assert "1.234,56" in t and "1.230,00" in t
    assert "n/d" in t                    # ROI sem despesas
    assert "Faturamento não é lucro" in t and "moeda" in t


def test_pdf_survives_markup_in_names(client, db):
    p = Product(name="<b>Ruim</b> & <script>x</script>"); db.add(p); db.commit()
    add_sale(db, 100, product_id=p.id)
    add_expense(db, 100, category="<i>x</i>")
    resp = client.get("/reports/export.pdf", params=MARCH)
    assert resp.status_code == 200 and "<script>" in pdf_text(resp.content)  # texto literal, não interpretado


def test_money_formatting():
    assert reports.fmt_cents(0) == "0,00" and reports.fmt_cents(5) == "0,05"
    assert reports.fmt_cents(123456789) == "1.234.567,89" and reports.fmt_cents(-250) == "-2,50"
    assert reports.fmt_pct(None) == "n/d" and reports.fmt_pct(12.5) == "12,50%"


def test_period_validation_unit():
    reports.validate_period(date(2026, 1, 1), date(2026, 1, 1))
    with pytest.raises(reports.ReportError):
        reports.validate_period(date(2026, 1, 2), date(2026, 1, 1))
