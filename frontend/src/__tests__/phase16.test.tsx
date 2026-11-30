import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ReportSection } from "../components/Report";

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status });
afterEach(() => vi.unstubAllGlobals());

const summary = (o = {}) => ({
  period: { start: "2026-03-01", end: "2026-03-31", timezone: "UTC" },
  sales_count: 2, gross_revenue_cents: 300000, fees_cents: 15000, refunds_cents: 30000, net_revenue_cents: 255000,
  expenses_cents: 75000, profit_cents: 180000, margin_percent: 70.59, roi_percent: 240,
  expenses_by_category: [{ category: "ads", amount_cents: 50000 }], sales_by_product: [
    { product_id: 1, product: "Steady Payoff", sales_count: 2, gross_cents: 300000, net_cents: 255000 }],
  ai_calls: 3, ai_cost_usd: 0.5, notes: [], ...o });

describe("Relatório do período", () => {
  it("busca o resumo do período e mostra números reais e links de download com o mesmo período", async () => {
    const fetch = vi.fn((_url: string) => Promise.resolve(json(summary())));
    vi.stubGlobal("fetch", fetch);
    render(<ReportSection />);
    expect(await screen.findByText(/Steady Payoff/)).toBeInTheDocument();
    expect(screen.getByText("Receita líquida").nextElementSibling).toHaveTextContent("2.550,00");
    expect(screen.getByText("Lucro").nextElementSibling).toHaveTextContent("1.800,00");
    expect(screen.getByText("Margem").nextElementSibling).toHaveTextContent("70,6%");
    expect(screen.getByText("240%")).toBeInTheDocument();
    const url = String(fetch.mock.calls[0][0]);
    const [, qs] = url.split("?");
    expect(url).toContain("/reports/summary?start=");
    expect(screen.getByRole("link", { name: "Baixar PDF" })).toHaveAttribute("href", `/reports/export.pdf?${qs}`);
    expect(screen.getByRole("link", { name: "CSV das vendas" })).toHaveAttribute("href", `/reports/export.csv?kind=sales&${qs}`);
    expect(screen.getByRole("link", { name: "CSV das despesas" })).toHaveAttribute("href", `/reports/export.csv?kind=expenses&${qs}`);
  });

  it("margem e ROI nulos aparecem como traço, nunca 0%", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(json(summary({ margin_percent: null, roi_percent: null, sales_count: 0, expenses_cents: 0, gross_revenue_cents: 0, net_revenue_cents: 0, profit_cents: 0, fees_cents: 0, refunds_cents: 0, expenses_by_category: [], sales_by_product: [] })))));
    render(<ReportSection />);
    expect(await screen.findByText(/Nenhuma venda ou despesa neste período/)).toBeInTheDocument();
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(2);
    expect(screen.queryByText("0%")).not.toBeInTheDocument();
  });

  it("trocar a data refaz a busca e atualiza os links", async () => {
    const fetch = vi.fn((_url: string) => Promise.resolve(json(summary())));
    vi.stubGlobal("fetch", fetch);
    render(<ReportSection />);
    await screen.findByText(/Steady Payoff/);
    fireEvent.change(screen.getByLabelText("De"), { target: { value: "2026-01-05" } });
    await waitFor(() => expect(fetch.mock.calls.some((c) => String(c[0]).includes("start=2026-01-05"))).toBe(true));
    expect(screen.getByRole("link", { name: "Baixar PDF" }).getAttribute("href")).toContain("start=2026-01-05");
  });

  it("período invertido avisa, não chama a API de novo e desliga os downloads", async () => {
    const fetch = vi.fn((_url: string) => Promise.resolve(json(summary())));
    vi.stubGlobal("fetch", fetch);
    render(<ReportSection />);
    await screen.findByText(/Steady Payoff/);
    const calls = fetch.mock.calls.length;
    fireEvent.change(screen.getByLabelText("De"), { target: { value: "2999-01-01" } });
    expect(await screen.findByRole("alert")).toHaveTextContent(/Período inválido/);
    expect(screen.queryByRole("link", { name: "Baixar PDF" })).not.toBeInTheDocument();
    expect(screen.getByText("Baixar PDF")).toHaveAttribute("aria-disabled", "true");
    expect(fetch.mock.calls.length).toBe(calls);
  });

  it("mostra o erro do servidor com botão de tentar de novo", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(json({ detail: "Período máximo: 366 dias" }, 400))));
    render(<ReportSection />);
    expect(await screen.findByText(/Período máximo: 366 dias/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /tentar de novo/i })).toBeInTheDocument();
  });
});
