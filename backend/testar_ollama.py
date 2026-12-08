"""Teste real do Ollama: lista os modelos e faz uma pergunta pelo mesmo provedor que os agentes usam (custo zero)."""
import json
import os
import sys
import time
import urllib.request

url = os.getenv("OLLAMA_URL") or "http://localhost:11434"
try:
    with urllib.request.urlopen(url + "/api/tags", timeout=5) as r:
        models = [m["name"] for m in json.load(r).get("models", [])]
except Exception as e:  # noqa: BLE001
    print(f"[FALHA] Ollama nao respondeu em {url}: {type(e).__name__}. Abra o aplicativo Ollama e rode de novo.")
    sys.exit(1)
print("Ollama ligado. Modelos instalados:", ", ".join(models) or "(nenhum)")
if not models:
    print("[FALHA] Nenhum modelo. Instale um leve: ollama pull qwen2.5:1.5b")
    sys.exit(1)
pref = [m for m in models if m.startswith("qwen2.5:1.5b")] or [m for m in models if "1.5b" in m or "1b" in m] or models
model = pref[0]
print("Testando o modelo:", model)
from app.services.llm import OllamaProvider  # noqa: E402

p = OllamaProvider(url, model, timeout=300)
ok, msg = p.check()
print("check:", ok, msg)
t = time.time()
r = p.complete("Responda em portugues do Brasil, em uma frase.", "Diga em uma frase o que e um produto low ticket.")
print(f"Resposta em {time.time() - t:.1f}s:", r.text.strip()[:400])
print("tokens:", r.prompt_tokens, "+", r.completion_tokens, "| custo:", p.cost_micro_usd(r.prompt_tokens, r.completion_tokens))
print("[OK] O Ollama funciona com o Steady." if r.text.strip() else "[FALHA] Resposta vazia.")
