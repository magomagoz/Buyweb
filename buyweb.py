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
            font-size: 1.65rem;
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
        .direct-link-row {
            margin-top: 6px;
            font-size: 0.85rem;
            text-align: center;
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

EDITORIAL_DOMAINS: Set[str] = {
    "lesnumeriques.com", "hdblog.it", "tuttoandroid.net", "telefonino.net",
    "wired.it", "wired.com", "theverge.com", "cnet.com", "techradar.com",
    "tomshw.it", "hwupgrade.it", "gsmarena.com", "notebookcheck.net",
    "frandroid.com", "01net.com", "xatakamovil.com", "xataka.com",
    "chip.de", "computerbild.de", "netzwelt.de", "teltarif.de",
}

CARRIER_STORES: Set[str] = {
    "sparhandy", "logitel", "deinhandy", "preisboerse24", "gomibo",
    "handyflash", "modeo", "klarmobil", "congstar", "freenet",
}


def parse_price(raw_price: Any) -> Optional[float]:
    """Estrae un valore numerico float da stringhe come '€ 759,00', '$799.00' o '759.99 EUR'."""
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
    """Rileva il simbolo o la valuta dal prezzo grezzo o dal mercato."""
    text = str(raw_price or "")
    if "€" in text or "EUR" in text.upper():
        return "€"
    if "$" in text or "USD" in text.upper():
        return "$"
    if "£" in text or "GBP" in text.upper():
        return "£"
    return {"it": "€", "de": "€", "fr": "€", "es": "€", "uk": "£", "us": "$"}.get(gl, "€")


def format_amount(amount: Optional[float], symbol: str = "€", fallback_text: str = "N/D") -> str:
    """Formatta un importo numerico con il simbolo di valuta."""
    if amount is None:
        return fallback_text
    if symbol == "€":
        formatted = f"{amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"€ {formatted}"
    return f"{symbol}{amount:,.2f}"


def sanitize_url(raw_url: Any) -> str:
    """Verifica che l'URL sia un link http/https valido e pulito."""
    if not raw_url:
        return ""
    url = str(raw_url).strip()
    if not url.startswith(("http://", "https://")):
        return ""
    return url


def is_editorial_or_carrier_site(url: str, store_name: str, exclude_contracts: bool) -> bool:
    """Verifica se l'URL appartiene a un sito editoriale/comparatore o a un rivenditore di abbonamenti."""
    low_url = url.lower()
    low_store = store_name.lower()
    if any(dom in low_url or dom.split(".")[0] in low_store for dom in EDITORIAL_DOMAINS):
        return True
    if exclude_contracts and any(c in low_url or c in low_store for c in CARRIER_STORES):
        return True
    return False


def build_reliable_offer_link(item: Dict[str, Any], title: str, store_name: str, gl: str) -> str:
    """
    Restituisce un link sempre apribile su Safari/iPad:
    - se esiste un link diretto allo store (non google.com), lo usa;
    - altrimenti genera una ricerca mirata sul venditore + prodotto (più affidabile dei redirect Google Shopping).
    """
    direct_candidates = [
        sanitize_url(item.get("link")),
        sanitize_url(item.get("offers_link")),
        sanitize_url(item.get("product_link")),
    ]
    for url in direct_candidates:
        if not url:
            continue
        low = url.lower()
        # I link diretti agli e-commerce funzionano sempre; i redirect /shopping/product spesso bloccano o scadono
        if "google." not in low:
            return url

    # Fallback sempre funzionante su qualsiasi browser mobile/desktop
    domain = "google.it" if gl == "it" else "google.com"
    clean_store = re.sub(r"\.(it|de|fr|es|com|co\.uk)$", "", store_name, flags=re.IGNORECASE).strip()
    q = f"{title} {clean_store}".strip()
    return f"https://www.{domain}/search?q={quote_plus(q)}"


def tokenize_query(query: str) -> List[str]:
    """Estrae parole significative per verificare la pertinenza."""
    raw_tokens = re.findall(r"[a-z0-9àèéìòù\"”]+", query.lower())
    stopwords = {
        "con", "per", "da", "il", "lo", "la", "i", "gli", "le", "un", "una", "e", "o",
        "nero", "nera", "bianco", "bianca", "blu", "grigio", "argento", "titanium",
    }
    return [t for t in raw_tokens if len(t) >= 2 and t not in stopwords]


def classify_match_tier(title: str, query_tokens: List[str], strict_match: bool) -> Tuple[int, int]:
    """
    Restituisce (tier, hits):
      tier 1 = match esatto di tutti i token del modello richiesto
      tier 2 = variante attinente dello stesso device (senza brand concorrenti)
      tier 3 = corrispondenza parziale coerente (solo se strict_match è disattivato)
      tier 99 = escluso (brand concorrente o fuori tema)
    """
    t_lower = title.lower()
    if not query_tokens:
        return (1, 0)

    apple_family = {"apple", "iphone", "ipad", "macbook", "imac", "airpods", "watch"}
    if query_tokens and (query_tokens[0] in apple_family or "iphone" in query_tokens or "ipad" in query_tokens):
        conflicting_brands = KNOWN_TECH_BRANDS - apple_family
        if any(re.search(rf"\b{re.escape(b)}\b", t_lower) for b in conflicting_brands):
            return (99, 0)
    else:
        query_brands = {tok for tok in query_tokens if tok in KNOWN_TECH_BRANDS}
        if query_brands:
            other_brands = KNOWN_TECH_BRANDS - query_brands
            if any(re.search(rf"\b{re.escape(b)}\b", t_lower) for b in other_brands):
                return (99, 0)

    hits = sum(1 for tok in query_tokens if tok in t_lower)

    if hits == len(query_tokens):
        return (1, hits)

    core_tokens = [
        tok for tok in query_tokens
        if tok not in {"128gb", "256gb", "512gb", "1tb", "pro", "max", "plus", "mini", "air"}
    ]
    core_hits = sum(1 for tok in core_tokens if tok in t_lower) if core_tokens else hits
    min_core_needed = max(1, len(core_tokens)) if len(core_tokens) <= 2 else max(2, len(core_tokens) - 1)

    if core_hits >= min_core_needed and hits >= max(1, len(query_tokens) - 1):
        return (2, hits)

    if not strict_match and hits >= 1:
        return (3, hits)

    return (99, hits)


def has_contract_or_subscription(text: str) -> bool:
    """Rileva offerte vincolate ad abbonamenti telefonici o rate operatore."""
    low = text.lower()
    contract_patterns = [
        r"\bvertrag\b",
        r"\bhandyvertrag\b",
        r"\btarif\b",
        r"\bmobilfunk\b",
        r"\bmit\s+(?:telekom|vodafone|o2|congstar|freenet|tim|windtre|fastweb|iliad)\b",
        r"\b(?:magentamobil|vodafone\s+smart|o2\s+mobile|red\s+xs|red\s+s|red\s+m)\b",
        r"\babbonamento\b",
        r"\bcontratto\b",
        r"\bforfait\b",
        r"\bavec\s+abonnement\b",
        r"\bcon\s+tarifa\b",
        r"/\s*(?:mese|monat|mois|mes|month)\b",
        r"\b\d+\s*gb\s*(?:daten|5g|lte)\b",
    ]
    return any(re.search(pat, low) for pat in contract_patterns)


def get_market_configs(market_scope: str) -> List[Tuple[str, str, str]]:
    """Restituisce le tuple (gl, hl, etichetta_mercato) per la scope selezionata."""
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


def get_site_queries(base_query: str, store_filter: str) -> List[str]:
    """Costruisce query mirate anche su store specifici."""
    q = base_query.strip()
    s = store_filter.strip()
    if not s:
        return [q]
    s_clean = re.sub(r"\s+", "", s.lower())
    site_map = {
        "mediaworld": "mediaworld.it",
        "amazon": "amazon.it",
        "unieuro": "unieuro.it",
        "euronics": "euronics.it",
        "trony": "trony.it",
        "apple": "apple.com/it",
    }
    domain = site_map.get(s_clean)
    if domain:
        return [f"{q} {s}", f"site:{domain} {q}"]
    return [f"{q} {s}"]


def get_demo_offers(query: str, market_scope: str) -> List[Dict[str, Any]]:
    """Dati dimostrativi per testare la UI senza API."""
    base_name = query.strip() or "Apple iPhone 16 256GB"
    if market_scope == "Italia":
        return [
            {
                "title": f"{base_name} Nero",
                "store": "Amazon.it",
                "market_label": "Italia",
                "price_num": 789.00,
                "price_display": "€ 789,00",
                "delivery": "Spedizione gratuita",
                "link": "https://www.amazon.it",
                "thumbnail": "",
                "tier": 1,
                "hits": 4,
            },
            {
                "title": f"{base_name} Nero",
                "store": "MediaWorld",
                "market_label": "Italia",
                "price_num": 809.00,
                "price_display": "€ 809,00",
                "delivery": "Ritiro o consegna",
                "link": "https://www.mediaworld.it",
                "thumbnail": "",
                "tier": 1,
                "hits": 4,
            },
            {
                "title": f"{base_name} Modello 128GB",
                "store": "Unieuro",
                "market_label": "Italia",
                "price_num": 729.00,
                "price_display": "€ 729,00",
                "delivery": "Disponibile online",
                "link": "https://www.unieuro.it",
                "thumbnail": "",
                "tier": 2,
                "hits": 3,
            },
        ]
    if market_scope == "Europa":
        return [
            {
                "title": f"{base_name} Nero",
                "store": "Amazon.de",
                "market_label": "Germania",
                "price_num": 759.00,
                "price_display": "€ 759,00",
                "delivery": "Spedizione UE",
                "link": "https://www.amazon.de",
                "thumbnail": "",
                "tier": 1,
                "hits": 4,
            },
            {
                "title": f"{base_name} Nero",
                "store": "Amazon.it",
                "market_label": "Italia",
                "price_num": 789.00,
                "price_display": "€ 789,00",
                "delivery": "Spedizione gratuita",
                "link": "https://www.amazon.it",
                "thumbnail": "",
                "tier": 1,
                "hits": 4,
            },
            {
                "title": f"{base_name} Variante 128GB",
                "store": "Fnac",
                "market_label": "Francia",
                "price_num": 719.00,
                "price_display": "€ 719,00",
                "delivery": "Consegna UE",
                "link": "https://www.fnac.com",
                "thumbnail": "",
                "tier": 2,
                "hits": 3,
            },
        ]
    return [
        {
            "title": f"{base_name} Unlocked",
            "store": "Best Buy",
            "market_label": "Stati Uniti",
            "price_num": 729.00,
            "price_display": "$729.00",
            "delivery": "US Store",
            "link": "https://www.bestbuy.com",
            "thumbnail": "",
            "tier": 1,
            "hits": 4,
        },
        {
            "title": f"{base_name} Nero",
            "store": "Amazon.de",
            "market_label": "Germania",
            "price_num": 759.00,
            "price_display": "€ 759,00",
            "delivery": "EU Store",
            "link": "https://www.amazon.de",
            "thumbnail": "",
            "tier": 1,
            "hits": 4,
        },
        {
            "title": f"{base_name} Nero",
            "store": "Amazon.it",
            "market_label": "Italia",
            "price_num": 789.00,
            "price_display": "€ 789,00",
            "delivery": "IT Store",
            "link": "https://www.amazon.it",
            "thumbnail": "",
            "tier": 1,
            "hits": 4,
        },
    ]


@st.cache_data(ttl=300, show_spinner=False)
def search_top_three_offers(
    query: str,
    api_key: str,
    market_scope: str = "Italia",
    store_filter: str = "",
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    exclude_accessories: bool = True,
    exclude_contracts: bool = True,
    strict_match: bool = True,
) -> List[Dict[str, Any]]:
    """Cerca offerte reali acquistabili (Google Shopping + schede prodotto Web con prezzo verificato)."""
    markets = get_market_configs(market_scope)
    search_queries = get_site_queries(query, store_filter)
    num_per_market = 35 if market_scope == "Italia" else 25

    tokens = tokenize_query(query)
    accessory_words = {
        "cover", "custodia", "case", "pellicola", "vetro", "supporto", "stand",
        "cavo", "caricatore", "alimentatore", "adattatore", "pennino", "pencil",
        "giocattolo", "bambini", "kids", "integratore", "zinco", "zinc", "compresse",
        "ricondizionato", "refurbished", "usato",
    }

    candidates: List[Dict[str, Any]] = []
    seen_keys: Set[Tuple[str, str, float]] = set()

    for gl, hl, market_label in markets:
        for q_str in search_queries:
            # 1) Google Shopping (fonti e-commerce reali)
            shop_params = {
                "engine": "google_shopping",
                "q": q_str,
                "api_key": api_key,
                "gl": gl,
                "hl": hl,
                "num": num_per_market,
            }
            resp_shop = requests.get("https://serpapi.com/search.json", params=shop_params, timeout=25)
            resp_shop.raise_for_status()
            payload_shop = resp_shop.json()
            if "error" in payload_shop:
                raise RuntimeError(payload_shop["error"])

            for item in (payload_shop.get("shopping_results") or []):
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

                offer_url = build_reliable_offer_link(item, title, store_name, gl)
                if is_editorial_or_carrier_site(offer_url, store_name, exclude_contracts):
                    continue

                t_lower = title.lower()
                if exclude_accessories and any(w in t_lower for w in accessory_words):
                    continue
                if exclude_contracts and has_contract_or_subscription(f"{title} {store_name}"):
                    continue

                tier, hits = classify_match_tier(title, tokens, strict_match=strict_match)
                if tier == 99:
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
                        "price_display": format_amount(
                            price_num,
                            currency_sym,
                            str(item.get("price") or "N/D"),
                        ),
                        "delivery": (item.get("delivery") or "").strip(),
                        "link": offer_url,
                        "thumbnail": sanitize_url(item.get("thumbnail")),
                        "tier": tier,
                        "hits": hits,
                    }
                )

            # 2) Risultati Web Google: solo pagine e-commerce con rich_snippet price strutturato
            web_params = {
                "engine": "google",
                "q": q_str,
                "api_key": api_key,
                "gl": gl,
                "hl": hl,
                "num": 15,
            }
            resp_web = requests.get("https://serpapi.com/search.json", params=web_params, timeout=25)
            resp_web.raise_for_status()
            payload_web = resp_web.json()
            if "error" in payload_web:
                raise RuntimeError(payload_web["error"])

            for org in (payload_web.get("organic_results") or []):
                title = (org.get("title") or "").strip()
                snippet = (org.get("snippet") or "").strip()
                org_link = sanitize_url(org.get("link"))
                if not title or not org_link:
                    continue

                # Usa SOLO il prezzo strutturato rich_snippet per evitare prezzi errati pescati dal testo di articoli/blog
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

                if is_editorial_or_carrier_site(org_link, source_label, exclude_contracts):
                    continue

                if store_filter.strip():
                    sf_low = store_filter.strip().lower()
                    if sf_low not in source_label.lower() and sf_low not in org_link.lower():
                        continue

                combined_text = f"{title} {snippet}".lower()
                if exclude_accessories and any(w in combined_text for w in accessory_words):
                    continue
                if exclude_contracts and has_contract_or_subscription(f"{title} {snippet} {source_label}"):
                    continue

                tier, hits = classify_match_tier(title, tokens, strict_match=strict_match)
                if tier == 99:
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
                        "delivery": "Scheda E-commerce",
                        "link": org_link,
                        "thumbnail": sanitize_url(org.get("thumbnail")),
                        "tier": tier,
                        "hits": hits,
                    }
                )

    selected: List[Dict[str, Any]] = []
    for target_tier in (1, 2, 3):
        tier_items = [c for c in candidates if c["tier"] == target_tier]
        tier_items.sort(key=lambda x: (-x["hits"], x["price_num"]))
        if len(tier_items) >= 3 - len(selected):
            tier_items.sort(key=lambda x: x["price_num"])
        for item in tier_items:
            if len(selected) >= 3:
                break
            selected.append(item)
        if len(selected) >= 3:
            break

    return selected[:3]


