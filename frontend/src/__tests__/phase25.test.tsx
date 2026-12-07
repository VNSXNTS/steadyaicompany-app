import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Products } from "../pages/Products";
import { ToastProvider } from "../lib/hooks";

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status });
afterEach(() => vi.unstubAllGlobals());
const wrap = (ui: React.ReactElement) => render(<ToastProvider>{ui}</ToastProvider>);

const product = { id: 3, name: "Steady Payoff", niche: "debt", description: "Planner", price_cents: 1900, status: "draft" };
const release = { product_id: 3, task_id: 41, file: { path: "task-41/Steady-Payoff-Bundle.zip", bytes: 9000, sha256: "b".repeat(64) },
  download_url: "/tasks/41/files/0", members: [] };
const done = (id: number, o = {}) => ({ id, agent_key: "product_creator", department: "product", description: "x", priority: 3,
  status: "completed", action: null, requires_approval: false, depends_on: [], output: null, error: null, attempts: 1,
  created_at: "2026-12-07T10:00:00", due_at: null, ...o });

describe("Produtos: pacote de entrega", () => {
  it("mostra o link de download quando o produto já tem pacote", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string) => Promise.resolve(url.endsWith("/release") ? json(release) : json([product]))));
    wrap(<Products />);
    const link = await screen.findByRole("link", { name: /Baixar Steady-Payoff-Bundle.zip/ });
    expect(link).toHaveAttribute("href", "/tasks/41/files/0");
    expect(screen.getByRole("button", { name: "Gerar de novo" })).toBeInTheDocument();
  });

  it("sem pacote (404) mostra 'Nenhum pacote' e gera com POST no produto", async () => {
    let built = false;
    const fetch = vi.fn((url: string, init?: RequestInit) => {
      if (url.endsWith("/products/3/release") && init?.method === "POST") {
        built = true;
        return Promise.resolve(json([1, 2, 3, 4, 5].map((i) => done(i)), 201));
      }
      if (url.endsWith("/release")) return Promise.resolve(built ? json(release) : json({ detail: "Nenhum pacote de entrega aprovado para este produto" }, 404));
      return Promise.resolve(json([product]));
    });
    vi.stubGlobal("fetch", fetch);
    wrap(<Products />);
    expect(await screen.findByText("Nenhum pacote")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Gerar pacote" }));
    expect(await screen.findByText(/Pacote gerado e revisado/)).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: /Baixar Steady-Payoff-Bundle.zip/ })).toBeInTheDocument();
    expect(fetch.mock.calls.some((c) => String(c[0]).endsWith("/products/3/release") && c[1]?.method === "POST")).toBe(true);
  });

  it("avisa em qual tarefa parou quando uma etapa falha", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => Promise.resolve(
      url.endsWith("/release") && init?.method === "POST"
        ? json([done(1), done(2, { status: "failed", error: "LibreOffice ausente" }), done(3, { status: "pending" })], 201)
        : url.endsWith("/release") ? json({ detail: "Nenhum pacote" }, 404) : json([product]))));
    wrap(<Products />);
    await userEvent.click(await screen.findByRole("button", { name: "Gerar pacote" }));
    expect(await screen.findByText(/Parou na tarefa #2: LibreOffice ausente/)).toBeInTheDocument();
  });

  it("erro que não é 404 aparece como erro, não como 'Nenhum pacote'", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string) => Promise.resolve(url.endsWith("/release") ? json({ detail: "falhou" }, 500) : json([product]))));
    wrap(<Products />);
    expect(await screen.findByText(/Erro ao ler o pacote/)).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Nenhum pacote")).not.toBeInTheDocument());
  });
});
