import re
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import quote_plus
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
    "chip.de", "computerbild.de", "netzwelt.de", "teltarif.de", "idealo.", "trovaprezzi.",
}

REFURBISHED_KEYWORDS: Set[str] = {
    "ricondizionato", "ricondizionati", "refurbished", "rinnovato", "renewed",
    "reconditionné", "reconditionne", "wiederaufbereitet", "generalüberholt",
    "reacondicionado", "back market", "backmarket", "swappie", "refurbed", "certideal",
}

USED_KEYWORDS: Set[str] = {
    "usato", "usata", "usati", "seconda mano", "second hand", "secondhand",
    "used", "pre-owned", "preowned", "occasion", "gebraucht", "segunda mano",
    "subito.it", "wallapop", "vinted",
}


def clean_query_text(query: str) -> str:
    q = query.replace("“", '"').replace("”", '"').replace("’", "'")
    return re.sub(r"\s+", " ", q).strip()


def parse_price(raw_price: Any) -> Optional[float]:
    if raw_price is None:
        return None
    if isinstance(raw_price, (int, float)):
        return float(raw_price)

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
        return float(match.group(0))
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


def is_installment_or_bnpl_price(text: str) -> bool:
    """Rileva rate Klarna, PayPal 3 rate, Scalapay, Satispay o pagamenti mensili."""
    low = text.lower()
    bnpl_patterns = [
        r"\b(?:per|in)\s*\d+\s*mesi\b",
        r"\b\d+\s*rate\b",
        r"\brata\s*(?:da|mensile)\b",
        r"\b(?:klarna|scalapay|satispay|cofidis|findomestic|pagodil|clearpay|afterpay)\b",
        r"\b(?:3x|4x|12x|24x)\s*sans\s*frais\b",
        r"\b(?:monatliche?\s*rate|raten|finanzierung)\b",
        r"\b(?:plazos|cuotas)\b",
        r"\bo\s+paga\s+€",
    ]
    return any(re.search(p, low) for p in bnpl_patterns)


def is_non_store_or_category_page(url: str, title: str, store_name: str) -> bool:
    """Esclude blog/notizie e pagine di categoria multi-modello (es. '15 | 15 Plus | 15 Pro | 15 Pro Max')."""
    low_url = url.lower()
    low_title = title.lower()
    low_store = store_name.lower()

    if any(dom in low_url or dom.rstrip(".") in low_store for dom in NON_STORE_DOMAINS):
        return True

    # Pagine categoria con più modelli separati da "|"
    if title.count("|") >= 2:
        return True

    # Rileva elenchi di più linee prodotto nello stesso titolo
    if sum(1 for m in ("air", "pro", "mini", "plus") if re.search(rf"\b{m}\b", low_title)) >= 2:
        # Eccezione legittima: "Pro Max" contiene sia "pro" che "max", ma non "plus" o "mini"
        if not ("pro max" in low_title and "plus" not in low_title and "mini" not in low_title and "air" not in low_title):
            return True

    category_phrases = (
        "acquisti online",
        "cellulari usati",
        "smartphone usati",
        "al mejor precio",
        "au meilleur prix",
        "zum besten preis",
        "miglior prezzo",
        "tutti i modelli",
        "preisnachlass",
        "/collections/",
        "/categoria/",
        "/c/",
    )
    if any(p in low_title or p in low_url for p in category_phrases):
        return True

    return False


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
        # Se nella query c'è "pro max", verifica che ci siano entrambi nel titolo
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


def build_localized_query(base_query: str, condition: str, gl: str) -> str:
    if condition == "Ricondizionato":
        term = {
            "it": "ricondizionato",
            "de": "refurbished",
            "fr": "reconditionné",
            "es": "reacondicionado",
        }.get(gl, "refurbished")
        return f"{base_query} {term}"
    if condition == "Usato":
        term = {
            "it": "usato",
            "de": "gebraucht",
            "fr": "occasion",
            "es": "segunda mano",
        }.get(gl, "used")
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
        ]
    return [
        ("it", "it", "Italia"),
        ("de", "de", "Germania"),
        ("uk", "en", "Regno Unito"),
        ("us", "en", "Stati Uniti"),
    ]


def safe_serpapi_get(params: Dict[str, Any]) -> Dict[str, Any]:
    resp = requests.get("https://serpapi.com/search.json", params=params, timeout=25)
    resp.raise_for_status()
    payload = resp.json()
    if "error" in payload:
        err_msg = str(payload["error"]).lower()
        if "hasn't returned any results" in err_msg or "no results" in err_msg:
            return {}
        raise RuntimeError(payload["error"])
    return payload


