"""Fase 21: coleta automática para os agentes do método low ticket.

- market_hunter / ad_library_mining: minera a Biblioteca de Anúncios pelo Apify (gasta crédito, com teto) e devolve
  as candidatas já no formato da triagem (sinais preenchidos; concepção vazia).
- concept_analyst / concept_extraction: lê a página de vendas (https público) e pede ao modelo LOCAL (Ollama) os
  9 elementos e as 10 características; a saída vai direto para offer_triage.
- need_validator / youtube_demand: mede a procura pelo tema no YouTube (cota gratuita, com teto diário).

Nada aqui publica, compra ou altera algo fora do sistema. A IA local pode errar: a saída diz o que ela preencheu.
"""
import json
import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import Task
from app.services import connectors, costs
from app.services.llm import LLMProvider, OllamaProvider
from app.services.low_ticket import CHARACTERISTICS, CONCEPT_ELEMENTS, _input, _text, completed_output
from app.services.tool_base import ToolError

MAX_TERMS = 6
BIG_BRAND_LIKES = 300_000  # páginas com mais curtidas que isso são marcas grandes (mesma regra da skill /escala)
PRICE_RE = re.compile(r"R\$\s?\d{1,3}(?:[.,]\d{2})?")


# ------------------------------------------------------------------------------------- mineração
def _start_date(v):
    """startDate do Apify: texto ISO ou número (segundos desde 1970). Inválido = None."""
    try:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return datetime.fromtimestamp(v, tz=timezone.utc)
        if isinstance(v, str) and v.strip():
            d = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None
    return None


def group_ads(ads: list[dict], now: datetime | None = None) -> list[dict]:
    """Agrupa anúncios por página e calcula os sinais e a nota de escala da skill /escala."""
    now = now or datetime.now(timezone.utc)
    pages: dict[str, dict] = {}
    for ad in ads:
        pid = str(ad.get("pageId") or "").strip()
        if not pid:
            continue
        likes = ad.get("pageLikeCount")
        if isinstance(likes, int) and not isinstance(likes, bool) and likes > BIG_BRAND_LIKES:
            continue
        p = pages.setdefault(pid, {"page_id": pid, "page_name": _text(ad.get("pageName")) or pid, "ads": 0,
                                   "first_start": None, "links": [], "texts": [], "ad_url": ""})
        p["ads"] += 1
        d = _start_date(ad.get("startDate"))
        if d and (p["first_start"] is None or d < p["first_start"]):
            p["first_start"] = d
        link = _text(ad.get("linkUrl"))
        if link and link not in p["links"]:
            p["links"].append(link)
        txt = " ".join(x for x in (_text(ad.get("title")), _text(ad.get("bodyText"))) if x)
        if txt and len(p["texts"]) < 3:
            p["texts"].append(txt[:500])
        p["ad_url"] = p["ad_url"] or _text(ad.get("adLibraryUrl"))
    out = []
    for p in pages.values():
        days = (now - p["first_start"]).days if p["first_start"] else None
        has_price = any(PRICE_RE.search(t) for t in p["texts"])
        score = min(p["ads"], 5) * 2 + (min(days, 180) / 30 if days else 0) + (2 if has_price else 0)
        out.append({"page_id": p["page_id"], "page_name": p["page_name"], "ads_found": p["ads"],
                    "days_active": days, "links": p["links"][:5], "sample_texts": p["texts"],
                    "ad_url": p["ad_url"], "has_price": has_price, "score": round(score, 2),
                    "offer": {"name": p["page_name"], "ad_url": p["ad_url"],
                              "page_url": next((u for u in p["links"] if u.startswith("https://")), ""),
                              "signals": {"days_active": days, "ads_count": p["ads"], "page_active": None,
                                          "views_unavailable": True}}})
    return sorted(out, key=lambda r: (-r["score"], r["page_name"]))


