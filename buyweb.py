import re
from typing import Any, Dict, List, Optional
import requests
import streamlit as st

st.set_page_config(
    page_title="Tech Price Finder — Top 3 Offerte",
    page_icon="🛒",
    layout="wide",
)

# Stile pulito per carte prodotto e badge prezzo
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
    """Estrae un valore numerico float da stringhe come '€ 589,00' o '589.99 EUR'."""
    if raw_price is None:
        return None
    if isinstance(raw_price, (int, float)):
        return float(raw_price)

    cleaned = str(raw_price).replace("\u20ac", "").replace("EUR", "").strip()
    # Gestisce sia formato italiano (1.299,99) che anglosassone (1,299.99 / 589.99)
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
    """Formatta un importo in stile europeo (€ 589,00)."""
    if amount is None:
        return fallback_text
    formatted = f"{amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"€ {formatted}"


def get_demo_offers(query: str) -> List[Dict[str, Any]]:
    """Dati dimostrativi per testare subito la UI senza chiave API."""
    base_name = query.strip() or "iPad 11” nero"
    return [
        {
            "title": f"{base_name} - 128GB Wi-Fi (Garanzia Italia)",
            "store": "Amazon.it",
            "price_num": 579.00,
            "price_display": "€ 579,00",
            "delivery": "Spedizione gratuita",
            "link": "https://www.amazon.it",
            "thumbnail": "",
        },
        {
            "title": f"Apple {base_name} 128GB Wi-Fi",
            "store": "MediaWorld",
            "price_num": 599.00,
            "price_display": "€ 599,00",
            "delivery": "Ritiro in negozio o consegna",
            "link": "https://www.mediaworld.it",
            "thumbnail": "",
        },
        {
            "title": f"{base_name} 128GB Wi-Fi - Colore Nero / Space Gray",
            "store": "Unieuro",
            "price_num": 609.00,
            "price_display": "€ 609,00",
            "delivery": "Disponibile online",
            "link": "https://www.unieuro.it",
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
    max_price: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """Cerca tramite SerpApi (Google Shopping) e restituisce i migliori 3 prezzi."""
    effective_query = query.strip()
    if store_filter.strip():
        effective_query = f"{effective_query} {store_filter.strip()}"

    params = {
        "engine": "google_shopping",
        "q": effective_query,
        "api_key": api_key,
        "gl": gl,
        "hl": hl,
    }

    response = requests.get("https://serpapi.com/search.json", params=params, timeout=25)
    response.raise_for_status()
    payload = response.json()

    if "error" in payload:
        raise RuntimeError(payload["error"])

    raw_items = payload.get("shopping_results") or []
    normalized: List[Dict[str, Any]] = []

    for item in raw_items:
        price_num = parse_price(item.get("extracted_price") or item.get("price"))
        if price_num is None or price_num <= 0:
            continue
        if max_price is not None and max_price > 0 and price_num > max_price:
            continue

        store_name = (
            item.get("source")
            or item.get("seller")
            or "Store online"
        ).strip()

        if store_filter.strip() and store_filter.strip().lower() not in store_name.lower():
            # Se l'utente ha indicato uno store specifico, privilegia quelli coerenti
            pass

        normalized.append(
            {
                "title": (item.get("title") or effective_query).strip(),
                "store": store_name,
                "price_num": price_num,
                "price_display": format_eur(price_num, str(item.get("price") or "N/D")),
                "delivery": (item.get("delivery") or "").strip(),
                "link": (item.get("link") or item.get("product_link") or "").strip(),
                "thumbnail": (item.get("thumbnail") or "").strip(),
            }
        )

    # Ordina dal prezzo più basso al più alto e prende i primi 3
    normalized.sort(key=lambda x: x["price_num"])
    return normalized[:3]


# --- Interfaccia principale ---
st.title("🛒 Tech Price Finder — Top 3 Migliori Prezzi")
st.caption(
    "Inserisci qualsiasi dispositivo elettronico per individuare le 3 offerte più competitive sul web con il prezzo in evidenza."
)

# Recupero chiave da secrets o sidebar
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
        help="Puoi salvarla in .streamlit/secrets.toml o nei Secrets di Streamlit Cloud come SERPAPI_API_KEY.",
    )
    use_demo = st.checkbox(
        "Usa modalità Demo (senza API key)",
        value=not bool(api_key_input),
        help="Mostra 3 risultati di esempio per testare l'interfaccia.",
    )
    store_hint = st.text_input(
        "Filtra o privilegia un sito (opzionale)",
        placeholder="es. Amazon, MediaWorld, Unieuro",
    )
    budget_cap = st.number_input(
        "Budget massimo (€, 0 = nessun limite)",
        min_value=0.0,
        step=50.0,
        value=0.0,
    )
    country_code = st.selectbox("Paese / Mercato", options=["it", "de", "fr", "es", "uk", "us"], index=0)

col_input, col_btn = st.columns([4, 1], vertical_alignment="bottom")
with col_input:
    device_query = st.text_input(
        "Quale device stai cercando?",
        placeholder="Es. iPad 11” nero, MacBook Air M4 16GB, Sony WH-1000XM5...",
        value="",
    )
with col_btn:
    search_clicked = st.button("Cerca Top 3", type="primary", use_container_width=True)

# Ricerca rapida di esempio
st.markdown("**Esempi rapidi:**")
ex1, ex2, ex3 = st.columns(3)
quick_query: Optional[str] = None
if ex1.button("iPad 11” nero", use_container_width=True):
    quick_query = "iPad 11” nero"
if ex2.button("iPhone 16 Pro 256GB", use_container_width=True):
    quick_query = "iPhone 16 Pro 256GB"
if ex3.button("Dyson V15 Detect", use_container_width=True):
    quick_query = "Dyson V15 Detect"

active_query = quick_query or (device_query.strip() if (search_clicked or device_query.strip()) else "")

if search_clicked or quick_query:
    if not active_query:
        st.warning("Scrivi prima il nome di un dispositivo nel campo di ricerca.")
    else:
        max_price_val = budget_cap if budget_cap > 0 else None
        try:
            if use_demo or not api_key_input.strip():
                top_three = get_demo_offers(active_query)
                if max_price_val is not None:
                    top_three = [o for o in top_three if o["price_num"] <= max_price_val][:3]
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
                        max_price=max_price_val,
                    )

            if not top_three:
                st.info("Nessuna offerta trovata con i filtri attuali. Prova a ampliare il termine di ricerca o alzare il budget.")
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
