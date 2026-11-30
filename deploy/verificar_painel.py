"""Verificação do painel num navegador REAL (Chromium via Playwright), no seu computador.

Não altera dados: só faz login, abre cada tela, baixa os relatórios e tira capturas de tela.
Senha: lida de STEADY_PASSWORD ou digitada (não aparece na tela, não é gravada, não vai para o relatório).

Uso (PowerShell, na pasta do projeto, com o app rodando):
  pip install playwright ; python -m playwright install chromium
  $env:STEADY_URL="http://localhost:8000" ; $env:STEADY_EMAIL="voce@exemplo.com"
  python deploy/verificar_painel.py
Saída: pasta verificacao-painel/ (relatorio.md + capturas .png + arquivos baixados). Código de saída 0 = tudo passou.
"""
import getpass
import os
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("STEADY_URL", "http://localhost:8000").rstrip("/")
EMAIL = os.environ.get("STEADY_EMAIL") or input("E-mail do proprietário: ").strip()
PASSWORD = os.environ.get("STEADY_PASSWORD") or getpass.getpass("Senha (não aparece): ")
OUT = Path(os.environ.get("STEADY_OUT", "verificacao-painel"))
OUT.mkdir(exist_ok=True)

ROUTES = ["", "agentes", "tarefas", "comunicacao", "experimentos", "aprovacoes", "produtos", "financeiro", "configuracoes"]
VIEWPORTS = {"desktop": {"width": 1280, "height": 900}, "celular": {"width": 390, "height": 800}}
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, ok, detail))
    print(("OK    " if ok else "FALHA ") + name + (f"  [{detail}]" if detail and not ok else ""))


def run_viewport(p, label: str, vp: dict):
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport=vp, accept_downloads=True, ignore_https_errors=BASE.startswith("https://localhost"))
    page = ctx.new_page()
    console_errors, bad_responses = [], []
    page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: console_errors.append(str(e)))
    page.on("response", lambda r: bad_responses.append(f"{r.status} {r.url.split('?')[0]}")
            if r.status >= 400 and "/auth/me" not in r.url else None)

    page.goto(BASE + "/")
    page.get_by_label("E-mail").fill(EMAIL)
    page.get_by_label("Senha").fill(PASSWORD)
    page.get_by_role("button", name="Entrar").click()
    try:
        page.get_by_role("button", name="Sair").wait_for(timeout=15000)
        check(f"[{label}] login", True)
    except Exception:
        check(f"[{label}] login", False, "não entrou (e-mail/senha ou app fora do ar)")
        browser.close()
        return
    session = [c for c in ctx.cookies() if c["httpOnly"]]
    check(f"[{label}] cookie de sessão HttpOnly", bool(session))
    if BASE.startswith("https://"):
        check(f"[{label}] cookie de sessão Secure (HTTPS)", bool(session) and all(c["secure"] for c in session))

    for r in ROUTES:
        name = r or "visao-geral"
        before_err, before_bad = len(console_errors), len(bad_responses)
        page.goto(f"{BASE}/#/{r}")
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(500)
        page.screenshot(path=str(OUT / f"{label}-{name}.png"), full_page=True)
        check(f"[{label}] tela {name}: sem erro de console", len(console_errors) == before_err,
              "; ".join(console_errors[before_err:])[:200])
        check(f"[{label}] tela {name}: sem resposta 4xx/5xx", len(bad_responses) == before_bad,
              "; ".join(bad_responses[before_bad:])[:200])
        overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        check(f"[{label}] tela {name}: sem rolagem horizontal", overflow <= 1, f"{overflow}px a mais")

    if label == "desktop":
        page.goto(f"{BASE}/#/financeiro")
        page.wait_for_load_state("networkidle")
        for texto, ext in (("Baixar PDF", ".pdf"), ("CSV do resumo", ".csv"), ("CSV das vendas", ".csv"),
                           ("CSV das despesas", ".csv")):
            try:
                with page.expect_download(timeout=15000) as d:
                    page.get_by_text(texto).click()
                dest = OUT / f"baixado-{texto.replace(' ', '-')}{ext}"
                d.value.save_as(str(dest))
                ok = dest.read_bytes()[:5] == b"%PDF-" if ext == ".pdf" else dest.stat().st_size > 0
                check(f"download: {texto}", ok, "arquivo vazio ou inválido")
            except Exception as e:
                check(f"download: {texto}", False, str(e)[:150])
        page.get_by_role("button", name="Sair").click()
        try:
            page.get_by_role("button", name="Entrar").wait_for(timeout=10000)
            check("logout: volta para a tela de login", True)
        except Exception:
            check("logout: volta para a tela de login", False, "tela de login não apareceu")
    browser.close()


def finish():
    falhas = [r for r in results if not r[1]]
    lines = ["# Verificação do painel (navegador real)", "", f"Endereço: {BASE}", "",
             f"Resultado: {len(results) - len(falhas)} ok, {len(falhas)} falhas", ""]
    lines += [f"- {'OK' if ok else 'FALHA'}: {n}" + (f" ({d})" if d and not ok else "") for n, ok, d in results]
    lines += ["", "Não coberto por este script: leitura humana do layout (veja as capturas .png), conteúdo dos",
              "PDFs/CSVs, celular físico, outros navegadores."]
    (OUT / "relatorio.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"\n{len(results) - len(falhas)} ok, {len(falhas)} falhas. Relatório em {OUT / 'relatorio.md'}")
    sys.exit(1 if falhas else 0)


def main():
    try:
        h = urllib.request.urlopen(BASE + "/health", timeout=10)
        hdr = {k.lower(): v for k, v in h.headers.items()}
        check("/health responde 200", h.status == 200)
        check("cabeçalhos de segurança presentes", hdr.get("x-content-type-options") == "nosniff"
              and hdr.get("x-frame-options") == "DENY")
    except Exception as e:
        check("/health responde 200", False, f"app não respondeu em {BASE}: {e}")
        finish()
    with sync_playwright() as p:
        for label, vp in VIEWPORTS.items():
            run_viewport(p, label, vp)
    finish()


if __name__ == "__main__":
    main()
