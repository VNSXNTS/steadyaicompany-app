"""Fase 21: coleta automática (Apify, YouTube, leitura de página + Ollama), com servidores falsos.

Nenhum teste chama a internet: o cliente HTTP dos conectores é trocado por um httpx.MockTransport.
"""
import json
import logging
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select, text

from app.models.entities import AIUsage, ConnectorUsage, TaskStatus
from app.services import connectors, low_ticket_coleta
from app.services.llm import LLMResult
from app.services.low_ticket import CHARACTERISTICS, CONCEPT_ELEMENTS
from app.services.tasks import create_task, run_task

YT_KEY = "yt-test-key-123456"
APIFY_TOKEN = "apify-test-token-987654"


def _run(db, agent, tool, **extra):
    t = create_task(db, agent, f"ferramenta {tool}", input={"tool": tool, **extra})
    run_task(db, t)
    return t


@pytest.fixture()
def fake_http(monkeypatch):
    """Troca o cliente HTTP dos conectores. `calls` guarda cada requisição; `routes` decide a resposta."""
    calls, routes = [], {}

    def handler(request: httpx.Request):
        calls.append(request)
        for prefix, fn in routes.items():
            if str(request.url).startswith(prefix):
                return fn(request)
        return httpx.Response(404, text="sem rota no servidor falso")

    def client(timeout=60.0):
        return httpx.Client(transport=httpx.MockTransport(handler), timeout=timeout, follow_redirects=False)

    monkeypatch.setattr(connectors, "http_client", client)
    return calls, routes


# -------------------------------------------------------------------------------------------- YouTube
def _yt_routes(routes, views=(1000, 250_000)):
    ids = [f"v{n}" for n in range(len(views))]
    routes["https://www.googleapis.com/youtube/v3/search"] = lambda r: httpx.Response(200, json={"items": [
        {"id": {"videoId": i}, "snippet": {"title": f"Anatomia &amp; {i}", "channelTitle": "Canal"}} for i in ids]})
    routes["https://www.googleapis.com/youtube/v3/videos"] = lambda r: httpx.Response(200, json={"items": [
        {"id": i, "statistics": {"viewCount": str(v)}} for i, v in zip(ids, views)]})


def test_youtube_demand_sums_views_and_keeps_key_out_of_url(db, fake_http, monkeypatch, caplog):
    monkeypatch.setenv("YOUTUBE_API_KEY", YT_KEY)
    calls, routes = fake_http
    _yt_routes(routes)
    with caplog.at_level(logging.DEBUG):
        t = _run(db, "need_validator", "youtube_demand", query="anatomia cabeça e pescoço")
    r = t.output["result"]
    assert t.status == TaskStatus.COMPLETED and r["total_views"] == 251_000 and r["max_views"] == 250_000
    assert r["videos"][0]["title"] == "Anatomia & v0" and r["evidence"]["demand_views"] == 251_000
    assert all(YT_KEY not in str(c.url) and c.headers["x-goog-api-key"] == YT_KEY for c in calls)
    assert YT_KEY not in json.dumps(t.output) and YT_KEY not in caplog.text
    used = db.scalars(select(ConnectorUsage)).all()
    assert [(u.connector, u.units, u.ok) for u in used] == [("youtube", 101, True)]