def ad_library_mining(db: Session, task: Task) -> dict:
    """Market Hunter: minera a Biblioteca de Anúncios pelo Apify (com teto de gasto) e devolve as candidatas."""
    i = _input(task)
    terms = i.get("terms")
    if (not isinstance(terms, list) or not 1 <= len(terms) <= MAX_TERMS
            or any(not isinstance(t, str) or not t.strip() for t in terms)):
        raise ToolError(f"Informe input.terms: de 1 a {MAX_TERMS} termos de busca")
    top = i.get("top", 5)
    if isinstance(top, bool) or not isinstance(top, int) or not 1 <= top <= 20:
        raise ToolError("top deve ser inteiro de 1 a 20")
    country = _text(i.get("country")) or "BR"
    if not re.fullmatch(r"[A-Z]{2}", country):
        raise ToolError("country deve ter 2 letras maiúsculas (ex.: BR)")
    ads = connectors.apify_ads(db, task.id, terms=[t.strip() for t in terms], country=country)
    ranked = group_ads(ads)
    return {"result": {"terms": terms, "country": country, "ads_returned": len(ads), "pages": len(ranked),
                       "candidates": ranked[:top]},
            "notes": ["ads_found conta só os anúncios que vieram nesta busca, não todos os da página.",
                      "Visualizações não aparecem na Biblioteca para anúncios comerciais no Brasil: as candidatas vão "
                      "com views_unavailable=true. Anúncio ativo não prova que a oferta vende.",
                      f"Custo: até US$ {get_settings().apify_max_run_usd:.2f} desta execução, reservado na guarda "
                      "do Apify."],
            "files": []}


# ------------------------------------------------------------------------------- extração da concepção
EXTRACTION_SYSTEM = ("Você analisa páginas de venda de infoprodutos low ticket. Responda SOMENTE com um objeto JSON, "
                     "sem texto antes ou depois.")


def _extraction_prompt(text: str) -> str:
    keys = ", ".join(f'"{k}"' for k in CONCEPT_ELEMENTS)
    chars = ", ".join(f'"{k}"' for k in CHARACTERISTICS)
    return (f"Texto da página de vendas:\n<<<\n{text}\n>>>\n\n"
            f"Devolva um JSON com duas chaves. \"concept\": objeto com {keys}, cada um uma frase curta tirada da "
            "página (use \"\" quando a página não disser). \"characteristics\": objeto com "
            f"{chars}, cada um true ou false, conforme o que a página mostra do produto. Não invente.")


def local_llm() -> LLMProvider:
    """Só o modelo local (gratuito). Os provedores pagos têm guarda de orçamento própria no fluxo de tarefas."""
    s = get_settings()
    if s.llm_provider == "ollama" or s.llm_fallback_provider == "ollama":
        return OllamaProvider(s.ollama_url, s.ollama_model)
    raise ToolError("A extração usa o Ollama local: defina LLM_PROVIDER=ollama (ou LLM_FALLBACK_PROVIDER=ollama)")


def _parse_json(raw: str) -> dict:
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        raise ToolError("O modelo local não devolveu JSON; tente de novo ou use um modelo maior")
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        raise ToolError("O modelo local devolveu JSON inválido; tente de novo ou use um modelo maior") from None
    if not isinstance(data, dict):
        raise ToolError("O modelo local devolveu algo que não é um objeto JSON")
    return data


