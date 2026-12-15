from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import parse_qs, quote_plus, unquote, urlparse
import requests
import streamlit as st

st.set_page_config(
    page_title="Tech Price Finder — Top 3 Offerte",
    page_icon="🛒",
    layout="wide",
)

st.markdown(
    """
    <style>
        .offer-card {
            border: 1px solid rgba(128, 128, 128, 0.25);
            border-radius: 14px;
            padding: 18px;
            background: rgba(255, 255, 255, 0.02);
            height: 100%;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
        }
        .offer-top {
            display: flex;
            flex-direction: column;
        }
        .offer-img-wrap {
            width: 100%;
            height: 220px;
            display: flex;
            align-items: center;
            justify-content: center;
            border-radius: 10px;
            background: rgba(255, 255, 255, 0.04);
            margin: 8px 0 12px 0;
            overflow: hidden;
        }
        .offer-img-wrap img {
            width: 100%;
            height: 100%;
            object-fit: contain;
        }
        .offer-title {
            font-weight: 700;
            font-size: 1rem;
            line-height: 1.35;
            min-height: 2.7rem;
            display: -webkit-box;
            -webkit-line-clamp: 2;
            -webkit-box-orient: vertical;
            overflow: hidden;
        }
        .offer-bottom {
            display: flex;
            flex-direction: column;
            margin-top: 8px;
        }
        .price-tag {
            font-size: 1.7rem;
            font-weight: 800;
            color: #00b894;
            margin: 6px 0 6px 0;
        }
        .store-badge {
            display: inline-block;
            font-size: 0.82rem;
            font-weight: 600;
            padding: 3px 10px;
            border-radius: 999px;
            background: rgba(0, 184, 148, 0.14);
            color: #00b894;
            margin-bottom: 4px;
            width: fit-content;
        }
        .muted-meta {
            font-size: 0.85rem;
            opacity: 0.75;
            min-height: 1.3rem;
            margin-bottom: 8px;
        }
        div[data-testid="stVerticalBlock"] > div[data-testid="stVerticalBlockBorderWrapper"],
        div[data-testid="column"] > div[data-testid="stVerticalBlock"] {
            height: 100%;
        }
        div[data-testid="column"] > div[data-testid="stVerticalBlock"] > div:last-child {
            margin-top: auto;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# Top 5 siti web tech per usato e ricondizionato nei 5 principali mercati europei
REFURB_USED_SITES_BY_COUNTRY: Dict[str, List[str]] = {
    "it": [
        "backmarket.it",
        "refurbed.it",
        "subito.it",
        "smartgeneration.it",
        "swappie.com",
    ],
    "es": [
        "backmarket.es",
        "es.wallapop.com",
        "cashconverters.es",
        "pccomponentes.com",
        "certideal.es",
    ],
    "fr": [
        "backmarket.fr",
        "leboncoin.fr",
        "fr.shopping.rakuten.com",
        "certideal.com",
        "yesyes.fr",
    ],
    "uk": [
        "backmarket.co.uk",
        "uk.webuy.com",
        "musicmagpie.co.uk",
        "ebay.co.uk",
        "envirofone.com",
    ],
    "de": [
        "rebuy.de",
        "refurbed.de",
        "backmarket.de",
        "asgoodasnew.de",
        "clevertronic.de",
    ],
}

# Domini prevalentemente dedicati all'usato / annunci diretti
USED_PRIMARY_DOMAINS: Set[str] = {
    "subito.it",
    "es.wallapop.com",
    "wallapop.com",
    "cashconverters.es",
    "leboncoin.fr",
    "fr.shopping.rakuten.com",
    "uk.webuy.com",
    "ebay.co.uk",
    "ebay.it",
    "ebay.de",
    "ebay.fr",
    "ebay.es",
    "vinted.it",
    "vinted.fr",
    "vinted.es",
    "tatamax.it",
}

ALL_TRUSTED_REFURB_USED_DOMAINS: Set[str] = {
    dom for sites in REFURB_USED_SITES_BY_COUNTRY.values() for dom in sites
} | USED_PRIMARY_DOMAINS

KNOWN_TECH_BRANDS: Set[str] = {
    "apple", "iphone", "ipad", "macbook", "imac", "airpods", "watch",
    "samsung", "galaxy", "oppo", "xiaomi", "redmi", "poco", "realme",
    "huawei", "honor", "oneplus", "motorola", "google", "pixel",
    "sony", "lg", "asus", "lenovo", "hp", "dell", "acer", "msi",
    "dyson", "bose", "jbl", "nintendo", "playstation", "xbox", "blackview",
}

NON_STORE_DOMAINS: Set[str] = {
    "ifun.de", "iphone-ticker.de", "macrumors.com", "9to5mac.com", "appleinsider.com",
    "lesnumeriques.com", "hdblog.it", "tuttoandroid.net", "telefonino.net",
    "wired.it", "wired.com", "theverge.com", "cnet.com", "techradar.com",
    "tomshw.it", "hwupgrade.it", "gsmarena.com", "notebookcheck.net",
    "frandroid.com", "01net.com", "xatakamovil.com", "xataka.com",
    "chip.de", "computerbild.de", "netzwelt.de", "teltarif.de", "wikipedia.org",
    "duckduckgo.com", "google.com", "google.it",
}

REFURBISHED_KEYWORDS: Set[str] = {
    "ricondizionato", "ricondizionati", "refurbished", "rinnovato", "renewed",
    "reconditionné", "reconditionne", "wiederaufbereitet", "generalüberholt",
    "reacondicionado", "back market", "backmarket", "swappie", "refurbed",
    "certideal", "rebuy", "asgoodasnew", "clevertronic", "smartgeneration",
    "musicmagpie", "envirofone", "yesyes",
}

USED_KEYWORDS: Set[str] = {
    "usato", "usata", "usati", "seconda mano", "second hand", "secondhand",
    "used", "pre-owned", "preowned", "occasion", "gebraucht", "segunda mano",
    "subito", "wallapop", "leboncoin", "vinted", "tatamax", "cash converters",
    "webuy", "cex",
}

BROWSER_HEADERS: Dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.6 Safari/605.1.15"
    ),
    "Accept-Language": "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7",
}


def redact_api_key(text: str, api_key: str) -> str:
    if not text or not api_key:
        return text
    return text.replace(api_key, "***")


def clean_query_text(query: str) -> str:
    q = query.replace("“", '"').replace("”", '"').replace("’", "'")
    return re.sub(r"\s+", " ", q).strip()


def parse_price(raw_price: Any) -> Optional[float]:
    if raw_price is None:
        return None
    if isinstance(raw_price, (int, float)):
        val = float(raw_price)
        return val if val > 0 else None

    cleaned = (
        str(raw_price)
        .replace("\u20ac", "")
        .replace("$", "")
        .replace("£", "")
        .replace("EUR", "")
        .replace("USD", "")
        .replace("GBP", "")
        .strip()
    )
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")

    match = re.search(r"\d+(?:\.\d+)?", cleaned)
    if not match:
        return None
    try:
        val = float(match.group(0))
        return val if val > 0 else None
    except ValueError:
        return None


def detect_currency_symbol(raw_price: Any, gl: str) -> str:
    text = str(raw_price or "")
    if "€" in text or "EUR" in text.upper():
        return "€"
    if "$" in text or "USD" in text.upper():
        return "$"
    if "£" in text or "GBP" in text.upper():
        return "£"
    return {"it": "€", "de": "€", "fr": "€", "es": "€", "uk": "£", "us": "$"}.get(gl, "€")


def format_amount(amount: Optional[float], symbol: str = "€", fallback_text: str = "N/D") -> str:
    if amount is None:
        return fallback_text
    if symbol == "€":
        formatted = f"{amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"€ {formatted}"
    return f"{symbol}{amount:,.2f}"


def sanitize_url(raw_url: Any) -> str:
    if not raw_url:
        return ""
    url = str(raw_url).strip()
    return url if url.startswith(("http://", "https://")) else ""


def resolve_offer_url(item: Dict[str, Any], title: str, store_name: str, gl: str) -> str:
    for key in ("link", "offers_link", "product_link"):
        url = sanitize_url(item.get(key))
        if not url:
            continue
        low = url.lower()
        if "/shopping/product/" in low and "google." in low:
            continue
        return url

    domain = "google.it" if gl == "it" else "google.com"
    q = f"{title} {store_name}".strip()
    return f"https://www.{domain}/search?q={quote_plus(q)}"


def is_bnpl_context(text_around_price: str) -> bool:
    low = text_around_price.lower()
    bnpl_markers = (
        "per 3 mesi",
        "in 3 rate",
        "3 rate",
        "4 rate",
        "rata",
        "klarna",
        "scalapay",
        "satispay",
        "cofidis",
        "findomestic",
        "pagodil",
        "o paga",
        "sans frais",
        "monatliche",
        "plazos",
        "cuotas",
        "/mese",
        "/month",
    )
    return any(m in low for m in bnpl_markers)


def extract_full_price_from_snippet(text: str, gl: str) -> Tuple[Optional[float], str]:
    if not text:
        return None, "€"

    patterns = [
        r"(?:da\s+)?(?:€|EUR)\s*\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})?",
        r"\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})?\s*(?:€|EUR)",
        r"\$\s*\d{1,3}(?:,\d{3})*(?:\.\d{2})?",
        r"£\s*\d{1,3}(?:,\d{3})*(?:\.\d{2})?",
    ]
    valid_prices: List[Tuple[float, str]] = []
    for pat in patterns:
        for match in re.finditer(pat, text, flags=re.IGNORECASE):
            start, end = match.span()
            context = text[max(0, start - 35): min(len(text), end + 45)]
            if is_bnpl_context(context):
                continue
            if any(w in context.lower() for w in ("risparmia", "sconto di", "spare ", "save ")):
                continue
            raw_str = match.group(0)
            val = parse_price(raw_str)
            if val is not None and val > 0:
                valid_prices.append((val, detect_currency_symbol(raw_str, gl)))

    if not valid_prices:
        return None, detect_currency_symbol(text, gl)
    valid_prices.sort(key=lambda x: x[0])
    return valid_prices[0]


def is_blog_or_news_site(url: str, store_name: str) -> bool:
    low_url = url.lower()
    low_store = store_name.lower()
    return any(dom in low_url or dom.rstrip(".") in low_store for dom in NON_STORE_DOMAINS)


def is_trusted_refurb_used_domain(url: str) -> bool:
    low_url = url.lower()
    return any(dom in low_url for dom in ALL_TRUSTED_REFURB_USED_DOMAINS)


def tokenize_query(query: str) -> List[str]:
    raw_tokens = re.findall(r"[a-z0-9àèéìòù]+", query.lower())
    stopwords = {
        "con", "per", "da", "il", "lo", "la", "i", "gli", "le", "un", "una", "e", "o",
        "nero", "nera", "bianco", "bianca", "blu", "grigio", "argento", "gen",
    }
    return [t for t in raw_tokens if len(t) >= 2 and t not in stopwords]


def is_relevant_product(title: str, query_tokens: List[str], strict_match: bool) -> Tuple[bool, int]:
    t_lower = title.lower()
    if not query_tokens:
        return True, 0

    apple_family = {"apple", "iphone", "ipad", "macbook", "imac", "airpods", "watch"}
    if any(tok in apple_family for tok in query_tokens):
        other_brands = KNOWN_TECH_BRANDS - apple_family
        if any(re.search(rf"\b{re.escape(b)}\b", t_lower) for b in other_brands):
            return False, 0
    else:
        query_brands = {tok for tok in query_tokens if tok in KNOWN_TECH_BRANDS}
        if query_brands:
            other_brands = KNOWN_TECH_BRANDS - query_brands
            if any(re.search(rf"\b{re.escape(b)}\b", t_lower) for b in other_brands):
                return False, 0

    hits = sum(1 for tok in query_tokens if tok in t_lower)
    if strict_match:
        if "pro" in query_tokens and "max" in query_tokens:
            if "pro" not in t_lower or "max" not in t_lower:
                return False, hits
        needed = min(len(query_tokens), 2 if len(query_tokens) >= 2 else 1)
        return (hits >= needed), hits
    return (hits >= 1), hits


def matches_condition(text_blob: str, condition: str) -> bool:
    if condition == "Tutti":
        return True

    low = text_blob.lower()
    is_refurb = any(k in low for k in REFURBISHED_KEYWORDS) or bool(re.search(r"\bgrade\s*[abc]\b", low))
    is_used = any(k in low for k in USED_KEYWORDS)

    if condition == "Nuovo":
        return not is_refurb and not is_used
    if condition == "Ricondizionato":
        return is_refurb
    if condition == "Usato":
        return is_used
    return True


def build_localized_query(
    base_query: str,
    condition: str,
    gl: str,
    has_manual_store: bool = False,
) -> str:
    """
    Costruisce la query mirata per mercato e condizione.
    Per Ricondizionato e Usato sfrutta i 5 siti principali del paese (IT, ES, FR, UK, DE).
    """
    country_sites = REFURB_USED_SITES_BY_COUNTRY.get(gl, [])

    if condition == "Ricondizionato":
        term = {
            "it": "ricondizionato",
            "de": "refurbished",
            "fr": "reconditionné",
            "es": "reacondicionado",
            "uk": "refurbished",
        }.get(gl, "refurbished")

        if country_sites and not has_manual_store:
            # Seleziona i siti del paese dedicati principalmente al ricondizionato
            refurb_sites = [s for s in country_sites if s not in USED_PRIMARY_DOMAINS] or country_sites
            site_clause = " OR ".join(f"site:{d}" for d in refurb_sites[:5])
            return f"({site_clause}) {base_query} {term}"
        return f"{base_query} {term}"

    if condition == "Usato":
        term = {
            "it": "usato",
            "de": "gebraucht",
            "fr": "occasion",
            "es": "segunda mano",
            "uk": "used",
        }.get(gl, "used")

        if country_sites and not has_manual_store:
            # Include sia portali dell'usato sia store multi-grado del paese
            site_clause = " OR ".join(f"site:{d}" for d in country_sites[:5])
            return f"({site_clause}) {base_query} {term}"
        return f"{base_query} {term}"

    if condition == "Nuovo":
        prefix = "acquista" if gl == "it" else "buy"
        return f"{prefix} {base_query}"

    return base_query


def has_contract_or_subscription(text: str) -> bool:
    low = text.lower()
    patterns = [
        r"\bvertrag\b",
        r"\bhandyvertrag\b",
        r"\btarif\b",
        r"\bmobilfunk\b",
        r"\bmit\s+(?:telekom|vodafone|o2|congstar|freenet|tim|windtre|fastweb|iliad)\b",
        r"\b(?:magentamobil|vodafone\s+smart|o2\s+mobile)\b",
        r"\babbonamento\b",
        r"\bcontratto\b",
        r"/\s*(?:mese|monat|mois|mes|month)\b",
    ]
    return any(re.search(p, low) for p in patterns)


def get_market_configs(market_scope: str) -> List[Tuple[str, str, str]]:
    if market_scope == "Italia":
        return [("it", "it", "Italia")]
    if market_scope == "Europa":
        return [
            ("it", "it", "Italia"),
            ("de", "de", "Germania"),
            ("fr", "fr", "Francia"),
            ("es", "es", "Spagna"),
            ("uk", "en", "Regno Unito"),
        ]
    return [
        ("it", "it", "Italia"),
        ("de", "de", "Germania"),
        ("fr", "fr", "Francia"),
        ("es", "es", "Spagna"),
        ("uk", "en", "Regno Unito"),
        ("us", "en", "Stati Uniti"),
    ]


@st.cache_data(ttl=120, show_spinner=False)
def get_serpapi_account_status(api_key: str) -> Dict[str, Any]:
    if not api_key:
        return {}
    try:
        r = requests.get("https://serpapi.com/account.json", params={"api_key": api_key}, timeout=10)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return {}


def safe_serpapi_get(params: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
    resp = requests.get("https://serpapi.com/search.json", params=params, timeout=25)
    if resp.status_code == 429:
        return {}, True
    resp.raise_for_status()
    payload = resp.json()
    if "error" in payload:
        err_msg = str(payload["error"]).lower()
        if "hasn't returned any results" in err_msg or "no results" in err_msg:
            return {}, False
        if "rate limit" in err_msg or "too many requests" in err_msg:
            return {}, True
        raise RuntimeError(payload["error"])
    return payload, False


def search_duckduckgo_fallback(query_str: str, gl: str) -> List[Dict[str, str]]:
    kl_map = {"it": "it-it", "de": "de-de", "fr": "fr-fr", "es": "es-es", "uk": "uk-en", "us": "us-en"}
    kl = kl_map.get(gl, "it-it")
    results: List[Dict[str, str]] = []
    try:
        resp = requests.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query_str, "kl": kl},
            headers=BROWSER_HEADERS,
            timeout=15,
        )
        if resp.status_code != 200:
            return []
        html = resp.text

        blocks = re.findall(
            r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?'
            r'(?:<a[^>]+class="result__snippet"[^>]*>(.*?)</a>|<div[^>]+class="result__snippet"[^>]*>(.*?)</div>)',
            html,
            flags=re.DOTALL | re.IGNORECASE,
        )
        for raw_href, raw_title, snip1, snip2 in blocks:
            href = raw_href
            if "uddg=" in href:
                parsed = parse_qs(urlparse(href).query)
                href = unquote(parsed.get("uddg", [""])[0])
            clean_url = sanitize_url(href)
            if not clean_url:
                continue
            title = re.sub(r"<[^>]+>", "", raw_title).strip()
            snippet = re.sub(r"<[^>]+>", "", (snip1 or snip2 or "")).strip()
            results.append({"title": title, "link": clean_url, "snippet": snippet})
    except Exception:
        return []
    return results


def _extract_jsonld_offers(html: str, query_tokens: List[str]) -> List[Tuple[str, float]]:
    found: List[Tuple[str, float]] = []
    scripts = re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )

    def walk(node: Any, inherited_name: str = "") -> None:
        if isinstance(node, list):
            for el in node:
                walk(el, inherited_name)
            return
        if not isinstance(node, dict):
            return

        name = str(node.get("name") or inherited_name or "").strip()
        node_type = str(node.get("@type") or "").lower()

        if "offer" in node_type or "price" in node or "lowprice" in node:
            raw_p = node.get("price") or node.get("lowPrice")
            p_val = parse_price(raw_p)
            if p_val and p_val > 0:
                found.append((name, p_val))

        for k, v in node.items():
            if k in ("offers", "itemListElement", "@graph", "hasVariant", "item"):
                walk(v, name)

    for raw_json in scripts:
        try:
            data = json.loads(raw_json.strip())
            walk(data)
        except Exception:
            continue

    if not found:
        return []

    relevant = [
        (n, p) for (n, p) in found
        if not n or all(tok in n.lower() for tok in query_tokens if tok not in {"apple"})
    ]
    return relevant if relevant else found


def _extract_og_image(html: str) -> str:
    m = re.search(
        r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\'](https?://[^"\']+)["\']',
        html,
        flags=re.IGNORECASE,
    )
    if not m:
        m = re.search(
            r'<meta[^>]+content=["\'](https?://[^"\']+)["\'][^>]+property=["\']og:image["\']',
            html,
            flags=re.IGNORECASE,
        )
    return sanitize_url(m.group(1)) if m else ""


def verify_candidate_on_live_page(
    candidate: Dict[str, Any],
    query_tokens: List[str],
    min_price: Optional[float],
    max_price: Optional[float],
) -> Optional[Dict[str, Any]]:
    url = candidate.get("link", "")
    if not url or "google." in url.lower():
        return candidate

    try:
        resp = requests.get(url, headers=BROWSER_HEADERS, timeout=10, allow_redirects=True)
        if resp.status_code >= 400 or not resp.text:
            return None if candidate.get("needs_verification") else candidate
        html = resp.text[:400_000]
    except Exception:
        return None if candidate.get("needs_verification") else candidate

    jsonld_offers = _extract_jsonld_offers(html, query_tokens)
    verified_price: Optional[float] = None
    verified_title: str = candidate["title"]

    if jsonld_offers:
        jsonld_offers.sort(key=lambda x: x[1])
        for name, price_val in jsonld_offers:
            if min_price and price_val < min_price:
                continue
            if max_price and price_val > max_price:
                continue
            verified_price = price_val
            if name and len(name) >= 6:
                verified_title = name
            break

    if verified_price is None:
        visible_text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.DOTALL | re.IGNORECASE)
        visible_text = re.sub(r"<[^>]+>", " ", visible_text)
        visible_text = re.sub(r"\s+", " ", visible_text)

        core_pattern = r".{0,120}".join(re.escape(tok) for tok in query_tokens if tok not in {"apple"})
        block_prices: List[float] = []
        if core_pattern:
            for m in re.finditer(core_pattern, visible_text, flags=re.IGNORECASE):
                window = visible_text[max(0, m.start() - 40): min(len(visible_text), m.end() + 220)]
                for pm in re.finditer(
                    r"(?:da\s+)?(?:€|EUR|£|\$)\s*\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})?|\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})?\s*(?:€|EUR|£|\$)",
                    window,
                    flags=re.IGNORECASE,
                ):
                    p_ctx = window[max(0, pm.start() - 35): min(len(window), pm.end() + 45)]
                    if is_bnpl_context(p_ctx):
                        continue
                    val = parse_price(pm.group(0))
                    if val is not None:
                        if min_price and val < min_price:
                            continue
                        if max_price and val > max_price:
                            continue
                        block_prices.append(val)

        if block_prices:
            verified_price = min(block_prices)

    if verified_price is None:
        return None if candidate.get("needs_verification") else candidate

    thumb = candidate.get("thumbnail") or _extract_og_image(html)

    updated = dict(candidate)
    updated["title"] = verified_title
    updated["price_num"] = verified_price
    updated["price_display"] = format_amount(verified_price, candidate.get("currency_sym", "€"))
    updated["thumbnail"] = thumb
    updated["delivery"] = "Prezzo verificato sul sito"
    return updated


def get_demo_offers(query: str, condition: str) -> List[Dict[str, Any]]:
    base_name = clean_query_text(query) or "Apple iPad Pro 11"
    cond_tag = "" if condition == "Tutti" else f" ({condition})"
    if condition == "Ricondizionato":
        return [
            {
                "title": f"{base_name} 256GB Wi-Fi{cond_tag}",
                "store": "rebuy.de",
                "market_label": "Germania",
                "price_num": 649.00,
                "price_display": "€ 649,00",
                "delivery": "Prezzo verificato sul sito",
                "link": "https://www.rebuy.de",
                "thumbnail": "",
                "hits": 4,
            },
            {
                "title": f"{base_name} 256GB Wi-Fi{cond_tag}",
                "store": "backmarket.it",
                "market_label": "Italia",
                "price_num": 669.00,
                "price_display": "€ 669,00",
                "delivery": "Prezzo verificato sul sito",
                "link": "https://www.backmarket.it",
                "thumbnail": "",
                "hits": 4,
            },
            {
                "title": f"{base_name} 256GB Wi-Fi{cond_tag}",
                "store": "refurbed.it",
                "market_label": "Italia",
                "price_num": 689.00,
                "price_display": "€ 689,00",
                "delivery": "Prezzo verificato sul sito",
                "link": "https://www.refurbed.it",
                "thumbnail": "",
                "hits": 4,
            },
        ]
    if condition == "Usato":
        return [
            {
                "title": f"{base_name} 256GB Wi-Fi{cond_tag}",
                "store": "es.wallapop.com",
                "market_label": "Spagna",
                "price_num": 540.00,
                "price_display": "€ 540,00",
                "delivery": "Prezzo verificato sul sito",
                "link": "https://es.wallapop.com",
                "thumbnail": "",
                "hits": 4,
            },
            {
                "title": f"{base_name} 256GB Wi-Fi{cond_tag}",
                "store": "subito.it",
                "market_label": "Italia",
                "price_num": 560.00,
                "price_display": "€ 560,00",
                "delivery": "Prezzo verificato sul sito",
                "link": "https://www.subito.it",
                "thumbnail": "",
                "hits": 4,
            },
            {
                "title": f"{base_name} 256GB Wi-Fi{cond_tag}",
                "store": "leboncoin.fr",
                "market_label": "Francia",
                "price_num": 575.00,
                "price_display": "€ 575,00",
                "delivery": "Prezzo verificato sul sito",
                "link": "https://www.leboncoin.fr",
                "thumbnail": "",
                "hits": 4,
            },
        ]
    return [
        {
            "title": f"{base_name} 256GB Wi-Fi{cond_tag}",
            "store": "Amazon.de",
            "market_label": "Germania",
            "price_num": 899.00,
            "price_display": "€ 899,00",
            "delivery": "Prezzo verificato sul sito",
            "link": "https://www.amazon.de",
            "thumbnail": "",
            "hits": 4,
        },
        {
            "title": f"{base_name} 256GB Wi-Fi{cond_tag}",
            "store": "Amazon.it",
            "market_label": "Italia",
            "price_num": 929.00,
            "price_display": "€ 929,00",
            "delivery": "Prezzo verificato sul sito",
            "link": "https://www.amazon.it",
            "thumbnail": "",
            "hits": 4,
        },
        {
            "title": f"{base_name} 256GB{cond_tag}",
            "store": "MediaWorld",
            "market_label": "Italia",
            "price_num": 949.00,
            "price_display": "€ 949,00",
            "delivery": "Prezzo verificato sul sito",
            "link": "https://www.mediaworld.it",
            "thumbnail": "",
            "hits": 4,
        },
    ]


@st.cache_data(ttl=1800, show_spinner=False)
def search_top_three_offers(
    query: str,
    api_key: str,
    market_scope: str = "Europa",
    condition: str = "Nuovo",
    store_filter: str = "",
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    exclude_accessories: bool = True,
    exclude_contracts: bool = True,
    strict_match: bool = True,
) -> Tuple[List[Dict[str, Any]], bool]:
    cleaned_q = clean_query_text(query)
    has_manual_store = bool(store_filter.strip())
    if has_manual_store:
        cleaned_q = f"{cleaned_q} {store_filter.strip()}"

    markets = get_market_configs(market_scope)
    tokens = tokenize_query(query)

    accessory_words = {
        "cover", "custodia", "case", "pellicola", "vetro", "supporto", "stand",
        "cavo", "caricatore", "alimentatore", "adattatore", "pennino", "pencil",
        "giocattolo", "bambini", "kids", "integratore", "zinco", "zinc", "compresse",
    }

    raw_candidates: List[Dict[str, Any]] = []
    seen_urls: Set[str] = set()
    used_fallback = False

    for idx_m, (gl, hl, market_label) in enumerate(markets):
        if idx_m > 0:
            time.sleep(0.35)

        localized_q = build_localized_query(
            cleaned_q,
            condition,
            gl,
            has_manual_store=has_manual_store,
        )
        payload: Dict[str, Any] = {}
        is_429 = True

        if api_key and not used_fallback:
            params = {
                "engine": "google",
                "q": localized_q,
                "api_key": api_key,
                "gl": gl,
                "hl": hl,
                "num": 20,
            }
            payload, is_429 = safe_serpapi_get(params)
            if is_429:
                used_fallback = True

        if is_429 or not api_key:
            ddg_rows = search_duckduckgo_fallback(localized_q, gl)
            organic_list = [
                {
                    "title": r["title"],
                    "link": r["link"],
                    "snippet": r["snippet"],
                    "source": "",
                }
                for r in ddg_rows
            ]
            shopping_blocks = []
        else:
            shopping_blocks = (
                (payload.get("shopping_results") or [])
                + (payload.get("inline_shopping_results") or [])
            )
            organic_list = payload.get("organic_results") or []

        # A) Blocchi shopping
        for item in shopping_blocks:
            title = (item.get("title") or "").strip()
            if not title:
                continue

            raw_price = item.get("extracted_price") or item.get("price")
            price_num = parse_price(raw_price)
            if price_num is None or price_num <= 0:
                continue
            if min_price is not None and min_price > 0 and price_num < min_price:
                continue
            if max_price is not None and max_price > 0 and price_num > max_price:
                continue

            store_name = (item.get("source") or item.get("seller") or "Store online").strip()
            if store_filter.strip() and store_filter.strip().lower() not in store_name.lower():
                continue

            offer_url = resolve_offer_url(item, title, store_name, gl)
            if is_blog_or_news_site(offer_url, store_name):
                continue

            t_lower = title.lower()
            if exclude_accessories and any(w in t_lower for w in accessory_words):
                continue
            if exclude_contracts and has_contract_or_subscription(f"{title} {store_name}"):
                continue
            if not matches_condition(f"{title} {store_name} {offer_url}", condition):
                continue

            ok, hits = is_relevant_product(title, tokens, strict_match=strict_match)
            if not ok:
                continue

            if offer_url in seen_urls:
                continue
            seen_urls.add(offer_url)

            trusted_bonus = 1 if is_trusted_refurb_used_domain(offer_url) else 0
            currency_sym = detect_currency_symbol(item.get("price") or raw_price, gl)
            raw_candidates.append(
                {
                    "title": title,
                    "store": store_name,
                    "market_label": market_label,
                    "price_num": price_num,
                    "currency_sym": currency_sym,
                    "price_display": format_amount(price_num, currency_sym, str(item.get("price") or "N/D")),
                    "delivery": (item.get("delivery") or "").strip(),
                    "link": offer_url,
                    "thumbnail": sanitize_url(item.get("thumbnail")),
                    "hits": hits + trusted_bonus,
                    "needs_verification": False,
                }
            )

        # B) Risultati organici (inclusi i 25 siti europei per Usato e Ricondizionato)
        for org in organic_list:
            title = (org.get("title") or "").strip()
            snippet = (org.get("snippet") or "").strip()
            org_link = sanitize_url(org.get("link"))
            if not title or not org_link:
                continue

            source_label = (org.get("source") or "").strip()
            if not source_label:
                m_dom = re.search(r"https?://(?:www\.)?([^/]+)", org_link)
                source_label = m_dom.group(1) if m_dom else "Web Store"

            if is_blog_or_news_site(org_link, source_label):
                continue

            if store_filter.strip():
                sf_low = store_filter.strip().lower()
                if sf_low not in source_label.lower() and sf_low not in org_link.lower():
                    continue

            combined_low = f"{title} {snippet}".lower()
            if exclude_accessories and any(w in combined_low for w in accessory_words):
                continue
            if exclude_contracts and has_contract_or_subscription(f"{title} {snippet} {source_label}"):
                continue
            if not matches_condition(f"{title} {snippet} {source_label} {org_link}", condition):
                continue

            ok, hits = is_relevant_product(title, tokens, strict_match=strict_match)
            if not ok:
                continue

            if org_link in seen_urls:
                continue
            seen_urls.add(org_link)

            rich_price = (
                org.get("rich_snippet", {})
                .get("top", {})
                .get("detected_extensions", {})
                .get("price")
            )
            price_num = parse_price(rich_price)
            currency_sym = detect_currency_symbol(rich_price or f"{title} {snippet}", gl)

            if price_num is None:
                price_num, currency_sym = extract_full_price_from_snippet(f"{title} {snippet}", gl)

            is_trusted_site = is_trusted_refurb_used_domain(org_link)
            has_bnpl = is_bnpl_context(f"{title} {snippet}")

            # I 25 siti top europei vengono sempre inviati alla verifica live anche senza prezzo nello snippet
            if price_num is None and not has_bnpl and not used_fallback and not is_trusted_site:
                continue

            if price_num is not None and not has_bnpl:
                if min_price is not None and min_price > 0 and price_num < min_price:
                    continue
                if max_price is not None and max_price > 0 and price_num > max_price:
                    continue

            trusted_bonus = 1 if is_trusted_site else 0
            raw_candidates.append(
                {
                    "title": title,
                    "store": source_label,
                    "market_label": market_label,
                    "price_num": price_num if price_num is not None else 9999.0,
                    "currency_sym": currency_sym,
                    "price_display": format_amount(price_num, currency_sym),
                    "delivery": "Store Certificato" if is_trusted_site else "Ricerca Web",
                    "link": org_link,
                    "thumbnail": sanitize_url(org.get("thumbnail")),
                    "hits": hits + trusted_bonus,
                    "needs_verification": True,
                }
            )

    raw_candidates.sort(key=lambda x: (x["price_num"], -x["hits"]))
    to_verify = raw_candidates[:12]

    verified_results: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = [
            executor.submit(verify_candidate_on_live_page, cand, tokens, min_price, max_price)
            for cand in to_verify
        ]
        for fut in as_completed(futures):
            res = fut.result()
            if res is not None and res.get("price_num") and res["price_num"] < 9999.0:
                verified_results.append(res)

    final_list: List[Dict[str, Any]] = []
    seen_final: Set[Tuple[str, float]] = set()
    verified_results.sort(key=lambda x: (x["price_num"], -x["hits"]))

    for item in verified_results:
        key = (item["store"].lower(), round(item["price_num"], 2))
        if key in seen_final:
            continue
        seen_final.add(key)
        final_list.append(item)
        if len(final_list) >= 3:
            break

    return final_list, used_fallback


# --- Interfaccia principale ---
st.title("🛒 Tech Price Finder — Top 3 Migliori Prezzi")
st.caption(
    "Confronta i prezzi reali in Italia ed Europa, con focus dedicato sui Top 25 siti europei per Usato e Ricondizionato."
)

secret_key = ""
try:
    secret_key = str(st.secrets.get("SERPAPI_API_KEY", "")).strip()
except Exception:
    secret_key = ""

with st.sidebar:
    st.header("Impostazioni ricerca")
    market_scope = st.radio(
        "Mercato",
        options=["Italia", "Europa", "Mondo"],
        index=1,
        help="Europa include Italia, Germania, Francia, Spagna e Regno Unito.",
    )
    condition_choice = st.radio(
        "Condizione",
        options=["Nuovo", "Ricondizionato", "Usato", "Tutti"],
        index=1,
        help="Per Ricondizionato e Usato interroga prioritariamente i 5 principali store tech di ogni paese.",
    )
    use_demo = st.checkbox(
        "Usa modalità Demo (senza API key)",
        value=False,
    )
    strict_relevance = st.checkbox(
        "Filtro pertinenza sul modello",
        value=True,
        help="Mantiene i risultati coerenti con il modello cercato ed esclude brand concorrenti.",
    )
    no_accessories = st.checkbox(
        "Escludi accessori",
        value=True,
    )
    no_contracts = st.checkbox(
        "Escludi abbonamenti e pagamenti a rate",
        value=True,
    )
    store_hint = st.text_input(
        "Filtra per sito specifico (opzionale)",
        placeholder="es. Back Market, Subito, rebuy, Wallapop",
    )
    min_budget = st.number_input(
        "Prezzo minimo (0 = nessun limite)",
        min_value=0.0,
        step=50.0,
        value=100.0,
    )
    max_budget = st.number_input(
        "Prezzo massimo (0 = nessun limite)",
        min_value=0.0,
        step=50.0,
        value=0.0,
    )

    with st.expander("Top 25 siti Usato / Ricondizionato"):
        country_names = {
            "it": "🇮🇹 Italia",
            "es": "🇪🇸 Spagna",
            "fr": "🇫🇷 Francia",
            "uk": "🇬🇧 Regno Unito",
            "de": "🇩🇪 Germania",
        }
        for code, sites in REFURB_USED_SITES_BY_COUNTRY.items():
            st.markdown(f"**{country_names[code]}:** " + ", ".join(f"`{s}`" for s in sites))

    if secret_key:
        acc = get_serpapi_account_status(secret_key)
        if acc:
            left = acc.get("plan_searches_left")
            hourly = acc.get("account_rate_limit_per_hour")
            if left is not None:
                st.caption(f"Quota SerpApi residua: **{left}** ricerche/mese (limite: {hourly}/ora)")

col_input, col_btn = st.columns([4, 1], vertical_alignment="bottom")
with col_input:
    device_query = st.text_input(
        "Quale device stai cercando?",
        placeholder="Es. Apple iPad Pro 11, Apple iPad mini, Apple iPhone 15 Pro Max...",
        value="",
    )
with col_btn:
    search_clicked = st.button("Cerca Top 3", type="primary", use_container_width=True)

st.markdown("**Esempi rapidi:**")
ex1, ex2, ex3 = st.columns(3)
quick_query: Optional[str] = None
if ex1.button("Apple iPad mini", use_container_width=True):
    quick_query = "Apple iPad mini"
if ex2.button("Apple iPhone 15 Pro Max", use_container_width=True):
    quick_query = "Apple iPhone 15 Pro Max"
if ex3.button("Apple iPad Pro 11", use_container_width=True):
    quick_query = "Apple iPad Pro 11"

active_query = clean_query_text(quick_query or (device_query if (search_clicked or device_query.strip()) else ""))

if search_clicked or quick_query:
    if not active_query:
        st.warning("Scrivi prima il nome di un dispositivo nel campo di ricerca.")
    else:
        min_val = min_budget if min_budget > 0 else None
        max_val = max_budget if max_budget > 0 else None
        try:
            if use_demo:
                top_three = get_demo_offers(active_query, condition_choice)
                if min_val is not None:
                    top_three = [o for o in top_three if o["price_num"] >= min_val]
                if max_val is not None:
                    top_three = [o for o in top_three if o["price_num"] <= max_val]
                top_three = top_three[:3]
            else:
                with st.spinner(
                    f"Sto cercando e verificando i prezzi reali ({market_scope} • {condition_choice}) per '{active_query}'..."
                ):
                    top_three, used_fb = search_top_three_offers(
                        query=active_query,
                        api_key=secret_key,
                        market_scope=market_scope,
                        condition=condition_choice,
                        store_filter=store_hint,
                        min_price=min_val,
                        max_price=max_val,
                        exclude_accessories=no_accessories,
                        exclude_contracts=no_contracts,
                        strict_match=strict_relevance,
                    )

                if used_fb and secret_key:
                    st.info(
                        "Limite temporaneo SerpApi raggiunto (429): la ricerca è stata completata automaticamente tramite motore web alternativo."
                    )

            if not top_three:
                st.info(
                    "Nessuna offerta verificata trovata con questi filtri. Prova a cambiare 'Condizione', abbassare il 'Prezzo minimo' o deselezionare 'Filtro pertinenza sul modello'."
                )
            else:
                st.subheader(
                    f"Top {len(top_three)} offerte reali più basse ({market_scope} • {condition_choice}) per: {active_query}"
                )
                cols = st.columns(len(top_three))

                for idx, (col, offer) in enumerate(zip(cols, top_three), start=1):
                    with col:
                        with st.container():
                            st.markdown('<div class="offer-card">', unsafe_allow_html=True)
                            st.markdown('<div class="offer-top">', unsafe_allow_html=True)
                            st.markdown(
                                f'<span class="store-badge">#{idx} • {offer["store"]} • {offer["market_label"]}</span>',
                                unsafe_allow_html=True,
                            )
                            if offer.get("thumbnail"):
                                st.markdown(
                                    f'<div class="offer-img-wrap"><img src="{offer["thumbnail"]}" alt="{offer["title"]}" /></div>',
                                    unsafe_allow_html=True,
                                )
                            else:
                                st.markdown(
                                    '<div class="offer-img-wrap"><span class="muted-meta">Nessuna anteprima</span></div>',
                                    unsafe_allow_html=True,
                                )
                            st.markdown(
                                f'<div class="offer-title" title="{offer["title"]}">{offer["title"]}</div>',
                                unsafe_allow_html=True,
                            )
                            st.markdown("</div>", unsafe_allow_html=True)

                            st.markdown('<div class="offer-bottom">', unsafe_allow_html=True)
                            st.markdown(
                                f'<div class="price-tag">{offer["price_display"]}</div>',
                                unsafe_allow_html=True,
                            )
                            delivery_txt = f"🚚 {offer['delivery']}" if offer.get("delivery") else "&nbsp;"
                            st.markdown(
                                f'<div class="muted-meta">{delivery_txt}</div>',
                                unsafe_allow_html=True,
                            )
                            st.markdown("</div>", unsafe_allow_html=True)
                            st.markdown("</div>", unsafe_allow_html=True)

                        offer_url = sanitize_url(offer.get("link"))
                        if offer_url:
                            st.link_button("Vai all'offerta", offer_url, use_container_width=True)

        except requests.HTTPError as http_err:
            st.error(f"Errore HTTP durante la ricerca: {redact_api_key(str(http_err), secret_key)}")
        except Exception as exc:
            st.error(f"Si è verificato un errore durante la ricerca: {redact_api_key(str(exc), secret_key)}")
