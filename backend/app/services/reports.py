"""Relatórios financeiros (Fase 16): resumo do período, CSV e PDF.

Tudo vem do banco, em centavos inteiros. Receita líquida = bruta - taxas - reembolsos; lucro = líquida - despesas.
Margem e ROI são None quando não há base (receita líquida <= 0 / nenhuma despesa): nunca um 0% inventado.
Vendas e despesas gerais NÃO registram moeda: o relatório só soma o que foi lançado e diz isso no PDF.
O período é em dias UTC, início e fim inclusos. Nada aqui grava, publica ou envia.
"""
import csv
import io
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import AIUsage, Expense, Product, Sale

MAX_DAYS = 366
MAX_ROWS = 50_000
MICRO = 1_000_000
CSV_KINDS = ("summary", "sales", "expenses")
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


class ReportError(ValueError):
    pass


def month_range(today: date | None = None) -> tuple[date, date]:
    today = today or datetime.now(timezone.utc).date()
    return today.replace(day=1), today


def validate_period(start: date, end: date) -> None:
    if start > end:
        raise ReportError("A data inicial não pode ser depois da final")
    if (end - start).days + 1 > MAX_DAYS:
        raise ReportError(f"Período máximo: {MAX_DAYS} dias")


def _bounds(start: date, end: date) -> tuple[datetime, datetime]:
    lo = datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc)
    hi = datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    return lo, hi


def _ratios(net: int, expenses: int, profit: int) -> tuple[float | None, float | None]:
    margin = round(profit / net * 100, 2) if net > 0 else None
    roi = round(profit / expenses * 100, 2) if expenses > 0 else None
    return margin, roi


def build_summary(db: Session, start: date, end: date) -> dict:
    validate_period(start, end)
    lo, hi = _bounds(start, end)
    in_sales = (Sale.created_at >= lo, Sale.created_at < hi)
    in_exp = (Expense.created_at >= lo, Expense.created_at < hi)

    count, gross, fees, refunds = db.execute(
        select(func.count(), func.coalesce(func.sum(Sale.gross_cents), 0), func.coalesce(func.sum(Sale.fee_cents), 0),
               func.coalesce(func.sum(Sale.refunded_cents), 0)).where(*in_sales)).one()
    expenses = db.scalar(select(func.coalesce(func.sum(Expense.amount_cents), 0)).where(*in_exp)) or 0
    net = gross - fees - refunds
    profit = net - expenses
    margin, roi = _ratios(net, expenses, profit)

    by_category = [
        {"category": c, "amount_cents": a}
        for c, a in db.execute(select(Expense.category, func.sum(Expense.amount_cents)).where(*in_exp)
                               .group_by(Expense.category).order_by(func.sum(Expense.amount_cents).desc(),
                                                                    Expense.category)).all()]

    names = {pid: name for pid, name in db.execute(select(Product.id, Product.name)).all()}
    by_product = []
    for pid, n, g, f, r in db.execute(
            select(Sale.product_id, func.count(), func.sum(Sale.gross_cents), func.sum(Sale.fee_cents),
                   func.sum(Sale.refunded_cents)).where(*in_sales).group_by(Sale.product_id)).all():
        by_product.append({"product_id": pid, "product": names.get(pid, "Sem produto") if pid else "Sem produto",
                           "sales_count": n, "gross_cents": g, "net_cents": g - f - r})
    by_product.sort(key=lambda p: (-p["net_cents"], p["product"]))

    ai_micro, ai_calls = db.execute(
        select(func.coalesce(func.sum(AIUsage.cost_micro_usd), 0), func.count())
        .where(AIUsage.created_at >= lo, AIUsage.created_at < hi)).one()

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat(), "timezone": "UTC"},
        "sales_count": count,
        "gross_revenue_cents": gross, "fees_cents": fees, "refunds_cents": refunds,
        "net_revenue_cents": net, "expenses_cents": expenses, "profit_cents": profit,
        "margin_percent": margin, "roi_percent": roi,
        "expenses_by_category": by_category, "sales_by_product": by_product,
        "ai_calls": ai_calls, "ai_cost_usd": round(ai_micro / MICRO, 6),
        "notes": ["Vendas e despesas gerais não registram moeda: os valores são a soma do que foi lançado.",
                  "Custo de IA (ai_usage) é medido em dólar e fica fora do lucro; despesas de IA lançadas à mão "
                  "(categoria ai) já entram em despesas.",
                  "Faturamento não é lucro. Margem e ROI aparecem como n/d quando não há base."],
    }


def safe_cell(value) -> str | int:
    """Neutraliza injeção de fórmula em planilhas: texto que começa com = + - @ vira texto literal."""
    if isinstance(value, bool) or isinstance(value, int):
        return value
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


def _csv(rows: list[list], header: list[str]) -> bytes:
    out = io.StringIO(newline="")
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(header)
    for r in rows:
        w.writerow([safe_cell(c) for c in r])
    return b"\xef\xbb\xbf" + out.getvalue().encode("utf-8")  # BOM: o Excel abre os acentos certos


