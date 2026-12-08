"""Fase 14: landing page do Steady Payoff (inglês dos EUA) + políticas de reembolso e privacidade + checklist de 20 itens.

Regras que o código impõe (não são só texto):
- Nada é inventado: preço, prazo de reembolso, nome da empresa e e-mail vêm do proprietário. Sem eles, não gera.
- Sem depoimento, nota, contagem de clientes, escassez ou promessa de resultado. O único valor em dólar da página é o preço.
- Sem script, iframe, rastreador ou recurso externo. O botão de compra só existe se o proprietário informar um
  checkout https; sem checkout, a página diz que a compra ainda não está aberta (nenhum botão morto).
- Os textos das políticas são MODELOS: precisam de revisão de um profissional qualificado antes de publicar.

Este módulo não faz E/S: devolve texto e resultados de checagem. Quem grava arquivos é a ferramenta em agent_tools.
"""
import html
import re
from html.parser import HTMLParser

PAGES = ("index.html", "refund.html", "privacy.html")
_EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")

# ---- listas usadas pelo checklist (e que o texto gerado precisa respeitar)
GUARANTEE_WORDS = ("guarantee", "risk-free", "100% sure", "get out of debt in", "overnight", "no effort",
                   "while you sleep", "as seen on", "doctors hate")
SOCIAL_PROOF = ("testimonial", "real customer", "happy customer", "customers love", "reviews", "rated ", "stars",
                "★", "trusted by", "join thousands", "join over")
URGENCY = ("limited time", "only a few left", "last chance", "hurry", "act now", "today only", "offer ends",
           "ends soon", "countdown", "expires", "while supplies")
_COUNT_CLAIM = re.compile(r"\d[\d,]*\+?\s*(customers|users|people|buyers|sales|downloads|members)", re.I)
_PERCENT = re.compile(r"\d\s*%")
_DOLLAR = re.compile(r"\$\s?\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?")
NOT_ADVICE = "not financial, legal or tax advice"


class LandingError(ValueError):
    pass


def format_price(price_cents: int) -> str:
    dollars, cents = divmod(price_cents, 100)
    return f"${dollars:,}" if cents == 0 else f"${dollars:,}.{cents:02d}"


def validate_params(inp: dict) -> dict:
    """Valida o que o proprietário informou. Nada tem valor padrão: preço, prazo e empresa são decisões dele."""
    price = inp.get("price_cents")
    if not isinstance(price, int) or isinstance(price, bool) or not 100 <= price <= 99_900:
        raise LandingError("Informe input.price_cents (inteiro em centavos, entre 100 e 99900)")
    days = inp.get("refund_days")
    if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= 365:
        raise LandingError("Informe input.refund_days (inteiro de 1 a 365): o prazo de reembolso é decisão sua")
    name = inp.get("business_name")
    if not isinstance(name, str) or not 2 <= len(name.strip()) <= 100:
        raise LandingError("Informe input.business_name (nome da empresa ou seu nome, 2 a 100 caracteres)")
    email = inp.get("contact_email")
    if not isinstance(email, str) or not _EMAIL.match(email.strip()):
        raise LandingError("Informe input.contact_email (e-mail de suporte válido)")
    checkout = inp.get("checkout_url")
    if checkout in (None, ""):
        checkout = None
    elif (not isinstance(checkout, str) or not checkout.startswith("https://") or len(checkout) > 500
          or re.search(r"[\s\"'<>]", checkout)):
        raise LandingError("input.checkout_url deve ser um endereço https:// sem espaços nem aspas")
    updated = inp.get("updated_on")
    if not isinstance(updated, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", updated):
        raise LandingError("Informe input.updated_on (AAAA-MM-DD): a data entra nas políticas")
    return {"price_cents": price, "refund_days": days, "business_name": name.strip(),
            "contact_email": email.strip(), "checkout_url": checkout, "updated_on": updated}


_CSS = ("body{font:16px/1.6 system-ui,Segoe UI,Arial,sans-serif;color:#1a1a1a;background:#fff;margin:0}"
        "main,header,footer{max-width:42rem;margin:0 auto;padding:1rem}h1{font-size:2rem;line-height:1.2}"
        "h2{margin-top:2rem}a{color:#0b5cad}.buy{display:inline-block;background:#0b5cad;color:#fff;"
        "padding:.75rem 1.25rem;border-radius:.4rem;text-decoration:none;font-weight:600}"
        ".note{background:#f3f4f6;padding:.75rem 1rem;border-radius:.4rem}footer{font-size:.9rem;color:#444}")


def _page(title: str, description: str, body: str, p: dict) -> str:
    e = html.escape
    footer = (f'<footer><p>&copy; {e(p["business_name"])}. Questions: '
              f'<a href="mailto:{e(p["contact_email"])}">{e(p["contact_email"])}</a></p>'
              '<p><a href="index.html">Home</a> &middot; <a href="refund.html">Refund policy</a> &middot; '
              '<a href="privacy.html">Privacy policy</a></p></footer>')
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{e(title)}</title><meta name="description" content="{e(description)}">'
            f"<style>{_CSS}</style></head><body>{body}{footer}</body></html>\n")


