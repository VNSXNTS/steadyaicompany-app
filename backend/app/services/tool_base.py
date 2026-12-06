"""Peças comuns às ferramentas dos agentes: erro de ferramenta e registro de arquivo gerado (caminho + SHA-256).

Ficam num módulo próprio para que `agent_tools` e `low_ticket` usem as mesmas peças sem importação circular.
"""
import hashlib
import os
from pathlib import Path


class ToolError(Exception):
    pass


def artifacts_dir() -> Path:
    return Path(os.getenv("ARTIFACTS_DIR", "storage/artifacts")).resolve()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_record(path: Path) -> dict:
    return {"path": str(path.relative_to(artifacts_dir())), "bytes": path.stat().st_size, "sha256": sha256(path)}
