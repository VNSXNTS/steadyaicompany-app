"""Conectores de coleta da Fase 21: YouTube Data API, Apify (Biblioteca de Anúncios) e leitura de página.

Regras:
- Sem chave no ambiente, o conector fica desligado e a ferramenta falha dizendo o que falta. Nenhuma chave é logada,
  gravada no banco ou devolvida na saída da tarefa.
- YouTube: teto diário de unidades (YOUTUBE_DAILY_UNITS, abaixo da cota gratuita de 10.000 do Google). A cota é
  RESERVADA antes da chamada; se o processo cair no meio, ela continua contando (erra para o lado seguro).
- Apify gasta crédito: só roda com APIFY_MONTHLY_BUDGET_USD > 0 e com o pior caso da execução (APIFY_MAX_RUN_USD,
  enviado ao Apify como maxTotalChargeUsd) cabendo no que sobra do mês. O pior caso também é reservado antes.
- Leitura de página: só https, só endereços públicos (bloqueia rede interna e localhost), até 2 MB.
"""
import html
import ipaddress
import logging
import re
import socket
import threading
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import ConnectorUsage
from app.services.tool_base import ToolError

MICRO = 1_000_000
YOUTUBE_SEARCH_UNITS = 100  # search.list
YOUTUBE_VIDEOS_UNITS = 1  # videos.list (até 50 ids)
YOUTUBE_API = "https://www.googleapis.com/youtube/v3"
APIFY_API = "https://api.apify.com/v2"
PAGE_MAX_BYTES = 2_000_000
PAGE_TEXT_MAX_CHARS = 8000
_lock = threading.Lock()
logging.getLogger("httpx").setLevel(logging.WARNING)  # o httpx loga URLs; nenhuma chave vai na URL, mas por garantia


def http_client(timeout: float = 60.0) -> httpx.Client:
    """Ponto único de criação do cliente HTTP (os testes trocam por um servidor falso)."""
    return httpx.Client(timeout=timeout, follow_redirects=False)


# ------------------------------------------------------------------------------------- uso e guarda
def _day_start() -> datetime:
    return datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


def _month_start() -> datetime:
    return _day_start().replace(day=1)


def youtube_units_today(db: Session) -> int:
    return db.scalar(select(func.coalesce(func.sum(ConnectorUsage.units), 0))
                     .where(ConnectorUsage.connector == "youtube", ConnectorUsage.created_at >= _day_start())) or 0


def apify_spend_month_micro(db: Session) -> int:
    return db.scalar(select(func.coalesce(func.sum(ConnectorUsage.cost_micro_usd), 0))
                     .where(ConnectorUsage.connector == "apify", ConnectorUsage.created_at >= _month_start())) or 0


def _reserve(db: Session, *, task_id, connector: str, units: int = 0, cost_micro_usd: int = 0) -> ConnectorUsage:
    row = ConnectorUsage(task_id=task_id, connector=connector, units=units, cost_micro_usd=cost_micro_usd, ok=False)
    db.add(row)
    db.commit()  # gravada ANTES da chamada externa: outra tarefa simultânea já a enxerga
    return row


def usage_summary(db: Session) -> dict:
    s = get_settings()
    return {"youtube_units_today": youtube_units_today(db), "youtube_daily_units": s.youtube_daily_units,
            "apify_spend_month_usd": apify_spend_month_micro(db) / MICRO,
            "apify_monthly_budget_usd": s.apify_monthly_budget_usd,
            "youtube_configured": bool(s.youtube_api_key), "apify_configured": bool(s.apify_token)}


def _safe_error(exc: Exception, secret: str) -> str:
    """Mensagem de erro sem a chave (URLs de erro do httpx podem conter o token na query)."""
    msg = f"{type(exc).__name__}: {exc}"
    return msg.replace(secret, "***") if secret else msg


# ------------------------------------------------------------------------------------------- YouTube
def youtube_search(db: Session, task_id, query: str, *, max_results: int = 10, region: str = "BR",
                   language: str = "pt") -> list[dict]:
    s = get_settings()
    if not s.youtube_api_key:
        raise ToolError("YouTube desligado: defina YOUTUBE_API_KEY no .env (chave da YouTube Data API v3)")
    need = YOUTUBE_SEARCH_UNITS + YOUTUBE_VIDEOS_UNITS
    with _lock:
        used = youtube_units_today(db)
        if used + need > s.youtube_daily_units:
            raise ToolError(f"Cota diária do YouTube no limite ({used}/{s.youtube_daily_units} unidades hoje); "
                            "tente amanhã ou aumente YOUTUBE_DAILY_UNITS (máximo gratuito do Google: 10.000)")
        row = _reserve(db, task_id=task_id, connector="youtube", units=need)
    try:
        with http_client() as c:
            c.headers["X-goog-api-key"] = s.youtube_api_key  # chave no cabeçalho, nunca na URL
            r = c.get(f"{YOUTUBE_API}/search", params={
                "part": "snippet", "type": "video", "q": query, "maxResults": max_results, "regionCode": region,
                "relevanceLanguage": language})
            r.raise_for_status()
            items = r.json().get("items", [])
            ids = [it["id"]["videoId"] for it in items if isinstance(it.get("id"), dict) and it["id"].get("videoId")]
            stats = {}
            if ids:
                v = c.get(f"{YOUTUBE_API}/videos", params={"part": "statistics", "id": ",".join(ids)})
                v.raise_for_status()
                stats = {it["id"]: int(it.get("statistics", {}).get("viewCount", 0) or 0)
                         for it in v.json().get("items", [])}
    except httpx.HTTPError as exc:
        raise ToolError(f"Falha ao consultar o YouTube: {_safe_error(exc, s.youtube_api_key)}") from None
    row.ok = True
    db.commit()
    out = []
    for it in items:
        vid = (it.get("id") or {}).get("videoId")
        if not vid:
            continue
        sn = it.get("snippet") or {}
        out.append({"video_id": vid, "title": html.unescape(sn.get("title", "")), "channel": sn.get("channelTitle", ""),
                    "published_at": sn.get("publishedAt", ""), "views": stats.get(vid),
                    "url": f"https://www.youtube.com/watch?v={vid}"})
    return out