def _buy_block(p: dict) -> str:
    price = html.escape(format_price(p["price_cents"]))
    if p["checkout_url"]:
        return (f'<p><strong>{price}</strong>, one-time payment.</p>'
                f'<p><a class="buy" href="{html.escape(p["checkout_url"])}">Buy Steady Payoff</a></p>')
    return (f'<p><strong>{price}</strong>, one-time payment.</p>'
            '<p class="note">Checkout is not open yet. Check back soon.</p>')


def render_site(inp: dict) -> dict[str, str]:
    p = validate_params(inp)
    e = html.escape
    days = p["refund_days"]
    index = f"""<header><h1>Steady Payoff: a debt payoff planner for variable income</h1>
<p>Plan your debt payoff around your slowest months, not your best ones.</p></header>
<main>
<h2>What you get</h2>
<ul><li>An Excel workbook (.xlsx) with your debts, income, a payoff plan and a summary.</li>
<li>A PDF guide that shows how to use it, with a worked example.</li></ul>
<p>The workbook comes with EXAMPLE data so you can see how it works. Replace it with your own numbers.</p>
<h2>How it works</h2>
<ol><li>List each debt: balance, APR and minimum payment.</li>
<li>Enter your last 6 months of income and your monthly essentials.</li>
<li>Choose Avalanche (highest APR first) or Snowball (smallest balance first).</li></ol>
<p>The extra payment is based on your 3 lowest months of income, so the plan still works in a slow month.</p>
<h2>Who it is for</h2>
<p>People whose income changes from month to month and who want one clear place to plan their debt payoff.</p>
<h2>What it is not</h2>
<p>It does not connect to your bank, move money or contact your lenders. Everything stays in the file on your computer.</p>
<h2>Price</h2>
{_buy_block(p)}
<p>Not happy with it? Email us within {days} days of purchase and we will refund the purchase price.
See the <a href="refund.html">refund policy</a>.</p>
<h2>Questions</h2>
<p><strong>Is this financial advice?</strong> No. Steady Payoff is an educational calculator, {NOT_ADVICE}.
Results vary and depend on your own numbers and choices. We make no promise of any result.</p>
<p><strong>Who is behind it?</strong> {e(p["business_name"])}. Steady Payoff is not affiliated with any bank, lender,
credit bureau or government agency.</p>
<p><strong>What happens to my data?</strong> See the <a href="privacy.html">privacy policy</a>.</p>
</main>"""
    refund = f"""<header><h1>Refund policy</h1></header>
<main><p>Last updated: {e(p["updated_on"])}.</p>
<p>If Steady Payoff is not right for you, email <a href="mailto:{e(p["contact_email"])}">{e(p["contact_email"])}</a>
within {days} days of your purchase and we will refund the purchase price.</p>
<p>In your email, include the address you used at checkout. Refunds go back to the original payment method.
The time it takes to appear depends on your payment provider.</p>
<p><a href="index.html">Back to the home page</a></p></main>"""
    privacy = f"""<header><h1>Privacy policy</h1></header>
<main><p>Last updated: {e(p["updated_on"])}.</p>
<h2>What we collect</h2>
<p>When you buy, our checkout provider collects your email address and payment details. We receive your email
address and the order information so we can deliver the files and answer support emails. Your card details are
handled by the payment provider, not by us.</p>
<h2>What we do not collect</h2>
<p>This website has no analytics, cookies or trackers. The workbook runs on your computer: the debts and income
you type into it are not sent to us.</p>
<h2>How we use it</h2>
<p>We use your email to deliver your purchase, to answer your questions and to process refunds. We do not sell
your data.</p>
<h2>Your requests</h2>
<p>To ask what we hold about you, or to have it deleted, email
<a href="mailto:{e(p["contact_email"])}">{e(p["contact_email"])}</a>.</p>
<p><a href="index.html">Back to the home page</a></p></main>"""
    return {
        "index.html": _page("Steady Payoff: debt payoff planner for variable income",
                            "An Excel workbook and PDF guide to plan your debt payoff around variable income.",
                            index, p),
        "refund.html": _page("Refund policy - Steady Payoff", "Refund policy for Steady Payoff.", refund, p),
        "privacy.html": _page("Privacy policy - Steady Payoff", "Privacy policy for Steady Payoff.", privacy, p),
    }