# --- Interfaccia principale ---
st.title("🛒 Tech Price Finder — Top 3 Migliori Prezzi")
st.caption(
    "Individua le 3 offerte reali più competitive su store verificati, dando priorità al modello esatto."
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
        index=0,
        help="Scegli se cercare solo in Italia, nei principali mercati europei o a livello globale.",
    )
    use_demo = st.checkbox(
        "Usa modalità Demo (senza API key)",
        value=not bool(secret_key),
    )
    strict_relevance = st.checkbox(
        "Priorità modello esatto e varianti attinenti",
        value=True,
        help="Mostra prima il modello esatto, poi varianti attinenti; esclude altri brand/modelli.",
    )
    no_accessories = st.checkbox(
        "Escludi accessori, ricondizionati e oggetti fuori tema",
        value=True,
    )
    no_contracts = st.checkbox(
        "Escludi offerte con contratto / abbonamento",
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
        placeholder="Es. Apple iPhone 16 256GB, iPad 11” nero, MacBook Air...",
        value="",
    )
with col_btn:
    search_clicked = st.button("Cerca Top 3", type="primary", use_container_width=True)

st.markdown("**Esempi rapidi:**")
ex1, ex2, ex3 = st.columns(3)
quick_query: Optional[str] = None
if ex1.button("Apple iPhone 16 256GB", use_container_width=True):
    quick_query = "Apple iPhone 16 256GB"