# --------------------------------------------------------------------------------------------- Apify
def apify_ads(db: Session, task_id, *, terms: list[str], country: str = "BR", max_ads: int = 50) -> list[dict]:
    s = get_settings()
    if not s.apify_token:
        raise ToolError("Apify desligado: defina APIFY_TOKEN no .env")
    budget = int(round(s.apify_monthly_budget_usd * MICRO))
    worst = int(round(s.apify_max_run_usd * MICRO))
    if budget <= 0:
        raise ToolError("Apify bloqueado: APIFY_MONTHLY_BUDGET_USD = 0 (nenhum gasto autorizado). Para o plano "
                        "gratuito, use no máximo o crédito mensal gratuito do Apify")
    if worst <= 0:
        raise ToolError("APIFY_MAX_RUN_USD precisa ser maior que zero")
    with _lock:
        spent = apify_spend_month_micro(db)
        if spent + worst > budget:
            raise ToolError(f"Orçamento do Apify insuficiente: gasto/reservado no mês US$ {spent / MICRO:.2f} + "
                            f"pior caso US$ {worst / MICRO:.2f} passa de US$ {budget / MICRO:.2f}")
        row = _reserve(db, task_id=task_id, connector="apify", cost_micro_usd=worst)
    payload = {"searchQueries": terms, "country": country, "activeStatus": "active", "sortBy": "impressions",
               "maxAds": max_ads}
    try:
        with http_client(timeout=300.0) as c:
            r = c.post(f"{APIFY_API}/acts/{s.apify_actor}/run-sync-get-dataset-items",
                       params={"maxTotalChargeUsd": s.apify_max_run_usd, "clean": "true"},
                       headers={"Authorization": f"Bearer {s.apify_token}"}, json=payload)
            r.raise_for_status()
            data = r.json()
    except httpx.HTTPError as exc:
        # A reserva fica: o Apify pode ter cobrado mesmo com erro de rede (erra para o lado seguro).
        raise ToolError(f"Falha ao rodar o Apify: {_safe_error(exc, s.apify_token)}") from None
    row.ok = True  # o custo real não vem nesta resposta; fica o pior caso reservado (conservador)
    db.commit()
    if not isinstance(data, list):
        raise ToolError("Resposta inesperada do Apify (esperada lista de anúncios)")
    return [d for d in data if isinstance(d, dict)]


# ------------------------------------------------------------------------------------- leitura de página
class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head"}

    def __init__(self):
        super().__init__()
        self.parts, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.parts.append(data.strip())


def html_to_text(raw: str) -> str:
    p = _Text()
    p.feed(raw)
    return re.sub(r"\s+", " ", " ".join(p.parts)).strip()


def _public_host(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise ToolError(f"Endereço não encontrado: {host}") from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ToolError("Endereço de rede interna recusado (só páginas públicas)")


def fetch_page_text(url: str, *, max_redirects: int = 3) -> str:
    """Baixa uma página pública por https e devolve o texto visível (sem scripts), cortado em 8.000 caracteres."""
    for _ in range(max_redirects + 1):
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname:
            raise ToolError("Só páginas https:// são lidas")
        _public_host(parts.hostname)
        try:
            with http_client(timeout=30.0) as c, c.stream("GET", url, headers={"User-Agent": "SteadyAI/1.0"}) as r:
                if r.is_redirect and r.headers.get("location"):
                    url = str(httpx.URL(url).join(r.headers["location"]))
                    continue
                r.raise_for_status()
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > PAGE_MAX_BYTES:
                        raise ToolError("Página maior que 2 MB")
                text = html_to_text(body.decode(r.encoding or "utf-8", errors="replace"))
        except httpx.HTTPError as exc:
            raise ToolError(f"Falha ao ler a página: {type(exc).__name__}") from None
        if not text:
            raise ToolError("A página não tem texto legível (pode ser montada só por JavaScript)")
        return text[:PAGE_TEXT_MAX_CHARS]
    raise ToolError("Redirecionamentos demais")
