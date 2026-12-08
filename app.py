import json
import re
import time
from datetime import datetime
from urllib.parse import quote_plus

import pandas as pd
import streamlit as st
from google import genai
from google.genai import types
from tavily import TavilyClient


# ============================================================
# CONFIGURAZIONE
# ============================================================

st.set_page_config(
    page_title="CineRadar 5D — Netflix & Prime Video",
    layout="wide",
    page_icon="🎬",
)

PREFERRED_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
]

REQUEST_TIMEOUT_MS = 25000
MAX_MODEL_ATTEMPTS = 1
DAYS_WINDOW = 5


# ============================================================
# CLIENT API E SELEZIONE MODELLI
# ============================================================

@st.cache_resource
def init_clients(gemini_key: str, tavily_key: str):
    gemini_client = genai.Client(
        api_key=gemini_key,
        http_options=types.HttpOptions(
            timeout=REQUEST_TIMEOUT_MS,
        ),
    )
    tavily_client = TavilyClient(api_key=tavily_key)
    return gemini_client, tavily_client


def get_models_to_try() -> list[str]:
    configured = st.secrets.get("GEMINI_MODEL", "")
    ordered = []

    if configured:
        primary = configured.strip().replace("models/", "")
        if primary:
            ordered.append(primary)

    for preferred in PREFERRED_MODELS:
        if preferred not in ordered:
            ordered.append(preferred)

    return ordered


def build_imdb_search_url(title: str) -> str:
    clean_title = (title or "").strip()
    if not clean_title:
        return "https://www.imdb.com/"
    return f"https://www.imdb.com/find/?q={quote_plus(clean_title)}&s=tt"


def normalize_imdb_url(raw_url: str, title: str) -> str:
    url = (raw_url or "").strip()
    if url.startswith("https://www.imdb.com/") or url.startswith("http://www.imdb.com/") or url.startswith("https://m.imdb.com/"):
        return url
    return build_imdb_search_url(title)


# ============================================================
# GENERAZIONE GEMINI CON FALLBACK RAPIDO
# ============================================================

def generate_with_fallback(
    client: genai.Client,
    models: list[str],
    contents: str,
    config: types.GenerateContentConfig,
    status_box=None,
) -> tuple[str, str]:
    errors = []

    for model_name in models:
        for attempt in range(1, MAX_MODEL_ATTEMPTS + 1):
            if status_box:
                status_box.write(f"🤖 Modello `{model_name}`...")

            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )

                answer = response.text
                if not answer or not answer.strip():
                    raise RuntimeError("Risposta vuota da Gemini.")

                return answer.strip(), model_name

            except Exception as exc:
                message = str(exc)
                errors.append(f"{model_name}: {message}")
                if status_box:
                    status_box.warning(f"`{model_name}`: {message[:220]}")
                time.sleep(0.3)

    raise RuntimeError("Tutti i modelli hanno fallito.\n\n" + "\n\n".join(errors[-4:]))


def extract_json(text: str) -> dict:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("JSON non valido nella risposta.")
        data = json.loads(cleaned[start : end + 1])

    if not isinstance(data, dict):
        raise ValueError("Il report non è un oggetto JSON.")

    return data


# ============================================================
# INIZIALIZZAZIONE CHIAVI
# ============================================================

try:
    gemini_key = st.secrets["GEMINI_API_KEY"]
    tavily_key = st.secrets["TAVILY_API_KEY"]
    g_client, t_client = init_clients(gemini_key, tavily_key)
    models_to_try = get_models_to_try()
except Exception as exc:
    st.error(f"Errore di inizializzazione CineRadar: {exc}")
    st.stop()


# ============================================================
# STATO SESSIONE
# ============================================================

if "last_movies_result" not in st.session_state:
    st.session_state.last_movies_result = None


# ============================================================
# SIDEBAR
# ============================================================

st.sidebar.title("🎬 CineRadar Command")
st.sidebar.caption("Monitoraggio Nuovi Film — Ultimi 5 Giorni")
st.sidebar.info(f"Engine: {models_to_try[0]} + Tavily")

platforms_selected = st.sidebar.multiselect(
    "Piattaforme da scansionare",
    options=["Netflix", "Prime Video"],
    default=["Netflix", "Prime Video"],
)

extra_filter = st.sidebar.text_input(
    "Filtro opzionale (genere, paese, lingua...)",
    placeholder="Es: thriller, azione, italiano...",
)

if st.sidebar.button("🗑️ Reset Risultati"):
    st.session_state.last_movies_result = None
    st.rerun()


# ============================================================
# INTERFACCIA PRINCIPALE
# ============================================================

st.title("🎬 CineRadar — Nuovi Film (Ultimi 5 Giorni)")
st.caption("Scansione completa uscite Netflix & Prime Video con descrizione, trama e IMDb senza omissioni")

run_scan = st.button(
    "CERCA FILM NUOVI ULTIMI 5 GIORNI",
    type="primary",
    disabled=not bool(platforms_selected),
)


