import re
from typing import Any, Dict, List, Optional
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
        }
        .price-tag {
            font-size: 1.65rem;
            font-weight: 800;
            color: #00b894;
            margin: 8px 0 12px 0;
        }
        .store-badge {
            display: inline-block;
            font-size: 0.82rem;
            font-weight: 600;
            padding: 3px 10px;
            border-radius: 999px;
            background: rgba(0, 184, 148, 0.14);
            color: #00b894;
            margin-bottom: 8px;
        }
        .muted-meta {
            font-size: 0.85rem;
            opacity: 0.75;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def parse_price(raw_price: Any) -> Optional[float]:
    """Estrae un valore numerico float da stringhe come '€ 759,00' o '759.99 EUR'."""
    if raw_price is None:
        return None
    if isinstance(raw_price, (int, float)):
        return float(raw_price)

    cleaned = str(raw_price).replace("\u20ac", "").replace("EUR", "").strip()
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


def format_eur(amount: Optional[float], fallback_text: str = "N/D") -> str:
    """Formatta un importo in stile europeo (€ 759,00)."""
    if amount is None:
        return fallback_text
    formatted = f"{amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"€ {formatted}"


def tokenize_query(query: str) -> List[str]:
    """Estrae parole significative (minimo 2 caratteri) per verificare la pertinenza."""
    raw_tokens = re.findall(r"[a-z0-9àèéìòù\"”]+", query.lower())
    stopwords = {"con", "per", "da", "il", "lo", "la", "i", "gli", "le", "un", "una", "e", "o"}
    return [t for t in raw_tokens if len(t) >= 2 and t not in stopwords]


def relevance_score(title: str, query_tokens: List[str]) -> int:
    """Calcola quanti token della query compaiono nel titolo del prodotto."""
    t_lower = title.lower()
    return sum(1 for tok in query_tokens if tok in t_lower)


def get_demo_offers(query: str) -> List[Dict[str, Any]]:
    """Dati dimostrativi per testare la UI senza API."""
    base_name = query.strip() or "Apple iPad mini A20 Pro"
    return [
        {
            "title": f"{base_name} Wi-Fi 128GB",
            "store": "Amazon.it",
            "price_num": 739.00,
            "price_display": "€ 739,00",
            "delivery": "Spedizione gratuita",
            "link": "https://www.amazon.it",
            "thumbnail": "",
        },
        {
            "title": f"{base_name} Wi-Fi 128GB",
            "store": "Apple Store",
            "price_num": 759.00,
            "price_display": "€ 759,00",
            "delivery": "Spedizione gratuita",
            "link": "https://www.apple.com/it",
            "thumbnail": "",
        },
        {
            "title": f"{base_name} Wi-Fi 128GB",
            "store": "MediaWorld",
            "price_num": 759.00,
            "price_display": "€ 759,00",
            "delivery": "Ritiro o consegna",
            "link": "https://www.mediaworld.it",
            "thumbnail": "",
        },
    ]


@st.cache_data(ttl=900, show_spinner=False)
def search_top_three_offers(
    query: str,
    api_key: str,
    gl: str = "it",
    hl: str = "it",
    store_filter: str = "",
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    exclude_accessories: bool = True,
    strict_match: bool = True,
) -> List[Dict[str, Any]]:
    """Cerca tramite SerpApi (Google Shopping) filtrando i risultati davvero pertinenti."""
    effective_query = query.strip()
    if store_filter.strip():
        effective_query = f"{effective_query} {store_filter.strip()}"

    params = {
        "engine": "google_shopping",
        "q": effective_query,
        "api_key": api_key,
        "gl": gl,
        "hl": hl,
        "num": 40,
    }

    response = requests.get("https://serpapi.com/search.json", params=params, timeout=25)
    response.raise_for_status()
    payload = response.json()

    if "error" in payload:
        raise RuntimeError(payload["error"])

    raw_items = payload.get("shopping_results") or []
    tokens = tokenize_query(query)
    accessory_words = {
        "cover", "custodia", "case", "pellicola", "vetro", "supporto", "stand",
        "cavo", "caricatore", "alimentatore", "adattatore", "pennino", "pencil",
        "giocattolo", "bambini", "kids", "integratore", "zinco", "zinc", "compresse",
        "ricondizionato", "refurbished",
    }

    candidates: List[Dict[str, Any]] = []

    for item in raw_items:
        title = (item.get("title") or "").strip()
        if not title:
            continue

        price_num = parse_price(item.get("extracted_price") or item.get("price"))
        if price_num is None or price_num <= 0:
            continue
        if min_price is not None and min_price > 0 and price_num < min_price:
            continue
        if max_price is not None and max_price > 0 and price_num > max_price:
            continue

        store_name = (item.get("source") or item.get("seller") or "Store online").strip()
        if store_filter.strip() and store_filter.strip().lower() not in store_name.lower():
            continue

        t_lower = title.lower()
        if exclude_accessories and any(w in t_lower for w in accessory_words):
            continue

        score = relevance_score(title, tokens)
        if strict_match and tokens:
            # Richiede almeno la metà dei token significativi (minimo 2 se disponibili)
            required_hits = min(len(tokens), 2 if len(tokens) >= 2 else 1)
            if score < required_hits:
                continue

        candidates.append(
            {
                "title": title,
                "store": store_name,
                "price_num": price_num,
                "price_display": format_eur(price_num, str(item.get("price") or "N/D")),
                "delivery": (item.get("delivery") or "").strip(),
                "link": (item.get("link") or item.get("product_link") or "").strip(),
                "thumbnail": (item.get("thumbnail") or "").strip(),
                "score": score,
            }
        )

    # Ordina prima per pertinenza decrescente, poi per prezzo crescente
    candidates.sort(key=lambda x: (-x["score"], x["price_num"]))
    top_pool = candidates[:10]
    top_pool.sort(key=lambda x: x["price_num"])
    return top_pool[:3]


# --- Interfaccia principale ---
st.title("🛒 Tech Price Finder — Top 3 Migliori Prezzi")
st.caption(
    "Inserisci il device per individuare le 3 offerte reali più competitive, filtrando oggetti fuori tema o accessori."
)

secret_key = ""
try:
    secret_key = str(st.secrets.get("SERPAPI_API_KEY", "")).strip()
except Exception:
    secret_key = ""

with st.sidebar:
    st.header("Impostazioni ricerca")
    api_key_input = st.text_input(
        "SerpApi API Key",
        value=secret_key,
        type="password",
    )
    use_demo = st.checkbox(
        "Usa modalità Demo (senza API key)",
        value=not bool(api_key_input),
    )
    strict_relevance = st.checkbox(
        "Filtro pertinenza stretto sul modello",
        value=True,
        help="Esclude risultati che non corrispondono al nome del dispositivo.",
    )
    no_accessories = st.checkbox(
        "Escludi accessori, ricondizionati e oggetti fuori tema",
        value=True,
    )
    store_hint = st.text_input(
        "Filtra per sito specifico (opzionale)",
        placeholder="es. Amazon, MediaWorld, Unieuro",
    )
    min_budget = st.number_input(
        "Prezzo minimo (€, 0 = nessun limite)",
        min_value=0.0,
        step=50.0,
        value=100.0,
    )
    max_budget = st.number_input(
        "Prezzo massimo (€, 0 = nessun limite)",
        min_value=0.0,
        step=50.0,
        value=0.0,
    )
    country_code = st.selectbox("Paese / Mercato", options=["it", "de", "fr", "es", "uk", "us"], index=0)

col_input, col_btn = st.columns([4, 1], vertical_alignment="bottom")
with col_input:
    device_query = st.text_input(
        "Quale device stai cercando?",
        placeholder="Es. Apple iPad mini A20 Pro, iPad 11” nero, MacBook Air...",
        value="",
    )
with col_btn:
    search_clicked = st.button("Cerca Top 3", type="primary", use_container_width=True)

st.markdown("**Esempi rapidi:**")
ex1, ex2, ex3 = st.columns(3)
quick_query: Optional[str] = None
if ex1.button("Apple iPad mini A20 Pro", use_container_width=True):
    quick_query = "Apple iPad mini A20 Pro"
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
            if use_demo or not api_key_input.strip():
                top_three = get_demo_offers(active_query)
                if min_val is not None:
                    top_three = [o for o in top_three if o["price_num"] >= min_val]
                if max_val is not None:
                    top_three = [o for o in top_three if o["price_num"] <= max_val]
                top_three = top_three[:3]
                if not use_demo and not api_key_input.strip():
                    st.info("Nessuna SerpApi API Key inserita: sto mostrando risultati Demo.")
            else:
                with st.spinner(f"Sto cercando le migliori offerte per '{active_query}'..."):
                    top_three = search_top_three_offers(
                        query=active_query,
                        api_key=api_key_input.strip(),
                        gl=country_code,
                        hl=country_code if country_code in {"it", "de", "fr", "es"} else "en",
                        store_filter=store_hint,
                        min_price=min_val,
                        max_price=max_val,
                        exclude_accessories=no_accessories,
                        strict_match=strict_relevance,
                    )

            if not top_three:
                st.info(
                    "Nessun risultato coerente trovato con questi filtri. Prova ad allentare il 'Filtro pertinenza stretto' o ad abbassare il 'Prezzo minimo'."
                )
            else:
                st.subheader(f"Top {len(top_three)} risultati per: {active_query}")
                cols = st.columns(len(top_three))

                for idx, (col, offer) in enumerate(zip(cols, top_three), start=1):
                    with col:
                        st.markdown('<div class="offer-card">', unsafe_allow_html=True)
                        st.markdown(
                            f'<span class="store-badge">#{idx} • {offer["store"]}</span>',
                            unsafe_allow_html=True,
                        )
                        if offer.get("thumbnail"):
                            st.image(offer["thumbnail"], use_container_width=True)
                        st.markdown(f"**{offer['title']}**")
                        st.markdown(
                            f'<div class="price-tag">{offer["price_display"]}</div>',
                            unsafe_allow_html=True,
                        )
                        if offer.get("delivery"):
                            st.markdown(
                                f'<div class="muted-meta">🚚 {offer["delivery"]}</div>',
                                unsafe_allow_html=True,
                            )
                        if offer.get("link"):
                            st.link_button("Vai all'offerta", offer["link"], use_container_width=True)
                        st.markdown("</div>", unsafe_allow_html=True)

        except requests.HTTPError as http_err:
            st.error(f"Errore HTTP durante la ricerca: {http_err}")
        except Exception as exc:
            st.error(f"Si è verificato un errore durante la ricerca: {exc}")