if ex2.button("iPad 11” nero", use_container_width=True):
    quick_query = "iPad 11” nero"
if ex3.button("iPhone 16 Pro 256GB", use_container_width=True):
    quick_query = "iPhone 16 Pro 256GB"

active_query = quick_query or (device_query.strip() if (search_clicked or device_query.strip()) else "")

if search_clicked or quick_query:
    if not active_query:
        st.warning("Scrivi prima il nome di un dispositivo nel campo di ricerca.")
    else:
        min_val = min_budget if min_budget > 0 else None
        max_val = max_budget if max_budget > 0 else None
        try:
            if use_demo or not secret_key:
                top_three = get_demo_offers(active_query, market_scope)
                if min_val is not None:
                    top_three = [o for o in top_three if o["price_num"] >= min_val]
                if max_val is not None:
                    top_three = [o for o in top_three if o["price_num"] <= max_val]
                top_three = top_three[:3]
                if not use_demo and not secret_key:
                    st.info("Chiave SERPAPI_API_KEY non trovata nei Secrets: sto mostrando risultati Demo.")
            else:
                with st.spinner(f"Sto cercando su {market_scope} le migliori offerte per '{active_query}'..."):
                    top_three = search_top_three_offers(
                        query=active_query,
                        api_key=secret_key,
                        market_scope=market_scope,
                        store_filter=store_hint,
                        min_price=min_val,
                        max_price=max_val,
                        exclude_accessories=no_accessories,
                        exclude_contracts=no_contracts,
                        strict_match=strict_relevance,
                    )

            if not top_three:
                st.info(
                    "Nessuna offerta diretta trovata con questi filtri. Prova a modificare il sito, il prezzo minimo o il nome del modello."
                )
            else:
                st.subheader(f"Top {len(top_three)} risultati ({market_scope}) per: {active_query}")
                cols = st.columns(len(top_three))

                for idx, (col, offer) in enumerate(zip(cols, top_three), start=1):
                    with col:
                        with st.container():
                            st.markdown('<div class="offer-card">', unsafe_allow_html=True)
                            st.markdown('<div class="offer-top">', unsafe_allow_html=True)
                            tier_label = "Esatto" if offer.get("tier") == 1 else "Attinente"
                            st.markdown(
                                f'<span class="store-badge">#{idx} • {offer["store"]} • {offer["market_label"]} • {tier_label}</span>',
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
                            st.markdown(
                                f'<div class="direct-link-row"><a href="{offer_url}" target="_blank" rel="noopener noreferrer">Apri link diretto</a></div>',
                                unsafe_allow_html=True,
                            )

        except requests.HTTPError as http_err:
            st.error(f"Errore HTTP durante la ricerca: {http_err}")
        except Exception as exc:
            st.error(f"Si è verificato un errore durante la ricerca: {exc}")