# ============================================================
# ESECUZIONE SCANSIONE
# ============================================================

if run_scan:
    t0 = time.perf_counter()
    today_str = datetime.now().strftime("%Y-%m-%d")
    current_month_year = datetime.now().strftime("%B %Y")
    all_sources = []
    seen_urls = set()
    used_model = "N/D"

    with st.status("⚡ Scansione uscite film ultimi 5 giorni...", expanded=True) as status:
        queries = []
        if "Netflix" in platforms_selected:
            queries.append(("Netflix", f"nuovi film usciti Netflix Italia {current_month_year} {extra_filter}".strip()))
            queries.append(("Netflix", f"Netflix Italia uscite film settimana {today_str} {extra_filter}".strip()))
        if "Prime Video" in platforms_selected:
            queries.append(("Prime Video", f"nuovi film usciti Prime Video Italia {current_month_year} {extra_filter}".strip()))
            queries.append(("Prime Video", f"Amazon Prime Video Italia uscite film settimana {today_str} {extra_filter}".strip()))

        for platform_tag, q in queries:
            try:
                res = t_client.search(
                    query=q,
                    topic="news",
                    days=DAYS_WINDOW,
                    max_results=8,
                    search_depth="basic",
                    exclude_domains=["youtube.com", "youtu.be"],
                )
                results = res.get("results") or []

                if len(results) < 3:
                    res_web = t_client.search(
                        query=q,
                        topic="general",
                        days=DAYS_WINDOW,
                        max_results=8,
                        search_depth="basic",
                        exclude_domains=["youtube.com", "youtu.be"],
                    )
                    results.extend(res_web.get("results") or [])

                for item in results:
                    url = item.get("url") or ""
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        item["platform_hint"] = platform_tag
                        all_sources.append(item)
            except Exception as exc:
                st.warning(f"Ricerca parziale ({platform_tag}): {exc}")

        all_sources.sort(key=lambda x: x.get("published_date") or "", reverse=True)
        all_sources = all_sources[:16]
        st.write(f"📰 Fonti raccolte: {len(all_sources)} ({time.perf_counter() - t0:.1f}s)")

        context_parts = []
        for idx, item in enumerate(all_sources):
            title = item.get("title") or "Fonte senza titolo"
            pub_date = item.get("published_date") or "Data N/D"
            hint = item.get("platform_hint") or ""
            url = item.get("url") or ""
            content = (item.get("content") or "")[:1100]
            context_parts.append(
                f"[{idx + 1} | {hint} | {pub_date}] {title}\nURL: {url}\n{content}\n"
            )

        context_text = "".join(context_parts)[:16500]
        if not context_text:
            context_text = "Nessuna fonte recuperata. Segnala chiaramente l'assenza di risultati senza inventare titoli."

        system_instruction = f"""
Sei un catalogatore cinematografico esperto delle piattaforme streaming in Italia.
Data odierna: {today_str}.
Analizza TUTTE le fonti fornite ed estrai OGNI singolo FILM (escludi serie TV, docuserie, show o episodi singoli, a meno che non siano film/documentari autoconclusivi) uscito negli ultimi 5 giorni su {', '.join(platforms_selected)} in Italia.

REGOLE RIGIDE:
1. NON omettere nessun film presente nelle fonti per le piattaforme selezionate.
2. Non inventare film, date, voti IMDb o URL IMDb non presenti nelle fonti.
   - Se nelle fonti compare un punteggio/voto IMDb esplicito, riportalo in "imdb_rating"; altrimenti scrivi "Non indicato nelle fonti".
   - Se nelle fonti compare un URL imdb.com esplicito per il film, riportalo in "imdb_url"; altrimenti lascia "".
3. Se un altro dettaglio non è nelle fonti, scrivi "Non specificato nelle fonti".
4. Scrivi in italiano chiaro e completo.
5. Restituisci SOLO JSON valido con questa struttura esatta:
{{
  "totale_film": 0,
  "nota_copertura": "Breve nota sulle fonti analizzate e sull'arco temporale coperto.",
  "film": [
    {{
      "titolo": "Titolo del film",
      "piattaforma": "Netflix oppure Prime Video",
      "data_uscita": "Data o giorno di uscita indicato nelle fonti",
      "genere": "Genere cinematografico",
      "imdb_rating": "Voto IMDb se presente nelle fonti oppure 'Non indicato nelle fonti'",
      "imdb_url": "URL imdb.com se presente nelle fonti oppure ''",
      "descrizione": "Descrizione sintetica del film (cast/regia/taglio se presenti nelle fonti).",
      "trama": "Trama completa e dettagliata ricavata dalle fonti, senza omissioni.",
      "fonte_riferimento": "Titolo della fonte da cui è stato estratto"
    }}
  ]
}}
"""

        try:
            raw_content, used_model = generate_with_fallback(
                client=g_client,
                models=models_to_try,
                contents=(
                    f"Data odierna: {today_str}\n"
                    f"Finestra temporale: ultimi {DAYS_WINDOW} giorni\n"
                    f"Piattaforme richieste: {', '.join(platforms_selected)}\n"
                    f"Filtro extra: {extra_filter or 'Nessuno'}\n\n"
                    f"Fonti OSINT:\n{context_text}"
                ),
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=0.1,
                    max_output_tokens=4096,
                    response_mime_type="application/json",
                ),
                status_box=st,
            )
            parsed = extract_json(raw_content)
        except Exception as exc:
            status.update(label="Errore durante l'elaborazione IA", state="error")
            st.error(f"Elaborazione Gemini fallita: {exc}")
            st.stop()

        elapsed = time.perf_counter() - t0
        status.update(label=f"Catalogo aggiornato in {elapsed:.1f}s ({used_model})", state="complete")

    movies = parsed.get("film") or []
    for movie in movies:
        titolo = movie.get("titolo") or ""
        movie["imdb_url"] = normalize_imdb_url(movie.get("imdb_url") or "", titolo)
        if not (movie.get("imdb_rating") or "").strip():
            movie["imdb_rating"] = "Non indicato nelle fonti"

    st.session_state.last_movies_result = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "used_model": used_model,
        "nota_copertura": parsed.get("nota_copertura") or "",
        "movies": movies,
        "sources": all_sources,
    }


