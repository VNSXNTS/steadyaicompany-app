"""Leitor mínimo de `.env` (sem dependência nova).

Regras: nunca sobrescreve variável já definida no ambiente; ignora linhas vazias, comentários e valores vazios
(o `.env.example` traz tudo vazio de propósito); sem expansão de variáveis; nunca registra valores em log.
Desligue com STEADY_SKIP_DOTENV=1 (a suíte de testes faz isso para não herdar o `.env` real do desenvolvedor).
"""
import os
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]  # raiz do repositório


def _parse_line(line: str) -> tuple[str, str] | None:
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    if line.startswith("export "):
        line = line[7:].lstrip()
    key, _, value = line.partition("=")
    key, value = key.strip(), value.strip()
    if not key.replace("_", "").isalnum():
        return None
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    elif " #" in value:  # comentário no fim da linha, só quando sem aspas
        value = value.split(" #", 1)[0].rstrip()
    return key, value


def load_env_files(paths: list[Path] | None = None) -> list[str]:
    """Carrega os arquivos na ordem dada; o primeiro a definir uma chave vence. Devolve só os NOMES carregados."""
    if os.getenv("STEADY_SKIP_DOTENV", "").strip() == "1":
        return []
    candidates = paths if paths is not None else [_ROOT / ".env", _ROOT / "backend" / ".env"]
    loaded: list[str] = []
    for path in candidates:
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError:
            continue
        for raw in text.splitlines():
            parsed = _parse_line(raw)
            if not parsed:
                continue
            key, value = parsed
            if value == "" or os.environ.get(key, "") != "":
                continue
            os.environ[key] = value
            loaded.append(key)
    return loaded