def build_csv(db: Session, kind: str, start: date, end: date) -> bytes:
    validate_period(start, end)
    if kind not in CSV_KINDS:
        raise ReportError(f"Tipo inválido: use {', '.join(CSV_KINDS)}")
    lo, hi = _bounds(start, end)
    if kind == "summary":
        sm = build_summary(db, start, end)
        rows = [[k, "" if sm[k] is None else sm[k]] for k in (
            "sales_count", "gross_revenue_cents", "fees_cents", "refunds_cents", "net_revenue_cents",
            "expenses_cents", "profit_cents", "margin_percent", "roi_percent")]
        rows += [[f"expenses_{c['category']}_cents", c["amount_cents"]] for c in sm["expenses_by_category"]]
        return _csv(rows, ["metric", "value"])
    names = {pid: name for pid, name in db.execute(select(Product.id, Product.name)).all()}
    if kind == "sales":
        found = db.scalars(select(Sale).where(Sale.created_at >= lo, Sale.created_at < hi)
                           .order_by(Sale.created_at, Sale.id).limit(MAX_ROWS + 1)).all()
        if len(found) > MAX_ROWS:
            raise ReportError("Linhas demais: reduza o período")
        return _csv([[x.id, x.created_at.date().isoformat(), x.product_id or "", names.get(x.product_id, ""),
                      x.gross_cents, x.fee_cents, x.refunded_cents, x.gross_cents - x.fee_cents - x.refunded_cents,
                      x.experiment_id or ""] for x in found],
                    ["id", "date", "product_id", "product", "gross_cents", "fee_cents", "refunded_cents",
                     "net_cents", "experiment_id"])
    found = db.scalars(select(Expense).where(Expense.created_at >= lo, Expense.created_at < hi)
                       .order_by(Expense.created_at, Expense.id).limit(MAX_ROWS + 1)).all()
    if len(found) > MAX_ROWS:
        raise ReportError("Linhas demais: reduza o período")
    return _csv([[x.id, x.created_at.date().isoformat(), x.category, x.description, x.amount_cents,
                  x.experiment_id or ""] for x in found],
                ["id", "date", "category", "description", "amount_cents", "experiment_id"])


def fmt_cents(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    reais, c = divmod(abs(int(cents)), 100)
    return f"{sign}{reais:,}".replace(",", ".") + f",{c:02d}"


def fmt_pct(value: float | None) -> str:
    return "n/d" if value is None else f"{value:.2f}%".replace(".", ",")


def build_pdf(db: Session, start: date, end: date) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    sm = build_summary(db, start, end)
    styles = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                            bottomMargin=18 * mm, title=f"Relatório financeiro {start} a {end}",
                            author="Steady AI Company", invariant=1)

    def table(data, widths):
        t = Table(data, colWidths=widths, hAlign="LEFT")
        t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                               ("ALIGN", (1, 0), (-1, -1), "RIGHT")]))
        return t

    story = [Paragraph("Relatório financeiro", styles["Title"]),
             Paragraph(f"Período: {start.strftime('%d/%m/%Y')} a {end.strftime('%d/%m/%Y')} (dias UTC)",
                       styles["Normal"]), Spacer(1, 6 * mm),
             table([["Item", "Valor"],
                    ["Vendas", str(sm["sales_count"])],
                    ["Receita bruta", fmt_cents(sm["gross_revenue_cents"])],
                    ["Taxas", fmt_cents(sm["fees_cents"])],
                    ["Reembolsos", fmt_cents(sm["refunds_cents"])],
                    ["Receita líquida", fmt_cents(sm["net_revenue_cents"])],
                    ["Despesas", fmt_cents(sm["expenses_cents"])],
                    ["Lucro", fmt_cents(sm["profit_cents"])],
                    ["Margem", fmt_pct(sm["margin_percent"])],
                    ["ROI", fmt_pct(sm["roi_percent"])]], [80 * mm, 50 * mm]), Spacer(1, 6 * mm)]
    if sm["expenses_by_category"]:
        story += [Paragraph("Despesas por categoria", styles["Heading3"]),
                  table([["Categoria", "Valor"]] + [[escape(c["category"]), fmt_cents(c["amount_cents"])]
                                                    for c in sm["expenses_by_category"]], [80 * mm, 50 * mm]),
                  Spacer(1, 6 * mm)]
    if sm["sales_by_product"]:
        story += [Paragraph("Vendas por produto", styles["Heading3"]),
                  table([["Produto", "Vendas", "Líquida"]] + [
                      [Paragraph(escape(p["product"]), styles["Normal"]), str(p["sales_count"]),
                       fmt_cents(p["net_cents"])] for p in sm["sales_by_product"]], [80 * mm, 25 * mm, 40 * mm]),
                  Spacer(1, 6 * mm)]
    story.append(Paragraph(f"Custo de IA medido no período: US$ {sm['ai_cost_usd']:.6f} em {sm['ai_calls']} "
                           "chamadas (fora do lucro acima).", styles["Normal"]))
    story.append(Spacer(1, 4 * mm))
    for n in sm["notes"]:
        story.append(Paragraph("• " + escape(n), styles["Normal"]))
    doc.build(story)
    return buf.getvalue()