# ----------------------------------------------------------------------------------------------- checklist
class _Scan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags: list[tuple[str, dict]] = []
        self.text: list[str] = []
        self.title = ""
        self._in_title = False
        self._anchor_text: list[str] | None = None
        self.anchors: list[tuple[dict, str]] = []

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        self.tags.append((tag, a))
        if tag == "title":
            self._in_title = True
        if tag == "a":
            self._anchor_text = []
            self._anchor_attrs = a

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "a" and self._anchor_text is not None:
            self.anchors.append((self._anchor_attrs, " ".join("".join(self._anchor_text).split())))
            self._anchor_text = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._anchor_text is not None:
            self._anchor_text.append(data)
        self.text.append(data)


def _scan(src: str) -> _Scan:
    s = _Scan()
    s.feed(src)
    return s


def _plain(s: _Scan) -> str:
    return " ".join(" ".join(s.text).split())


CHECKLIST = [  # (id, nome, tipo)
    (1, "Aviso de que não é aconselhamento financeiro", "auto"),
    (2, "Sem promessa de resultado garantido", "auto"),
    (3, "Sem depoimento, nota ou contagem de clientes", "auto"),
    (4, "Aviso de que os resultados variam", "auto"),
    (5, "Sem urgência ou escassez falsa", "auto"),
    (6, "Dados de exemplo identificados como exemplo", "auto"),
    (7, "O único valor em dólar é o preço informado", "auto"),
    (8, "Descreve o que é entregue (planilha Excel + guia PDF)", "auto"),
    (9, "Política de reembolso ligada e com o prazo informado", "auto"),
    (10, "Política de privacidade ligada e descrevendo os dados", "auto"),
    (11, "E-mail de contato em todas as páginas", "auto"),
    (12, "Nome da empresa em todas as páginas", "auto"),
    (13, "Aviso de que não há afiliação com bancos, credores ou governo", "auto"),
    (14, "Título, descrição e um único H1 em cada página", "auto"),
    (15, "Idioma (lang=en) e viewport para celular", "auto"),
    (16, "Botão de compra honesto (só com checkout https; sem checkout, aviso)", "auto"),
    (17, "Sem script, iframe, rastreador ou recurso externo", "auto"),
    (18, "Imagens com alt e links internos que existem", "auto"),
    (19, "Políticas revisadas por profissional qualificado", "manual"),
    (20, "Compra de teste feita no checkout real", "manual"),
]