def test_youtube_requires_key(db, fake_http, monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    t = _run(db, "need_validator", "youtube_demand", query="x")
    assert t.status == TaskStatus.FAILED and "YOUTUBE_API_KEY" in t.error and fake_http[0] == []


def test_youtube_daily_cap_blocks_before_calling(db, fake_http, monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", YT_KEY)
    monkeypatch.setenv("YOUTUBE_DAILY_UNITS", "202")
    _yt_routes(fake_http[1])
    assert _run(db, "need_validator", "youtube_demand", query="a").status == TaskStatus.COMPLETED
    assert _run(db, "need_validator", "youtube_demand", query="b").status == TaskStatus.COMPLETED
    n = len(fake_http[0])
    t = _run(db, "need_validator", "youtube_demand", query="c")
    assert t.status == TaskStatus.FAILED and "Cota diária" in t.error and len(fake_http[0]) == n


def test_youtube_yesterday_does_not_count(db, fake_http, monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", YT_KEY)
    monkeypatch.setenv("YOUTUBE_DAILY_UNITS", "101")
    db.add(ConnectorUsage(connector="youtube", units=101, ok=True,
                          created_at=datetime.now(timezone.utc) - timedelta(days=1, hours=1)))
    db.commit()
    _yt_routes(fake_http[1])
    assert _run(db, "need_validator", "youtube_demand", query="a").status == TaskStatus.COMPLETED


def test_youtube_error_keeps_reservation_and_hides_key(db, fake_http, monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", YT_KEY)
    fake_http[1]["https://www.googleapis.com/youtube/v3/search"] = lambda r: httpx.Response(403, text=YT_KEY)
    t = _run(db, "need_validator", "youtube_demand", query="a")
    assert t.status == TaskStatus.FAILED and YT_KEY not in t.error
    assert [(u.units, u.ok) for u in db.scalars(select(ConnectorUsage)).all()] == [(101, False)]


def test_youtube_rejects_bad_input(db, fake_http, monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", YT_KEY)
    for extra in ({"query": ""}, {"query": "x" * 101}, {"query": "a", "region": "br"}):
        assert _run(db, "need_validator", "youtube_demand", **extra).status == TaskStatus.FAILED, extra
    assert fake_http[0] == []


# ---------------------------------------------------------------------------------------------- Apify
NOW = datetime.now(timezone.utc)


def _ad(page, n, days_ago, **kw):
    return {"pageId": page, "pageName": f"Página {page}", "startDate": (NOW - timedelta(days=days_ago)).isoformat(),
            "linkUrl": f"https://loja{page}.com/oferta", "title": f"Anúncio {n}", "bodyText": kw.pop("body", ""),
            "adLibraryUrl": f"https://www.facebook.com/ads/library/?id={page}{n}", **kw}


def _apify_ok(routes, ads):
    routes["https://api.apify.com/v2/acts/"] = lambda r: httpx.Response(200, json=ads)


def _apify_env(monkeypatch, budget="1", run="0.10"):
    monkeypatch.setenv("APIFY_TOKEN", APIFY_TOKEN)
    monkeypatch.setenv("APIFY_MONTHLY_BUDGET_USD", budget)
    monkeypatch.setenv("APIFY_MAX_RUN_USD", run)


def test_mining_groups_ranks_and_drops_big_brands(db, fake_http, monkeypatch):
    _apify_env(monkeypatch)
    calls, routes = fake_http
    ads = ([_ad("1", n, 40, body="Por apenas R$ 19,90") for n in range(6)] + [_ad("2", 0, 3)]
           + [_ad("3", n, 90, pageLikeCount=900_000) for n in range(9)] + [{"pageName": "sem id"}, "lixo"])
    _apify_ok(routes, ads)
    t = _run(db, "market_hunter", "ad_library_mining", terms=["pdf pronto"], top=5)
    r = t.output["result"]
    assert t.status == TaskStatus.COMPLETED and [c["page_id"] for c in r["candidates"]] == ["1", "2"]
    best = r["candidates"][0]
    assert best["ads_found"] == 6 and best["days_active"] == 40 and best["has_price"] is True
    assert best["score"] == round(5 * 2 + 40 / 30 + 2, 2)
    assert best["offer"]["signals"] == {"days_active": 40, "ads_count": 6, "page_active": None,
                                        "views_unavailable": True}
    req = calls[0]
    assert req.headers["authorization"] == f"Bearer {APIFY_TOKEN}" and APIFY_TOKEN not in str(req.url)
    assert req.url.params["maxTotalChargeUsd"] == "0.1"
    assert json.loads(req.content)["searchQueries"] == ["pdf pronto"]
    used = db.scalars(select(ConnectorUsage)).all()
    assert [(u.connector, u.cost_micro_usd, u.ok) for u in used] == [("apify", 100_000, True)]


def test_mining_blocked_without_budget_or_token(db, fake_http, monkeypatch):
    _apify_env(monkeypatch, budget="0")
    t = _run(db, "market_hunter", "ad_library_mining", terms=["a"])
    assert t.status == TaskStatus.FAILED and "APIFY_MONTHLY_BUDGET_USD = 0" in t.error
    monkeypatch.delenv("APIFY_TOKEN")
    monkeypatch.setenv("APIFY_MONTHLY_BUDGET_USD", "1")
    t = _run(db, "market_hunter", "ad_library_mining", terms=["a"])
    assert t.status == TaskStatus.FAILED and "APIFY_TOKEN" in t.error
    assert fake_http[0] == [] and db.scalars(select(ConnectorUsage)).all() == []


def test_mining_budget_counts_reserved_worst_case(db, fake_http, monkeypatch):
    _apify_env(monkeypatch, budget="0.25", run="0.10")
    _apify_ok(fake_http[1], [])
    assert _run(db, "market_hunter", "ad_library_mining", terms=["a"]).status == TaskStatus.COMPLETED
    assert _run(db, "market_hunter", "ad_library_mining", terms=["b"]).status == TaskStatus.COMPLETED
    t = _run(db, "market_hunter", "ad_library_mining", terms=["c"])  # 0,20 + 0,10 > 0,25
    assert t.status == TaskStatus.FAILED and "Orçamento do Apify insuficiente" in t.error and len(fake_http[0]) == 2


def test_mining_error_keeps_reservation_and_hides_token(db, fake_http, monkeypatch):
    _apify_env(monkeypatch)
    fake_http[1]["https://api.apify.com/v2/acts/"] = lambda r: httpx.Response(500, text=f"erro {APIFY_TOKEN}")
    t = _run(db, "market_hunter", "ad_library_mining", terms=["a"])
    assert t.status == TaskStatus.FAILED and APIFY_TOKEN not in t.error
    assert [(u.cost_micro_usd, u.ok) for u in db.scalars(select(ConnectorUsage)).all()] == [(100_000, False)]


def test_mining_rejects_bad_input(db, fake_http, monkeypatch):
    _apify_env(monkeypatch)
    for extra in ({"terms": []}, {"terms": ["a"] * 7}, {"terms": [" "]}, {"terms": ["a"], "top": 0},
                  {"terms": ["a"], "country": "Brasil"}):
        assert _run(db, "market_hunter", "ad_library_mining", **extra).status == TaskStatus.FAILED, extra
    assert fake_http[0] == []


def test_mined_offer_goes_straight_to_triage(db, fake_http, monkeypatch):
    _apify_env(monkeypatch)
    _apify_ok(fake_http[1], [_ad("1", n, 30) for n in range(6)])
    offer = _run(db, "market_hunter", "ad_library_mining", terms=["a"]).output["result"]["candidates"][0]["offer"]
    full = {**offer, "concept": {k: "x" for k in CONCEPT_ELEMENTS},
            "characteristics": {k: True for k in CHARACTERISTICS},
            "signals": {**offer["signals"], "page_active": True}}
    r = _run(db, "concept_analyst", "offer_triage", offer=full).output["result"]
    assert r["verdict"] == "MANTER" and r["estimated_spend_cents"] is None


def test_start_date_formats():
    assert low_ticket_coleta._start_date(0) == datetime(1970, 1, 1, tzinfo=timezone.utc)
    assert low_ticket_coleta._start_date("2026-01-02T00:00:00Z").day == 2
    assert low_ticket_coleta._start_date("ontem") is None and low_ticket_coleta._start_date(True) is None


# ----------------------------------------------------------------------------- leitura de página + Ollama
class FakeLLM:
    name, model = "ollama", "qwen2.5:1.5b"

    def __init__(self, reply="", fail=False):
        self.reply, self.fail, self.prompts = reply, fail, []

    def complete(self, system, prompt):
        self.prompts.append(prompt)
        if self.fail:
            raise httpx.ConnectError("ollama fora do ar")
        return LLMResult(text=self.reply, prompt_tokens=10, completion_tokens=5)


PAGE = ("<html><head><title>t</title><script>var segredo=1</script></head><body>"
        "<h1>+120 guias de parâmetros para Router CNC</h1><p>Para quem prepara um novo corte</p></body></html>")


@pytest.fixture()
def public_dns(monkeypatch):
    monkeypatch.setattr(connectors, "_public_host", lambda host: None)


def _llm_reply(**over):
    concept = {k: f"valor {k}" for k in CONCEPT_ELEMENTS}
    concept.update(over)
    chars = {k: True for k in CHARACTERISTICS}
    chars["visual"] = "sim"  # não é true de verdade: tem que virar false
    return "Claro! " + json.dumps({"concept": concept, "characteristics": chars}) + " Espero ter ajudado."


def test_extraction_reads_page_and_builds_offer(db, fake_http, monkeypatch, public_dns):
    fake_http[1]["https://loja.com/"] = lambda r: httpx.Response(200, html=PAGE)
    llm = FakeLLM(_llm_reply(dor=""))
    monkeypatch.setattr(low_ticket_coleta, "local_llm", lambda: llm)
    t = _run(db, "concept_analyst", "concept_extraction", page_url="https://loja.com/oferta", offer_name="CNC",
             signals={"days_active": 9})
    r = t.output["result"]
    assert t.status == TaskStatus.COMPLETED and r["empty_elements"] == ["dor"]
    assert r["offer"]["characteristics"]["visual"] is False and r["offer"]["characteristics"]["pratico"] is True
    assert r["offer"]["signals"] == {"days_active": 9} and r["offer"]["name"] == "CNC"
    assert "Router CNC" in llm.prompts[0] and "var segredo" not in llm.prompts[0]
    usage = db.scalars(select(AIUsage)).all()
    assert [(u.provider, u.cost_micro_usd, u.ok) for u in usage] == [("ollama", 0, True)]
    triage = _run(db, "concept_analyst", "offer_triage", offer=r["offer"])
    assert triage.status == TaskStatus.COMPLETED


def test_extraction_handles_bad_model_output(db, fake_http, monkeypatch, public_dns):
    fake_http[1]["https://loja.com/"] = lambda r: httpx.Response(200, html=PAGE)
    for reply, msg in (("sem json aqui", "não devolveu JSON"), ("{quebrado: }", "JSON inválido")):
        monkeypatch.setattr(low_ticket_coleta, "local_llm", lambda reply=reply: FakeLLM(reply))
        t = _run(db, "concept_analyst", "concept_extraction", page_url="https://loja.com/x")
        assert t.status == TaskStatus.FAILED and msg in t.error


def test_extraction_records_failed_local_call(db, fake_http, monkeypatch, public_dns):
    fake_http[1]["https://loja.com/"] = lambda r: httpx.Response(200, html=PAGE)
    monkeypatch.setattr(low_ticket_coleta, "local_llm", lambda: FakeLLM(fail=True))
    t = _run(db, "concept_analyst", "concept_extraction", page_url="https://loja.com/x")
    assert t.status == TaskStatus.FAILED and "indisponível" in t.error
    assert [u.ok for u in db.scalars(select(AIUsage)).all()] == [False]


def test_extraction_requires_ollama(db, monkeypatch, fake_http, public_dns):
    fake_http[1]["https://loja.com/"] = lambda r: httpx.Response(200, html=PAGE)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.delenv("LLM_FALLBACK_PROVIDER", raising=False)
    t = _run(db, "concept_analyst", "concept_extraction", page_url="https://loja.com/x")
    assert t.status == TaskStatus.FAILED and "Ollama" in t.error
    monkeypatch.setenv("LLM_PROVIDER", "claude")  # pago: nunca usado aqui, nem com chave
    assert _run(db, "concept_analyst", "concept_extraction", page_url="https://loja.com/x").status == TaskStatus.FAILED


def test_page_fetch_rules(db, fake_http, monkeypatch, public_dns):
    routes = fake_http[1]
    routes["https://grande.com/"] = lambda r: httpx.Response(200, content=b"<p>a</p>" * 300_000)
    routes["https://vazia.com/"] = lambda r: httpx.Response(200, html="<script>x()</script>")
    routes["https://loop.com/"] = lambda r: httpx.Response(302, headers={"location": "https://loop.com/de-novo"})
    routes["https://pula.com/"] = lambda r: httpx.Response(302, headers={"location": "http://inseguro.com/"})
    cases = {"http://loja.com/x": "https://", "https://grande.com/": "2 MB", "https://vazia.com/": "texto legível",
             "https://loop.com/": "Redirecionamentos", "https://pula.com/": "https://"}
    for url, msg in cases.items():
        with pytest.raises(low_ticket_coleta.ToolError, match=msg):
            connectors.fetch_page_text(url)


def test_page_fetch_follows_https_redirect(db, fake_http, public_dns):
    fake_http[1]["https://curto.com/"] = lambda r: httpx.Response(301, headers={"location": "https://loja.com/p"})
    fake_http[1]["https://loja.com/"] = lambda r: httpx.Response(200, html=PAGE)
    assert "Router CNC" in connectors.fetch_page_text("https://curto.com/a")


def test_internal_addresses_are_refused():
    for host in ("localhost", "127.0.0.1", "10.0.0.5", "192.168.0.10", "169.254.169.254"):
        with pytest.raises(low_ticket_coleta.ToolError, match="rede interna"):
            connectors._public_host(host)


def test_usage_summary_and_migration_table(db, monkeypatch):
    monkeypatch.setenv("APIFY_MONTHLY_BUDGET_USD", "5")
    db.add(ConnectorUsage(connector="apify", cost_micro_usd=250_000, ok=True))
    db.add(ConnectorUsage(connector="youtube", units=101, ok=True))
    db.commit()
    s = connectors.usage_summary(db)
    assert s["apify_spend_month_usd"] == 0.25 and s["youtube_units_today"] == 101 and s["apify_monthly_budget_usd"] == 5
    assert db.execute(text("SELECT COUNT(*) FROM connector_usage")).scalar() == 2


def test_connection_error_message_never_carries_the_token(db, fake_http, monkeypatch):
    _apify_env(monkeypatch)

    def boom(request):
        raise httpx.ConnectError(f"falhou com {APIFY_TOKEN}", request=request)

    fake_http[1]["https://api.apify.com/v2/acts/"] = boom
    t = _run(db, "market_hunter", "ad_library_mining", terms=["a"])
    assert t.status == TaskStatus.FAILED and APIFY_TOKEN not in t.error and "***" in t.error


def test_days_active_uses_the_oldest_ad_of_the_page():
    ads = [_ad("1", 0, 2), _ad("1", 1, 30), _ad("1", 2, 10)]
    assert low_ticket_coleta.group_ads(ads, now=NOW)[0]["days_active"] == 30


def test_triage_refuses_views_when_marked_unavailable(db):
    offer = {"name": "x", "concept": {k: "x" for k in CONCEPT_ELEMENTS},
             "characteristics": {k: True for k in CHARACTERISTICS},
             "signals": {"views": 50_000, "views_unavailable": True}}
    t = _run(db, "concept_analyst", "offer_triage", offer=offer)
    assert t.status == TaskStatus.FAILED and "views_unavailable" in t.error
