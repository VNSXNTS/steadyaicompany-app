import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, describeDetail, request } from "../lib/api";

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("envia cookies da sessão sem enviar chave de API", async () => {
    const f = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", f);
    await request("/x");
    expect(f.mock.calls[0][1].credentials).toBe("same-origin");
    expect(f.mock.calls[0][1].headers["X-API-Key"]).toBeUndefined();
  });
  it("401 dispara evento de logout e lança ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Sessão inválida" }), { status: 401 })));
    const h = vi.fn();
    window.addEventListener("steady:unauthorized", h);
    await expect(request("/x")).rejects.toMatchObject({ status: 401, message: "Sessão inválida" });
    expect(h).toHaveBeenCalled();
    window.removeEventListener("steady:unauthorized", h);
  });
  it("envia o token CSRF do cookie só em métodos que mudam estado", async () => {
    document.cookie = "steady_csrf=abc123; path=/";
    const f = vi.fn().mockImplementation(() => Promise.resolve(new Response("{}", { status: 200 })));
    vi.stubGlobal("fetch", f);
    await request("/x", { method: "POST" });
    await request("/x", { method: "put" });
    await request("/x");
    await request("/x", { method: "get" });
    expect(f.mock.calls[0][1].headers["X-CSRF-Token"]).toBe("abc123");
    expect(f.mock.calls[1][1].headers["X-CSRF-Token"]).toBe("abc123");
    expect(f.mock.calls[2][1].headers["X-CSRF-Token"]).toBeUndefined();
    expect(f.mock.calls[3][1].headers["X-CSRF-Token"]).toBeUndefined();
    document.cookie = "steady_csrf=; path=/; max-age=0";
  });
  it("sem cookie CSRF não inventa cabeçalho", async () => {
    const f = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", f);
    await request("/x", { method: "POST" });
    expect(f.mock.calls[0][1].headers["X-CSRF-Token"]).toBeUndefined();
  });
  it("servidor fora do ar vira mensagem legível", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fail")));
    await expect(request("/x")).rejects.toBeInstanceOf(ApiError);
  });
  it("detalhe 422 é legível", () => {
    expect(describeDetail([{ loc: ["body", "description"], msg: "muito curto" }])).toBe("description: muito curto");
  });
});