def get_demo_offers(query: str, condition: str) -> List[Dict[str, Any]]:
    base_name = clean_query_text(query) or "Apple iPhone 15 Pro Max"
    cond_tag = "" if condition == "Tutti" else f" ({condition})"
    factor = 1.0 if condition in {"Nuovo", "Tutti"} else (0.78 if condition == "Ricondizionato" else 0.65)
    return [
        {
            "title": f"{base_name} 256GB Titanio Naturale{cond_tag}",
            "store": "Amazon.de" if condition != "Usato" else "Subito.it",
            "market_label": "Germania" if condition != "Usato" else "Italia",
            "price_num": round(849.00 * factor, 2),
            "price_display": format_amount(round(849.00 * factor, 2), "€"),
            "delivery": "Spedizione UE",
            "link": "https://www.amazon.de",
            "thumbnail": "",
            "hits": 4,
        },
        {
            "title": f"{base_name} 256GB Titanio Nero{cond_tag}",
            "store": "Back Market" if condition == "Ricondizionato" else "Amazon.it",
            "market_label": "Italia",
            "price_num": round(879.00 * factor, 2),
            "price_display": format_amount(round(879.00 * factor, 2), "€"),
            "delivery": "Spedizione gratuita",
            "link": "https://www.amazon.it",
            "thumbnail": "",
            "hits": 4,
        },
        {
            "title": f"{base_name} 256GB{cond_tag}",
            "store": "MediaWorld" if condition == "Nuovo" else "eBay",
            "market_label": "Italia",
            "price_num": round(899.00 * factor, 2),
            "price_display": format_amount(round(899.00 * factor, 2), "€"),
            "delivery": "Disponibile online",
            "link": "https://www.mediaworld.it",
            "thumbnail": "",
            "hits": 4,
        },
    ]


@st.cache_data(ttl=300, show_spinner=False)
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
) -> List[Dict[str, Any]]:
    """Cerca schede prodotto reali con prezzo intero verificato (senza rate Klarna/PayPal né vetrine multi-modello)."""
    cleaned_q = clean_query_text(query)
    if store_filter.strip():
        cleaned_q = f"{cleaned_q} {store_filter.strip()}"

    markets = get_market_configs(market_scope)
    tokens = tokenize_query(query)

    accessory_words = {
        "cover", "custodia", "case", "pellicola", "vetro", "supporto", "stand",
        "cavo", "caricatore", "alimentatore", "adattatore", "pennino", "pencil",
        "giocattolo", "bambini", "kids", "integratore", "zinco", "zinc", "compresse",
    }

    candidates: List[Dict[str, Any]] = []
    seen_keys: Set[Tuple[str, str, float]] = set()

    for gl, hl, market_label in markets:
        localized_q = build_localized_query(cleaned_q, condition, gl)

        web_params = {
            "engine": "google",
            "q": localized_q,
            "api_key": api_key,
            "gl": gl,
            "hl": hl,
            "num": 20,
        }
        payload_web = safe_serpapi_get(web_params)

        shop_params = {
            "engine": "google_shopping",
            "q": localized_q,
            "api_key": api_key,
            "gl": gl,
            "hl": hl,
            "num": 25,
        }
        payload_shop = safe_serpapi_get(shop_params)

        shopping_blocks = (
            (payload_shop.get("shopping_results") or [])
            + (payload_web.get("shopping_results") or [])
            + (payload_web.get("inline_shopping_results") or [])
        )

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
            if is_non_store_or_category_page(offer_url, title, store_name):
                continue

            t_lower = title.lower()
            if exclude_accessories and any(w in t_lower for w in accessory_words):
                continue
            if exclude_contracts and (has_contract_or_subscription(f"{title} {store_name}") or is_installment_or_bnpl_price(title)):
                continue
            if not matches_condition(f"{title} {store_name}", condition):
                continue

            ok, hits = is_relevant_product(title, tokens, strict_match=strict_match)
            if not ok:
                continue

            currency_sym = detect_currency_symbol(item.get("price") or raw_price, gl)
            dedup_key = (title.lower(), store_name.lower(), round(price_num, 2))
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            candidates.append(
                {
                    "title": title,
                    "store": store_name,
                    "market_label": market_label,
                    "price_num": price_num,
                    "price_display": format_amount(price_num, currency_sym, str(item.get("price") or "N/D")),
                    "delivery": (item.get("delivery") or "").strip(),
                    "link": offer_url,
                    "thumbnail": sanitize_url(item.get("thumbnail")),
                    "hits": hits,
                }
            )

        # Risultati organici: solo schede singole con prezzo strutturato e senza rate BNPL
        for org in (payload_web.get("organic_results") or []):
            title = (org.get("title") or "").strip()
            snippet = (org.get("snippet") or "").strip()
            org_link = sanitize_url(org.get("link"))
            if not title or not org_link:
                continue

            if is_installment_or_bnpl_price(f"{title} {snippet}"):
                continue

            rich_price = (
                org.get("rich_snippet", {})
                .get("top", {})
                .get("detected_extensions", {})
                .get("price")
            )
            price_num = parse_price(rich_price)
            if price_num is None or price_num <= 0:
                continue
            if min_price is not None and min_price > 0 and price_num < min_price:
                continue
            if max_price is not None and max_price > 0 and price_num > max_price:
                continue

            source_label = (org.get("source") or "").strip()
            if not source_label:
                m_dom = re.search(r"https?://(?:www\.)?([^/]+)", org_link)
                source_label = m_dom.group(1) if m_dom else "Web Store"

            if is_non_store_or_category_page(org_link, title, source_label):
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

            currency_sym = detect_currency_symbol(rich_price, gl)
            dedup_key = (title.lower(), source_label.lower(), round(price_num, 2))
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            candidates.append(
                {
                    "title": title,
                    "store": source_label,
                    "market_label": market_label,
                    "price_num": price_num,
                    "price_display": format_amount(price_num, currency_sym),
                    "delivery": "Scheda Prodotto",
                    "link": org_link,
                    "thumbnail": sanitize_url(org.get("thumbnail")),
                    "hits": hits,
                }
            )

    candidates.sort(key=lambda x: (x["price_num"], -x["hits"]))
    return candidates[:3]