def run_checklist(files: dict[str, str], p: dict, attested: dict) -> list[dict]:
    """Roda os 20 itens. Os 18 primeiros são verificados no HTML; os 2 últimos só passam se o proprietário atestar."""
    scans = {n: _scan(src) for n, src in files.items()}
    plain = {n: _plain(s).lower() for n, s in scans.items()}
    every = " ".join(plain.values())
    idx = scans.get("index.html")
    results: dict[int, tuple[bool | None, str]] = {}

    missing = [n for n in PAGES if n not in files]
    ids = lambda s: {a.get("id") for _, a in s.tags if a.get("id")}  # noqa: E731

    results[1] = (NOT_ADVICE in every, "")
    hit = [w for w in GUARANTEE_WORDS if w in every]
    results[2] = (not hit, "encontrado: " + ", ".join(hit))
    hit = [w for w in SOCIAL_PROOF if w in every]
    hit += [m.group(0) for t in plain.values() for m in [_COUNT_CLAIM.search(t)] if m]
    hit += ["percentual"] if any(_PERCENT.search(t) for t in plain.values()) else []
    results[3] = (not hit, "encontrado: " + ", ".join(hit))
    results[4] = ("results vary" in every, "")
    hit = [w for w in URGENCY if w in every]
    results[5] = (not hit, "encontrado: " + ", ".join(hit))
    results[6] = ("example data" in plain.get("index.html", ""), "")
    shown = {re.sub(r"\s", "", m).lower() for t in plain.values() for m in _DOLLAR.findall(t)}
    want = format_price(p["price_cents"]).lower()
    results[7] = (shown == {want}, f"valores na página: {sorted(shown)}; esperado só {want}")
    t = plain.get("index.html", "")
    results[8] = ("excel workbook" in t and "pdf guide" in t, "")
    links = {a.get("href", "") for a, _ in (idx.anchors if idx else [])}
    results[9] = ("refund.html" in links and f"within {p['refund_days']} days" in plain.get("index.html", "")
                  and f"within {p['refund_days']} days" in plain.get("refund.html", ""), "")
    pv = plain.get("privacy.html", "")
    results[10] = ("privacy.html" in links and "email address" in pv and "payment" in pv and "do not sell" in pv, "")
    mail = f"mailto:{p['contact_email']}"
    no_mail = [n for n, s in scans.items() if not any(a.get("href") == mail for a, _ in s.anchors)]
    results[11] = (not no_mail and not missing, "sem e-mail em: " + ", ".join(no_mail + missing))
    no_name = [n for n, s in scans.items() if p["business_name"].lower() not in plain[n]]
    results[12] = (not no_name and not missing, "sem nome em: " + ", ".join(no_name + missing))
    results[13] = ("not affiliated with any bank, lender" in t, "")
    bad = []
    for n, s in scans.items():
        metas = [a for tg, a in s.tags if tg == "meta" and a.get("name") == "description" and a.get("content", "").strip()]
        if not s.title.strip() or not metas or sum(1 for tg, _ in s.tags if tg == "h1") != 1:
            bad.append(n)
    results[14] = (not bad and not missing, "problema em: " + ", ".join(bad + missing))
    bad = [n for n, s in scans.items()
           if not any(tg == "html" and a.get("lang") == "en" for tg, a in s.tags)
           or not any(tg == "meta" and a.get("name") == "viewport" for tg, a in s.tags)]
    results[15] = (not bad and not missing, "problema em: " + ", ".join(bad + missing))
    buy_links = [(a, tx) for a, tx in (idx.anchors if idx else []) if re.search(r"buy|purchase|checkout", tx, re.I)]
    if p["checkout_url"]:
        ok = len(buy_links) == 1 and buy_links[0][0].get("href") == p["checkout_url"] \
            and p["checkout_url"].startswith("https://")
        results[16] = (ok, "esperado exatamente 1 botão de compra apontando para o checkout informado")
    else:
        ok = not buy_links and "checkout is not open yet" in plain.get("index.html", "")
        results[16] = (ok, "sem checkout: não pode haver botão de compra e deve haver aviso")
    ext = []
    for n, s in scans.items():
        for tg, a in s.tags:
            if tg in ("script", "iframe", "object", "embed", "form"):
                ext.append(f"{n}:<{tg}>")
            for attr in ("src", "href", "action"):
                v = a.get(attr, "")
                if v.startswith(("http://", "https://", "//")) and v != p["checkout_url"]:
                    ext.append(f"{n}:{v}")
            if tg == "link" and a.get("rel") == "stylesheet":
                ext.append(f"{n}:stylesheet externo")
    results[17] = (not ext, "encontrado: " + ", ".join(ext[:5]))
    broken = []
    for n, s in scans.items():
        for tg, a in s.tags:
            if tg == "img" and not a.get("alt", "").strip():
                broken.append(f"{n}:img sem alt")
        for a, _ in s.anchors:
            h = a.get("href", "")
            if h in ("", "#") or h.startswith("javascript:"):
                broken.append(f"{n}:link vazio")
            elif h.startswith("#"):
                if h[1:] not in ids(s):
                    broken.append(f"{n}:{h}")
            elif not h.startswith(("mailto:", "http://", "https://")) and h not in files:
                broken.append(f"{n}:{h}")
    results[18] = (not broken, "encontrado: " + ", ".join(broken[:5]))
    for num, key in ((19, "professional_review"), (20, "test_purchase")):
        results[num] = (True if attested.get(key) is True else None,
                        "" if attested.get(key) is True else "NÃO atestado pelo proprietário")
    out = []
    for num, name, kind in CHECKLIST:
        ok, detail = results[num]
        out.append({"id": num, "name": name, "kind": kind,
                    "status": "skipped" if ok is None else ("pass" if ok else "fail"),
                    "detail": "" if ok is True else detail})
    return out