def concept_extraction(db: Session, task: Task) -> dict:
    """Concept Analyst: lê a página de vendas e preenche os 9 elementos e as 10 características com o Ollama local."""
    i = _input(task)
    if i.get("mining_task_id") is not None:  # etapa encadeada pelo CEO: pega a candidata da mineração
        cands = completed_output(db, i["mining_task_id"], "ad_library_mining", "mining_task_id")["candidates"]
        k = i.get("candidate")
        if isinstance(k, bool) or not isinstance(k, int) or k < 0:
            raise ToolError("candidate deve ser o índice (0, 1, 2...) da candidata na mineração")
        cand = cands[k]["offer"] if k < len(cands) else None
        if cand is None or not _text(cand.get("page_url")).startswith("https://"):
            name = cand.get("name") if cand else None
            return {"result": {"skipped": True, "name": name, "offer": None},
                    "notes": [f"Candidata {k + 1} sem página de vendas https (ou a mineração trouxe menos "
                              "candidatas): pulada; a triagem vai descartá-la."], "files": []}
        i = {**i, "page_url": cand["page_url"], "offer_name": cand.get("name"), "ad_url": cand.get("ad_url"),
             "signals": cand.get("signals")}
    url = _text(i.get("page_url"))
    if not url:
        raise ToolError("Informe input.page_url (https://)")
    text = connectors.fetch_page_text(url)
    provider = local_llm()
    try:
        res = provider.complete(system=EXTRACTION_SYSTEM, prompt=_extraction_prompt(text))
    except Exception as exc:  # Ollama fora do ar, tempo esgotado etc.
        costs.record_usage(db, task_id=task.id, provider=provider.name, model=provider.model, prompt_tokens=0,
                           completion_tokens=0, cost_micro_usd=0, ok=False)
        raise ToolError(f"Modelo local indisponível: {type(exc).__name__}") from None
    costs.record_usage(db, task_id=task.id, provider=provider.name, model=provider.model,
                       prompt_tokens=res.prompt_tokens, completion_tokens=res.completion_tokens, cost_micro_usd=0,
                       ok=True)
    data = _parse_json(res.text)
    raw_c = data.get("concept") if isinstance(data.get("concept"), dict) else {}
    raw_ch = data.get("characteristics") if isinstance(data.get("characteristics"), dict) else {}
    concept = {k: _text(raw_c.get(k))[:300] for k in CONCEPT_ELEMENTS}
    chars = {k: raw_ch.get(k) is True for k in CHARACTERISTICS}
    signals = i.get("signals") if isinstance(i.get("signals"), dict) else {}
    offer = {"name": _text(i.get("offer_name")) or url, "page_url": url, "ad_url": _text(i.get("ad_url")),
             "concept": concept, "characteristics": chars, "signals": signals}
    empty = [k for k in CONCEPT_ELEMENTS if not concept[k]]
    return {"result": {"offer": offer, "empty_elements": empty, "page_chars_read": len(text),
                       "model": provider.model},
            "notes": ["Concepção e características preenchidas pelo modelo local a partir do texto da página: "
                      "confira antes de decidir. Característica que o modelo não marcou como true ficou false.",
                      "Páginas montadas só por JavaScript podem vir com pouco texto."],
            "files": []}


# ------------------------------------------------------------------------------------- procura no YouTube
def youtube_demand(db: Session, task: Task) -> dict:
    """Need Validator: mede a procura pelo tema no YouTube (cota gratuita, com teto diário)."""
    i = _input(task)
    query = _text(i.get("query"))
    if not query or len(query) > 100:
        raise ToolError("Informe input.query (até 100 caracteres)")
    region = _text(i.get("region")) or "BR"
    if not re.fullmatch(r"[A-Z]{2}", region):
        raise ToolError("region deve ter 2 letras maiúsculas (ex.: BR)")
    videos = connectors.youtube_search(db, task.id, query, region=region,
                                       language="pt" if region == "BR" else "en")
    views = [v["views"] for v in videos if isinstance(v["views"], int)]
    total = sum(views) if views else None
    return {"result": {"query": query, "videos": videos, "videos_count": len(videos), "total_views": total,
                       "max_views": max(views) if views else None,
                       "evidence": {"demand_source": f"YouTube: busca \"{query}\" ({len(videos)} vídeos)",
                                    "demand_views": total}},
            "notes": ["Soma das visualizações dos vídeos mais relevantes da busca: mostra interesse no tema, não "
                      "prova que alguém compraria. Use 'evidence' no real_need_check."],
            "files": []}


COLETA_TOOLS = {
    ("market_hunter", "ad_library_mining"): ad_library_mining,
    ("concept_analyst", "concept_extraction"): concept_extraction,
    ("need_validator", "youtube_demand"): youtube_demand,
}