# --- Interfaccia principale ---
st.title("🛒 Tech Price Finder — Top 3 Migliori Prezzi")
st.caption(
    "Individua le 3 offerte reali a prezzo pieno su store e-commerce."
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
        help="Scegli se cercare solo in Italia, in Europa (default) o nel Mondo.",
    )
    condition_choice = st.radio(
        "Condizione",
        options=["Nuovo", "Ricondizionato", "Usato", "Tutti"],
        index=0,
        help="Filtra tra prodotti nuovi, ricondizionati, usati oppure mostra tutte le condizioni.",
    )
    use_demo = st.checkbox(
        "Usa modalità Demo (senza API key)",
        value=not bool(secret_key),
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
        placeholder="es. MediaWorld, Amazon, Unieuro",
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

col_input, col_btn = st.columns([4, 1], vertical_alignment="bottom")
with col_input:
    device_query = st.text_input(
        "Quale device stai cercando?",
        placeholder="Es. Apple iPad mini, Apple iPhone 16 256GB, MacBook Air...",
        value="",
    )
with col_btn:
    search_clicked = st.button("Cerca Top 3", type="primary", use_container_width=True)

st.markdown("**Esempi rapidi:**")
ex1, ex2, ex3 = st.columns(3)
quick_query: Optional[str] = None
if ex1.button("Apple iPad mini", use_container_width=True):
    quick_query = "Apple iPad mini"
if ex2.button("Apple iPhone 16 256GB", use_container_width=True):
    quick_query = "Apple iPhone 16 256GB"
if ex3.button("iPad 11” nero", use_container_width=True):
    quick_query = "iPad 11” nero"

active_query = clean_query_text(quick_query or (device_query if (search_clicked or device_query.strip()) else ""))

if search_clicked or quick_query:
    if not active_query:
        st.warning("Scrivi prima il nome di un dispositivo nel campo di ricerca.")
    else:
        min_val = min_budget if min_budget > 0 else None
        max_val = max_budget if max_budget > 0 else None
        try:
            if use_demo or not secret_key:
                top_three = get_demo_offers(active_query, condition_choice)
                if min_val is not None:
                    top_three = [o for o in top_three if o["price_num"] >= min_val]
                if max_val is not None:
                    top_three = [o for o in top_three if o["price_num"] <= max_val]
                top_three = top_three[:3]
                if not use_demo and not secret_key:
                    st.info("Chiave SERPAPI_API_KEY non trovata nei Secrets: sto mostrando risultati Demo.")
            else:
                with st.spinner(
                    f"Sto cercando ({market_scope} • {condition_choice}) per '{active_query}'..."
                ):
                    top_three = search_top_three_offers(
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

            if not top_three:
                st.info(
                    "Nessuna offerta verificata trovata con questi filtri. Prova a cambiare 'Condizione', abbassare il 'Prezzo minimo' o deselezionare 'Filtro pertinenza sul modello'."
                )
            else:
                st.subheader(
                    f"Top {len(top_three)} offerte più basse ({market_scope} • {condition_choice}) per: {active_query}"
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
            st.error(f"Errore HTTP durante la ricerca: {http_err}")
        except Exception as exc:
            st.error(f"Si è verificato un errore durante la ricerca: {exc}")
