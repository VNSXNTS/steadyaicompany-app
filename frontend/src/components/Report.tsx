import { useState } from "react";
import { API_BASE, api, type ReportSummary } from "../lib/api";
import { useApi } from "../lib/hooks";
import { int, percent, usd } from "../lib/format";
import { ErrorNote, Field, Loading, Section } from "./ui";

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const defaultRange = () => { const t = new Date(); return { start: iso(new Date(t.getFullYear(), t.getMonth(), 1)), end: iso(t) }; };
const catLabel: Record<string, string> = { ads: "Anúncios", hosting: "Hospedagem", ai: "IA", tools: "Ferramentas", other: "Outros" };

/** Relatório do período: números vindos da API, com exportação CSV/PDF. Baixar passa pelo backend (sessão do cookie). */
export function ReportSection() {
  const [range, setRange] = useState(defaultRange);
  const valid = Boolean(range.start && range.end && range.start <= range.end);
  const qs = `start=${range.start}&end=${range.end}`;
  const r = useApi<ReportSummary | null>(
    () => (valid ? api.get<ReportSummary>(`/reports/summary?${qs}`) : Promise.resolve(null)),
    [range.start, range.end],
  );
  const link = (path: string, label: string) =>
    valid ? <a className="btn btn-small" href={`${API_BASE}${path}${path.includes("?") ? "&" : "?"}${qs}`} download>{label}</a>
          : <span className="btn btn-small" aria-disabled="true" style={{ opacity: 0.5 }}>{label}</span>;
  const d = r.data;

  return (
    <Section title="Relatório do período" note="Somas do que você registrou, em dias UTC (início e fim inclusos). Faturamento não é lucro. Margem e ROI ficam como — quando não há base.">
      <div className="flex flex-wrap gap-4 items-end">
        <Field label="De"><input type="date" className="input" value={range.start} max={range.end || undefined} onChange={(e) => setRange({ ...range, start: e.target.value })} /></Field>
        <Field label="Até"><input type="date" className="input" value={range.end} min={range.start || undefined} onChange={(e) => setRange({ ...range, end: e.target.value })} /></Field>
      </div>
      {!valid && <p role="alert" className="text-sm">Período inválido: a data inicial não pode ser depois da final.</p>}
      {valid && r.loading && !d && <Loading what="relatório" />}
      {valid && r.error && <ErrorNote message={r.error} onRetry={r.reload} />}
      {valid && d && (
        <>
          {d.sales_count === 0 && d.expenses_cents === 0 && <p className="text-muted text-sm">Nenhuma venda ou despesa neste período.</p>}
          <dl className="grid grid-cols-2 md:grid-cols-5 gap-6 m-0">
            {([["Vendas", int(d.sales_count)], ["Receita bruta", usd(d.gross_revenue_cents)], ["Receita líquida", usd(d.net_revenue_cents)],
               ["Despesas", usd(d.expenses_cents)], ["Lucro", usd(d.profit_cents)], ["Taxas", usd(d.fees_cents)],
               ["Reembolsos", usd(d.refunds_cents)], ["Margem", percent(d.margin_percent)], ["ROI", percent(d.roi_percent)]] as [string, string][]).map(([k, v]) => (
              <div key={k}><dt className="text-muted text-sm">{k}</dt><dd className="num display text-2xl m-0">{v}</dd></div>))}
          </dl>
          {d.expenses_by_category.length > 0 && (
            <table className="w-full text-sm"><caption className="text-muted text-left pb-1">Despesas por categoria</caption>
              <tbody>{d.expenses_by_category.map((c) => (
                <tr key={c.category}><td className="py-0.5">{catLabel[c.category] ?? c.category}</td><td className="num text-right">{usd(c.amount_cents)}</td></tr>))}</tbody></table>
          )}
          {d.sales_by_product.length > 0 && (
            <table className="w-full text-sm"><caption className="text-muted text-left pb-1">Vendas por produto</caption>
              <tbody>{d.sales_by_product.map((p) => (
                <tr key={p.product_id ?? "none"}><td className="py-0.5">{p.product}</td><td className="num text-right">{int(p.sales_count)} vendas</td><td className="num text-right">{usd(p.net_cents)} líquidos</td></tr>))}</tbody></table>
          )}
          <p className="text-muted text-sm">Custo de IA medido no período: US$ {d.ai_cost_usd.toFixed(6)} em {int(d.ai_calls)} chamadas (fora do lucro).</p>
        </>
      )}
      <div className="flex flex-wrap gap-3">
        {link("/reports/export.pdf", "Baixar PDF")}
        {link("/reports/export.csv?kind=summary", "CSV do resumo")}
        {link("/reports/export.csv?kind=sales", "CSV das vendas")}
        {link("/reports/export.csv?kind=expenses", "CSV das despesas")}
      </div>
    </Section>
  );
}
