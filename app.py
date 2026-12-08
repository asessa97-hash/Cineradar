import html
import json
import re
import time
import urllib.request
from datetime import date, datetime, timedelta
from urllib.error import HTTPError
from urllib.parse import quote_plus, urlparse

import pandas as pd
import streamlit as st
from google import genai
from google.genai import types
from tavily import TavilyClient


# ============================================================
# CINERADAR 6.0 — STREAMING INTELLIGENCE (MULTI-PROVIDER)
# ============================================================

st.set_page_config(
    page_title="CineRadar 6.0 | Streaming Intelligence",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

GEMINI_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
]

GROQ_MODELS = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
]

XAI_MODELS = [
    "grok-3-mini",
    "grok-3",
]

PLATFORMS = ["Netflix", "Prime Video"]

ITALIAN_MONTHS = {
    "gennaio": 1, "febbraio": 2, "marzo": 3,
    "aprile": 4, "maggio": 5, "giugno": 6,
    "luglio": 7, "agosto": 8, "settembre": 9,
    "ottobre": 10, "novembre": 11, "dicembre": 12,
}


# ============================================================
# DESIGN SYSTEM
# ============================================================

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');

:root {
    --bg: #090c12;
    --panel: #111722;
    --panel2: #151e2b;
    --border: #253142;
    --red: #ef4056;
    --text: #edf2f8;
    --muted: #8c9aad;
}

html, body, [class*="css"] {
    font-family: 'Manrope', sans-serif;
}

