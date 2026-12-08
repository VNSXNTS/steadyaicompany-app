import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { PasswordForm } from "../pages/Settings";
import { ToastProvider } from "../lib/hooks";

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status });
afterEach(() => vi.unstubAllGlobals());
const wrap = () => render(<ToastProvider><PasswordForm /></ToastProvider>);

async function fill(current: string, next: string, repeat: string) {
  if (current) await userEvent.type(screen.getByLabelText("Senha atual"), current);
  if (next) await userEvent.type(screen.getByLabelText("Senha nova"), next);
  if (repeat) await userEvent.type(screen.getByLabelText("Repita a senha nova"), repeat);
}

describe("Trocar senha", () => {
  it("envia a senha atual e a nova e avisa que as outras sessões caíram", async () => {
    const fetch = vi.fn(() => Promise.resolve(json({ ok: true })));
    vi.stubGlobal("fetch", fetch);
    wrap();
    await fill("senha-atual-123", "senha-nova-muito-boa", "senha-nova-muito-boa");
    await userEvent.click(screen.getByRole("button", { name: "Trocar senha" }));
    expect(await screen.findByText(/outras sessões foram encerradas/)).toBeInTheDocument();
    const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toMatch(/\/auth\/password$/);
    expect(JSON.parse(String(init.body))).toEqual({ current_password: "senha-atual-123", new_password: "senha-nova-muito-boa" });
    expect((screen.getByLabelText("Senha nova") as HTMLInputElement).value).toBe("");
  });

  it("bloqueia senha curta, repetição diferente e senha igual à atual, sem chamar o servidor", async () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    wrap();
    await fill("senha-atual-123", "curta", "");
    expect(screen.getByRole("alert")).toHaveTextContent("pelo menos 12");
    expect(screen.getByRole("button", { name: "Trocar senha" })).toBeDisabled();
    await userEvent.clear(screen.getByLabelText("Senha nova"));
    await fill("", "senha-nova-muito-boa", "outra-coisa-qualquer");
    expect(screen.getByRole("alert")).toHaveTextContent("não confere");
    await userEvent.clear(screen.getByLabelText("Senha nova"));
    await userEvent.clear(screen.getByLabelText("Repita a senha nova"));
    await fill("", "senha-atual-123", "senha-atual-123");
    expect(screen.getByRole("alert")).toHaveTextContent("diferente da atual");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("mostra o erro do servidor (senha atual incorreta)", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(json({ detail: "Senha atual incorreta" }, 400))));
    wrap();
    await fill("errada-12345678", "senha-nova-muito-boa", "senha-nova-muito-boa");
    await userEvent.click(screen.getByRole("button", { name: "Trocar senha" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Senha atual incorreta");
  });
});