# ============================================================
# RENDER RISULTATI
# ============================================================

data = st.session_state.last_movies_result

if data:
    movies = data["movies"]
    sources = data["sources"]
    used_model = data["used_model"]

    netflix_count = sum(1 for m in movies if "netflix" in str(m.get("piattaforma", "")).lower())
    prime_count = sum(1 for m in movies if "prime" in str(m.get("piattaforma", "")).lower())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Totale Film Trovati", len(movies))
    c2.metric("Netflix", netflix_count)
    c3.metric("Prime Video", prime_count)
    c4.metric("Fonti Analizzate", len(sources))

    if data.get("nota_copertura"):
        st.info(data["nota_copertura"])

    tab_cards, tab_table, tab_sources = st.tabs(
        ["🎞️ Schede Film (IMDb + Descrizione + Trama)", "📋 Tabella Riepilogativa", "🔗 Fonti Verificate"]
    )

    with tab_cards:
        if not movies:
            st.warning("Nessun nuovo film individuato nelle fonti degli ultimi 5 giorni.")
        else:
            for idx, movie in enumerate(movies, start=1):
                titolo = movie.get("titolo") or f"Film #{idx}"
                piattaforma = movie.get("piattaforma") or "N/D"
                data_uscita = movie.get("data_uscita") or "Data N/D"
                genere = movie.get("genere") or "Genere N/D"
                imdb_rating = movie.get("imdb_rating") or "Non indicato nelle fonti"
                imdb_url = movie.get("imdb_url") or build_imdb_search_url(titolo)

                with st.expander(f"🎬 {idx}. {titolo} — [{piattaforma}] ({data_uscita})", expanded=True):
                    st.markdown(
                        f"**Piattaforma:** {piattaforma} | **Uscita:** {data_uscita} | "
                        f"**Genere:** {genere} | **IMDb:** {imdb_rating} | [Scheda / Ricerca IMDb]({imdb_url})"
                    )
                    st.markdown(f"**Descrizione:** {movie.get('descrizione') or 'Non disponibile'}")
                    st.markdown(f"**Trama:** {movie.get('trama') or 'Non disponibile'}")
                    if movie.get("fonte_riferimento"):
                        st.caption(f"Fonte: {movie.get('fonte_riferimento')}")

    with tab_table:
        if movies:
            df = pd.DataFrame(movies)
            cols = [
                c for c in [
                    "titolo",
                    "piattaforma",
                    "data_uscita",
                    "genere",
                    "imdb_rating",
                    "imdb_url",
                    "descrizione",
                    "trama",
                ] if c in df.columns
            ]
            st.dataframe(df[cols], use_container_width=True, hide_index=True)
        else:
            st.info("Nessun dato tabellare da mostrare.")

    with tab_sources:
        for src in sources:
            title = src.get("title") or "Fonte senza titolo"
            url = src.get("url") or ""
            pub_date = src.get("published_date") or "Data N/D"
            if url:
                st.markdown(f"📡 **[{title}]({url})**")
            else:
                st.markdown(f"📡 **{title}**")
            st.caption(f"Pubblicato: {pub_date}")
            st.divider()

    st.sidebar.markdown("---")
    st.sidebar.subheader("📥 Export")
    st.sidebar.download_button(
        label="SCARICA LISTA FILM (JSON)",
        data=json.dumps(data, indent=4, ensure_ascii=False),
        file_name=f"CineRadar_5gg_{datetime.now().strftime('%Y%m%d_%H%M')}.json",
        mime="application/json",
    )