.stApp {
    background:
        radial-gradient(ellipse at 85% 0%, #202c42 0%, transparent 35%),
        var(--bg);
    color: var(--text);
}

header[data-testid="stHeader"] {
    background: transparent;
}

.block-container {
    padding-top: 1.5rem;
    padding-bottom: 4rem;
    max-width: 1500px;
}

[data-testid="stSidebar"] {
    background: #0c111a;
    border-right: 1px solid var(--border);
}

[data-testid="stMetric"] {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px;
}

[data-testid="stMetricLabel"] {
    color: var(--muted);
}

[data-testid="stMetricValue"] {
    color: var(--text);
    font-weight: 800;
}

.stButton > button {
    border-radius: 9px;
    font-weight: 800;
    min-height: 43px;
    border: 1px solid var(--border);
}

.stButton > button[kind="primary"] {
    background: var(--red);
    border-color: var(--red);
    color: white;
}

.stButton > button[kind="primary"]:hover {
    background: #ff5268;
    border-color: #ff5268;
}

div[data-testid="stExpander"] {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
}

.stTabs [data-baseweb="tab"] {
    color: var(--muted);
    font-weight: 700;
}

.stTabs [aria-selected="true"] {
    color: var(--red) !important;
}

.cr-header {
    background: linear-gradient(110deg, #171e2b, #101722 65%, #301822);
    border: 1px solid #354153;
    border-radius: 18px;
    padding: 26px 30px;
    margin-bottom: 25px;
}

.cr-brand {
    font-size: 13px;
    letter-spacing: 5px;
    color: #ef4056;
    font-weight: 800;
}

.cr-title {
    font-size: clamp(30px, 5vw, 52px);
    line-height: 1.1;
    font-weight: 800;
    margin-top: 9px;
    color: white;
}

.cr-subtitle {
    color: #a9b5c5;
    margin-top: 9px;
    font-size: 13px;
}

.cr-card {
    background: linear-gradient(145deg, #151e2b, #101722);
    border: 1px solid #2a384b;
    border-radius: 13px;
    padding: 17px;
    margin-bottom: 12px;
}

.cr-tag {
    display: inline-block;
    padding: 5px 10px;
    border-radius: 5px;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 1px;
    margin-right: 6px;
}

.cr-netflix {
    background: #491820;
    color: #ff6575;
}

.cr-prime {
    background: #12354a;
    color: #65caff;
}

.cr-confirmed {
    background: #123b30;
    color: #56dfa9;
}

.cr-probable {
    background: #44351c;
    color: #f3c76e;
}

.cr-review {
    background: #34313c;
    color: #c3b9d8;
}

.cr-film-title {
    font-size: 21px;
    font-weight: 800;
    margin: 12px 0 8px;
    color: #fff;
}

.cr-meta {
    color: #9eacbd;
    font-size: 12px;
    line-height: 2;
}

.cr-description {
    color: #d3dbe6;
    font-size: 13px;
    line-height: 1.7;
}

.cr-footer {
    color: #718096;
    font-family: 'DM Mono', monospace;
    font-size: 10px;
    border-top: 1px solid #253142;
    padding-top: 15px;
    margin-top: 35px;
}

.cr-mono {
    font-family: 'DM Mono', monospace;
    color: #91a1b5;
    font-size: 11px;
}

a {
    color: #ff687b !important;
}
</style>
""", unsafe_allow_html=True)


# ============================================================
# CLIENT
# ============================================================

@st.cache_resource
def init_clients(gemini_key: str, tavily_key: str):
    gemini = (
        genai.Client(
            api_key=gemini_key,
            http_options=types.HttpOptions(timeout=60000),
        )
        if gemini_key
        else None
    )
    tavily = TavilyClient(api_key=tavily_key)
    return gemini, tavily


# ============================================================
# UTILITY
# ============================================================

def safe_text(value) -> str:
    return html.escape(str(value or ""))


def imdb_search(title: str) -> str:
    return "https://www.imdb.com/find/?q=" + quote_plus(title) + "&s=tt"


def valid_imdb_url(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
        if parsed.scheme not in {"http", "https"}:
            return False
        host = (parsed.netloc or "").lower()
        return host == "imdb.com" or host.endswith(".imdb.com")
    except Exception:
        return False


def parse_release_date(value):
    if not value:
        return None

    text = str(value).strip().lower()

    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        pass

    match = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", text)
    if match:
        try:
            return date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
        except ValueError:
            pass

    match = re.search(r"\b(\d{1,2})\s+([a-zàèéìòù]+)\s+(\d{4})\b", text)
    if match:
        month = ITALIAN_MONTHS.get(match.group(2))
        if month:
            try:
                return date(int(match.group(3)), month, int(match.group(1)))
            except ValueError:
                pass

    return None


def normalize_platform(value) -> str:
    text = str(value or "").lower()
    if "netflix" in text:
        return "Netflix"
    if "prime" in text or "amazon" in text:
        return "Prime Video"
    return ""


def extract_json(raw: str) -> dict:
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("JSON non valido nella risposta del modello.")
        data = json.loads(cleaned[start:end + 1])

    if not isinstance(data, dict):
        raise ValueError("Formato JSON non valido: atteso un oggetto.")

    return data


def build_sources_context(sources: list[dict], max_chars: int = 18000) -> str:
    chunks = []
    total = 0
    for src in sources:
        block = (
            f"SOURCE ID: {src['id']}\n"
            f"PIATTAFORMA RICERCATA: {src['platform_hint']}\n"
            f"TITOLO: {src['title']}\n"
            f"DATA PUBBLICAZIONE: {src['published_date']}\n"
            f"URL: {src['url']}\n"
            f"CONTENUTO:\n{(src['content'] or '')[:1800]}\n"
        )
        block_len = len(block) + 2
        if total + block_len > max_chars and chunks:
            break
        chunks.append(block)
        total += block_len
    return "\n\n".join(chunks)


# ============================================================
# TAVILY OSINT SEARCH
# ============================================================

def search_streaming(tavily, platforms, days, extra_filter, depth, max_results):
    extra = (extra_filter or "").strip()
    if extra.lower() == "tutti":
        extra = ""

    today = date.today()
    month_name = [
        k for k, v in ITALIAN_MONTHS.items() if v == today.month
    ][0]
    month_year = f"{month_name} {today.year}"

    queries = []

    for platform in platforms:
        if platform == "Netflix":
            queries.extend([
                (
                    platform,
                    f"film Netflix Italia uscite {month_year} catalogo novità {extra}".strip(),
                    "general",
                ),
                (
                    platform,
                    f"Netflix nuovi film aggiunti catalogo Italia questa settimana {extra}".strip(),
                    "news",
                ),
            ])
        if platform == "Prime Video":
            queries.extend([
                (
                    platform,
                    f"film Prime Video Italia uscite {month_year} catalogo novità {extra}".strip(),
                    "general",
                ),
                (
                    platform,
                    f"Amazon Prime Video nuovi film aggiunti catalogo Italia questa settimana {extra}".strip(),
                    "news",
                ),
            ])

    sources = []
    seen_urls = set()
    errors = []

    progress = st.progress(0)
    status = st.empty()

    for idx, (platform, query, topic) in enumerate(queries):
        status.caption(f"Ricerca {idx + 1}/{len(queries)} — {platform} — {topic}")
        try:
            kwargs = {
                "query": query,
                "topic": topic,
                "search_depth": depth,
                "max_results": max_results,
                "include_raw_content": "text",
                "include_answer": False,
                "exclude_domains": ["youtube.com", "youtu.be"],
            }
            if topic == "news":
                kwargs["days"] = max(days, 7)
            else:
                kwargs["country"] = "italy"

            response = tavily.search(**kwargs)
            for item in response.get("results", []):
                url = (item.get("url") or "").strip()
                if not url or url in seen_urls:
                    continue

                snippet = (item.get("content") or "").strip()
                raw = (item.get("raw_content") or "").strip()

                if not snippet and not raw:
                    continue

                combined_content = (
                    f"ESTRATTO MIRATO:\n{snippet}\n\nTESTO PAGINA:\n{raw}"
                    if raw
                    else snippet
                )

                seen_urls.add(url)
                sources.append({
                    "id": f"S{len(sources) + 1:03d}",
                    "platform_hint": platform,
                    "title": item.get("title", ""),
                    "url": url,
                    "published_date": item.get("published_date", ""),
                    "content": combined_content,
                    "score": item.get("score", 0),
                })
        except Exception as exc:
            errors.append(f"{platform} ({topic}): {str(exc)[:200]}")

        progress.progress((idx + 1) / len(queries))

    status.empty()
    progress.empty()

    sources.sort(key=lambda x: str(x.get("published_date") or ""), reverse=True)
    return sources, errors


# ============================================================
# MULTI-PROVIDER AI ANALYSIS (GEMINI + GROQ + XAI)
# ============================================================

def call_openai_compatible(
    base_url: str,
    api_key: str,
    model: str,
    system_instruction: str,
    prompt: str,
) -> dict:
    payload = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.1,
        "max_completion_tokens": 4096,
        "response_format": {"type": "json_object"},
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "CineRadar/6.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc

    content = body["choices"][0]["message"]["content"]
    if not content:
        raise ValueError("Risposta vuota dal provider.")
    return extract_json(content)


def analyze_sources(
    client,
    sources,
    platforms,
    days,
    extra_filter,
    model_override=None,
    groq_key="",
    xai_key="",
):
    today = date.today()
    start_date = today - timedelta(days=days)
    source_text = build_sources_context(sources, max_chars=18000)

    system_instruction = f"""
Sei un analista OSINT specializzato nei cataloghi streaming italiani.

DATA ODIERNA: {today.isoformat()}
INTERVALLO USCITE: dal {start_date.isoformat()} al {today.isoformat()}
PIATTAFORME: {", ".join(platforms)}
FILTRO: {extra_filter or "Nessuno"}

OBIETTIVO:
Individuare tutti i FILM effettivamente resi disponibili in Italia sulle piattaforme richieste nell'intervallo indicato.

ESCLUDI:
- Serie TV, stagioni, episodi, reality, show, trailer, annunci di uscite future oltre {today.isoformat()}.

REGOLE:
1. Titolo, piattaforma e data di uscita devono provenire dalle fonti fornite. Collega ogni film agli ID fonte pertinenti (es. ["S001"]).
2. Non confondere data dell'articolo, uscita cinema o uscita estera con disponibilità streaming in Italia.
3. Per genere, regista, cast, voto IMDb, descrizione e trama: usa prima i dettagli presenti nelle fonti; se l'articolo cita solo il titolo del film senza dettagli, completa pure questi campi usando la tua conoscenza verificata del film.
4. Se l'URL IMDb non compare esplicitamente nelle fonti, lascia imdb_url come stringa vuota "".
5. Se un film è chiaramente citato tra le novità del periodo ma manca il giorno esatto, riportalo comunque con confidence "Probabile" o "Da verificare".

Restituisci SOLO JSON valido con questa struttura:
{{
  "coverage": "Descrizione della copertura della ricerca",
  "movies": [
    {{
      "title": "Titolo",
      "platform": "Netflix oppure Prime Video",
      "release_date": "Data leggibile",
      "release_date_iso": "AAAA-MM-GG oppure stringa vuota",
      "release_type": "Streaming Italia / altro / non specificato",
      "genre": "Genere",
      "director": "Regista",
      "cast": "Cast",
      "imdb_rating": "Voto oppure Non indicato",
      "imdb_url": "",
      "description": "Descrizione sintetica del film",
      "plot": "Trama completa del film",
      "date_evidence": "Passaggio che dimostra la data",
      "availability_evidence": "Passaggio che dimostra la disponibilità in Italia",
      "availability_confirmed": false,
      "source_ids": ["S001"],
      "confidence": "Verificato / Probabile / Da verificare"
    }}
  ]
}}
"""

    prompt = f"FONTI OSINT RACCOLTE:\n\n{source_text}\n\nEsegui l'analisi completa e restituisci solo il JSON."

    candidates = []
    if model_override:
        candidates = [model_override]
    else:
        if client:
            candidates.extend([f"gemini:{m}" for m in GEMINI_MODELS])
        if groq_key:
            candidates.extend([f"groq:{m}" for m in GROQ_MODELS])
        if xai_key:
            candidates.extend([f"xai:{m}" for m in XAI_MODELS])

    errors = []

    for entry in candidates:
        provider, model_name = entry.split(":", 1)
        max_attempts = 2 if provider == "gemini" else 1

        for attempt in range(max_attempts):
            try:
                if provider == "gemini":
                    response = client.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=system_instruction,
                            temperature=0.1,
                            max_output_tokens=16384,
                            response_mime_type="application/json",
                        ),
                    )
                    if not response.text:
                        raise ValueError("Risposta Gemini vuota.")
                    return extract_json(response.text), entry

                elif provider == "groq":
                    data = call_openai_compatible(
                        "https://api.groq.com/openai/v1",
                        groq_key,
                        model_name,
                        system_instruction,
                        prompt,
                    )
                    return data, entry

                elif provider == "xai":
                    data = call_openai_compatible(
                        "https://api.x.ai/v1",
                        xai_key,
                        model_name,
                        system_instruction,
                        prompt,
                    )
                    return data, entry

            except Exception as exc:
                msg = str(exc)[:300]
                errors.append(f"{entry} (t{attempt + 1}): {msg}")
                if (
                    provider == "gemini"
                    and attempt + 1 < max_attempts
                    and ("503" in msg or "UNAVAILABLE" in msg or "429" in msg)
                ):
                    time.sleep(2.5)
                else:
                    break

    raise RuntimeError("Tutti i modelli hanno fallito:\n" + "\n".join(errors))


# ============================================================
# VALIDAZIONE RISULTATI
# ============================================================

def validate_movies(raw_movies, sources, days):
    today = date.today()
    first_day = today - timedelta(days=days)
    valid_source_ids = {s["id"] for s in sources}

    valid = []
    seen = set()
    excluded = 0

    for movie in raw_movies or []:
        title = str(movie.get("title") or "").strip()
        if not title:
            continue

        platform = normalize_platform(movie.get("platform"))
        if not platform:
            continue

        dedup_key = (re.sub(r"\W+", "", title.lower()), platform.lower())
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        release_iso = str(movie.get("release_date_iso") or "").strip()
        release_readable = str(movie.get("release_date") or "").strip()
        release = parse_release_date(release_iso) or parse_release_date(release_readable)

        if release and (release < first_day or release > today):
            excluded += 1
            continue

        raw_ids = movie.get("source_ids") or []
        if isinstance(raw_ids, str):
            raw_ids = [raw_ids]
        ids = [sid for sid in raw_ids if sid in valid_source_ids]

        date_evidence = str(movie.get("date_evidence") or "").strip()
        availability_evidence = str(movie.get("availability_evidence") or "").strip()
        availability_confirmed = movie.get("availability_confirmed") is True

        if release is not None and ids and date_evidence and availability_evidence and availability_confirmed:
            status = "Verificato"
        elif ids and (release or date_evidence):
            status = "Probabile"
        else:
            status = "Da verificare"

        imdb_url = str(movie.get("imdb_url") or "").strip()
        if not valid_imdb_url(imdb_url):
            imdb_url = ""

        valid.append({
            "title": title,
            "platform": platform,
            "release_date": release_readable or (release.isoformat() if release else "Non specificata"),
            "release_date_iso": release.isoformat() if release else "",
            "status": status,
            "genre": movie.get("genre") or "Non specificato",
            "director": movie.get("director") or "Non specificato",
            "cast": movie.get("cast") or "Non specificato",
            "imdb_rating": movie.get("imdb_rating") or "Non indicato",
            "imdb_url": imdb_url,
            "description": movie.get("description") or "",
            "plot": movie.get("plot") or "",
            "date_evidence": date_evidence,
            "availability_evidence": availability_evidence,
            "source_ids": ids,
        })

    order = {"Verificato": 0, "Probabile": 1, "Da verificare": 2}
    valid.sort(key=lambda x: (order.get(x["status"], 3), x["title"].lower()))
    return valid, excluded


# ============================================================
# UI COMPONENTS
# ============================================================

def render_movie(movie, sources, index):
    platform_class = "cr-netflix" if movie["platform"] == "Netflix" else "cr-prime"
    status_class = {
        "Verificato": "cr-confirmed",
        "Probabile": "cr-probable",
        "Da verificare": "cr-review",
    }.get(movie["status"], "cr-review")

    imdb_link = movie["imdb_url"] if movie["imdb_url"] else imdb_search(movie["title"])
    imdb_label = "Scheda IMDb" if movie["imdb_url"] else "Cerca su IMDb"

    st.markdown(
        f"""
        <div class="cr-card">
            <span class="cr-tag {platform_class}">{safe_text(movie['platform'].upper())}</span>
            <span class="cr-tag {status_class}">{safe_text(movie['status'].upper())}</span>
            <div class="cr-film-title">{index:02d} / {safe_text(movie['title'])}</div>
            <div class="cr-meta">
                USCITA: {safe_text(movie['release_date'])}
                &nbsp; | &nbsp;
                GENERE: {safe_text(movie['genre'])}
                &nbsp; | &nbsp;
                IMDb: {safe_text(movie['imdb_rating'])}
            </div>
            <div class="cr-description">{safe_text(movie['description'])}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.expander("DETTAGLI, TRAMA E PROVE"):
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Regia**")
            st.write(movie["director"])
        with c2:
            st.markdown("**Cast**")
            st.write(movie["cast"])

        st.markdown("**Trama**")
        st.write(movie["plot"] or "Non disponibile nelle fonti.")

        st.markdown("**Evidenza della data**")
        st.write(movie["date_evidence"] or "Non disponibile.")

        st.markdown("**Evidenza della disponibilità italiana**")
        st.write(movie["availability_evidence"] or "Non disponibile.")

        st.markdown(f"[{imdb_label}]({imdb_link})")

        ids = set(movie.get("source_ids") or [])
        movie_sources = [s for s in sources if s["id"] in ids]
        st.markdown("**Fonti associate**")
        if movie_sources:
            for src in movie_sources:
                st.markdown(f"- [{src['id']} — {safe_text(src['title'])}]({src['url']})")
        else:
            st.warning("Nessuna fonte associata al film.")


# ============================================================
# INIT & SIDEBAR
# ============================================================

if "scan_data" not in st.session_state:
    st.session_state.scan_data = None

gemini_key = st.secrets.get("GEMINI_API_KEY", "").strip()
tavily_key = st.secrets.get("TAVILY_API_KEY", "").strip()
groq_key = st.secrets.get("GROQ_API_KEY", "").strip()
xai_key = st.secrets.get("XAI_API_KEY", "").strip()

if not tavily_key or not (gemini_key or groq_key or xai_key):
    st.error(
        "Configura TAVILY_API_KEY e almeno una chiave tra "
        "GEMINI_API_KEY, GROQ_API_KEY o XAI_API_KEY nei Secrets."
    )
    st.stop()

try:
    gemini_client, tavily_client = init_clients(gemini_key, tavily_key)
except Exception as exc:
    st.error(f"Errore inizializzazione client API: {exc}")
    st.stop()

available_models = []
if gemini_key:
    available_models.extend([f"gemini:{m}" for m in GEMINI_MODELS])
if groq_key:
    available_models.extend([f"groq:{m}" for m in GROQ_MODELS])
if xai_key:
    available_models.extend([f"xai:{m}" for m in XAI_MODELS])

st.sidebar.markdown("## CINERADAR")
st.sidebar.caption("STREAMING INTELLIGENCE / 6.0")
st.sidebar.divider()

selected_platforms = st.sidebar.multiselect("PIATTAFORME", PLATFORMS, default=PLATFORMS)
days_window = st.sidebar.slider("FINESTRA TEMPORALE", min_value=1, max_value=14, value=5)
extra_filter = st.sidebar.text_input("FILTRO TEMATICO", placeholder="Thriller, azione, horror...")
search_depth = st.sidebar.selectbox("PROFONDITÀ RICERCA", ["basic", "advanced"], index=1)
max_results = st.sidebar.slider("RISULTATI PER RICERCA", min_value=5, max_value=20, value=12)
model_override = st.sidebar.selectbox("MODELLO AI", ["Automatico"] + available_models)

st.sidebar.divider()
scan_button = st.sidebar.button(
    "AVVIA SCANSIONE",
    type="primary",
    use_container_width=True,
    disabled=not selected_platforms,
)

if st.sidebar.button("RESET ARCHIVIO", use_container_width=True):
    st.session_state.scan_data = None
    st.rerun()


# ============================================================
# MAIN HEADER & EXECUTION
# ============================================================

st.markdown("""
<div class="cr-header">
    <div class="cr-brand">CINERADAR / INTELLIGENCE UNIT</div>
    <div class="cr-title">STREAMING RADAR<span style="color:#ef4056">.</span></div>
    <div class="cr-subtitle">
        MONITORAGGIO USCITE CINEMATOGRAFICHE ITALIA
        &nbsp; / &nbsp; NETFLIX + PRIME VIDEO
        &nbsp; / &nbsp; OSINT ENGINE 6.0
    </div>
</div>
""", unsafe_allow_html=True)

st.markdown('<div class="cr-mono">SYSTEM STATUS / READY / ITALY REGION</div>', unsafe_allow_html=True)

if scan_button:
    started = time.perf_counter()
    with st.status("Inizializzazione motore OSINT...", expanded=True) as status:
        st.write("01 / Ricerca fonti Tavily")
        sources, errors = search_streaming(
            tavily=tavily_client,
            platforms=selected_platforms,
            days=days_window,
            extra_filter=extra_filter,
            depth=search_depth,
            max_results=max_results,
        )
        st.write(f"Fonti uniche raccolte: {len(sources)}")
        for err in errors:
            st.warning(err)

        if not sources:
            status.update(label="Nessuna fonte recuperata", state="error")
            st.error("Tavily non ha restituito fonti. Controlla la chiave API o modifica i filtri.")
        else:
            st.write("02 / Analisi documentale AI")
            try:
                chosen_model = None if model_override == "Automatico" else model_override
                result, used_model = analyze_sources(
                    client=gemini_client,
                    sources=sources,
                    platforms=selected_platforms,
                    days=days_window,
                    extra_filter=extra_filter,
                    model_override=chosen_model,
                    groq_key=groq_key,
                    xai_key=xai_key,
                )
                st.write("03 / Validazione date e deduplicazione")
                movies, excluded = validate_movies(result.get("movies", []), sources, days_window)
                elapsed = round(time.perf_counter() - started, 2)

                st.session_state.scan_data = {
                    "timestamp": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                    "model": used_model,
                    "days": days_window,
                    "platforms": selected_platforms,
                    "coverage": result.get("coverage", ""),
                    "movies": movies,
                    "sources": sources,
                    "excluded": excluded,
                    "elapsed": elapsed,
                    "errors": errors,
                }
                status.update(label=f"Scansione completata in {elapsed:.1f} secondi", state="complete")
            except Exception as exc:
                status.update(label="Errore durante l'analisi", state="error")
                st.error(str(exc))


# ============================================================
# RESULTS DASHBOARD
# ============================================================

data = st.session_state.scan_data

if data:
    movies = data["movies"]
    sources = data["sources"]

    verified = sum(1 for m in movies if m["status"] == "Verificato")
    probable = sum(1 for m in movies if m["status"] == "Probabile")
    review = sum(1 for m in movies if m["status"] == "Da verificare")
    netflix = sum(1 for m in movies if m["platform"] == "Netflix")
    prime = sum(1 for m in movies if m["platform"] == "Prime Video")

    st.markdown("---")
    st.markdown("### INTELLIGENCE OVERVIEW")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("FILM INDIVIDUATI", len(movies))
    c2.metric("VERIFICATI", verified)
    c3.metric("PROBABILI", probable)
    c4.metric("NETFLIX", netflix)
    c5.metric("PRIME VIDEO", prime)

    st.markdown("### COPERTURA SCANSIONE")
    a, b, c = st.columns(3)
    a.metric("Fonti analizzate", len(sources))
    b.metric("Film esclusi per data", data["excluded"])
    c.metric("Da verificare", review)

    if data["coverage"]:
        st.info(data["coverage"])

    st.markdown(
        f"""
        <div class="cr-mono">
        LAST SCAN: {safe_text(data['timestamp'])}
        &nbsp; / &nbsp;
        MODEL: {safe_text(data['model'])}
        &nbsp; / &nbsp;
        EXECUTION: {data['elapsed']} SEC
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab_movies, tab_table, tab_sources, tab_export = st.tabs([
        "FILM DATABASE",
        "DATA TABLE",
        "SOURCE INTELLIGENCE",
        "EXPORT CENTER",
    ])

    with tab_movies:
        f1, f2 = st.columns(2)
        with f1:
            platform_filter = st.selectbox("Piattaforma", ["Tutte"] + PLATFORMS, key="movie_platform_filter")
        with f2:
            status_filter = st.selectbox(
                "Attendibilità",
                ["Tutte", "Verificato", "Probabile", "Da verificare"],
                key="movie_status_filter",
            )

        filtered = movies
        if platform_filter != "Tutte":
            filtered = [m for m in filtered if m["platform"] == platform_filter]
        if status_filter != "Tutte":
            filtered = [m for m in filtered if m["status"] == status_filter]

        st.caption(f"{len(filtered)} film visualizzati su {len(movies)}")
        if not filtered:
            st.warning("Nessun film corrisponde ai filtri.")

        for idx, movie in enumerate(filtered, start=1):
            render_movie(movie, sources, idx)

    with tab_table:
        if movies:
            df = pd.DataFrame(movies)
            columns = ["title", "platform", "release_date", "status", "genre", "director", "imdb_rating"]
            st.dataframe(df[columns], use_container_width=True, hide_index=True)
        else:
            st.info("Nessun film da mostrare.")

    with tab_sources:
        st.markdown("### FONTI RACCOLTE DA TAVILY")
        for src in sources:
            with st.expander(f"{src['id']} — {src['title']}"):
                st.write(f"**Piattaforma ricercata:** {src['platform_hint']}")
                st.write(f"**Pubblicazione:** {src['published_date'] or 'N/D'}")
                st.write(f"**Rilevanza Tavily:** {src['score']}")
                st.markdown(f"[APRI FONTE ORIGINALE]({src['url']})")
                st.write((src["content"] or "")[:2500])

    with tab_export:
        st.markdown("### EXPORT CENTER")
        export_payload = {
            "application": "CineRadar 6.0",
            "timestamp": data["timestamp"],
            "model": data["model"],
            "days": data["days"],
            "coverage": data["coverage"],
            "movies": movies,
            "sources": sources,
            "excluded": data["excluded"],
        }
        json_data = json.dumps(export_payload, ensure_ascii=False, indent=2)
        table_cols = ["title", "platform", "release_date", "status", "genre", "director", "imdb_rating"]
        csv_df = pd.DataFrame(movies, columns=table_cols) if movies else pd.DataFrame(columns=table_cols)
        csv_data = csv_df.to_csv(index=False).encode("utf-8-sig")

        c1, c2 = st.columns(2)
        with c1:
            st.download_button(
                "SCARICA REPORT JSON",
                data=json_data,
                file_name="CineRadar_6_report.json",
                mime="application/json",
                use_container_width=True,
            )
        with c2:
            st.download_button(
                "SCARICA DATABASE CSV",
                data=csv_data,
                file_name="CineRadar_6_movies.csv",
                mime="text/csv",
                use_container_width=True,
            )

else:
    st.markdown("---")
    st.markdown("### RADAR IN ATTESA DI SCANSIONE")
    c1, c2, c3 = st.columns(3)

    with c1:
        st.markdown("""
        <div class="cr-card">
            <div class="cr-brand">01 / DISCOVERY</div>
            <div class="cr-film-title">Tavily Search</div>
            <div class="cr-description">Ricerca di notizie, pagine di catalogo e fonti streaming italiane.</div>
        </div>
        """, unsafe_allow_html=True)

    with c2:
        st.markdown("""
        <div class="cr-card">
            <div class="cr-brand">02 / ANALYSIS</div>
            <div class="cr-film-title">Multi-Model AI</div>
            <div class="cr-description">Estrazione titoli, date, trame e prove tramite Gemini o Groq.</div>
        </div>
        """, unsafe_allow_html=True)

    with c3:
        st.markdown("""
        <div class="cr-card">
            <div class="cr-brand">03 / VALIDATION</div>
            <div class="cr-film-title">Date Control</div>
            <div class="cr-description">Controllo temporale, deduplicazione e classificazione dei risultati.</div>
        </div>
        """, unsafe_allow_html=True)

    st.info("Configura i parametri nella barra laterale e avvia la scansione.")

st.markdown("""
<div class="cr-footer">
    CINERADAR 6.0 // STREAMING INTELLIGENCE TERMINAL
    <br>
    OSINT DATA COLLECTION / MULTI-PROVIDER AI / TAVILY SEARCH
    <br>
    DATA SOURCES ARE SUBJECT TO AVAILABILITY AND COVERAGE.
    RESULTS REQUIRE SOURCE-LEVEL VERIFICATION.
</div>
""", unsafe_allow_html=True)
