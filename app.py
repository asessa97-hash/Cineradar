import os
import re
import json
import sqlite3
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
import pandas as pd
import streamlit as st
from tavily import TavilyClient

# ==============================================================================
# CINERADAR v8.1 - OSINT STREAMING ENGINE (NETFLIX & PRIME VIDEO ITALIA)
# ==============================================================================

st.set_page_config(
    page_title="CineRadar 8.1 | OSINT Streaming",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# --- CUSTOM CSS (DARK THEME & MOBILE-FIRST CARDS) ---
st.markdown(
    """
    <style>
    .stApp {
        background-color: #0b0f19;
        color: #e2e8f0;
    }
    .cr-header {
        background: linear-gradient(135deg, #111827 0%, #1e293b 100%);
        border: 1px solid #334155;
        border-radius: 14px;
        padding: 16px 20px;
        margin-bottom: 16px;
    }
    .cr-title {
        font-size: 1.55rem;
        font-weight: 800;
        color: #f8fafc;
        margin: 0;
        letter-spacing: -0.02em;
    }
    .cr-sub {
        font-size: 0.85rem;
        color: #94a3b8;
        margin-top: 4px;
    }
    .movie-card {
        background-color: #131a2a;
        border: 1px solid #263147;
        border-radius: 12px;
        padding: 12px;
        margin-bottom: 12px;
        display: flex;
        gap: 14px;
        align-items: flex-start;
        transition: border-color 0.2s ease;
    }
    .movie-card:hover {
        border-color: #3b82f6;
    }
    .movie-poster {
        width: 82px;
        min-width: 82px;
        height: 122px;
        border-radius: 8px;
        object-fit: cover;
        background-color: #1e293b;
        border: 1px solid #334155;
    }
    .movie-body {
        flex: 1;
        min-width: 0;
    }
    .movie-title {
        font-size: 1.05rem;
        font-weight: 700;
        color: #f8fafc;
        margin: 0 0 6px 0;
        line-height: 1.25;
    }
    .badge-row {
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        margin-bottom: 8px;
    }
    .badge {
        font-size: 0.72rem;
        font-weight: 700;
        padding: 2px 8px;
        border-radius: 6px;
        letter-spacing: 0.02em;
    }
    .b-netflix { background: rgba(229, 9, 20, 0.2); color: #ff6b6b; border: 1px solid rgba(229, 9, 20, 0.45); }
    .b-prime { background: rgba(0, 168, 225, 0.2); color: #38bdf8; border: 1px solid rgba(0, 168, 225, 0.45); }
    .b-new { background: rgba(16, 185, 129, 0.22); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.5); }
    .b-high { background: rgba(59, 130, 246, 0.2); color: #60a5fa; border: 1px solid rgba(59, 130, 246, 0.45); }
    .b-med { background: rgba(245, 158, 11, 0.2); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.45); }
    .b-type { background: #1e293b; color: #cbd5e1; border: 1px solid #334155; }
    .movie-meta {
        font-size: 0.80rem;
        color: #94a3b8;
        margin-bottom: 6px;
    }
    .movie-overview {
        font-size: 0.83rem;
        color: #cbd5e1;
        line-height: 1.4;
        display: -webkit-box;
        -webkit-line-clamp: 3;
        -webkit-box-orient: vertical;
        overflow: hidden;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# CONFIGURAZIONE API KEYS (STREAMLIT SECRETS O ENV)
# ==============================================================================
def get_secret(key: str, default: str = "") -> str:
    try:
        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return os.getenv(key, default).strip()

TAVILY_API_KEY = get_secret("TAVILY_API_KEY")
GEMINI_API_KEY = get_secret("GEMINI_API_KEY")
GROQ_API_KEY = get_secret("GROQ_API_KEY")
XAI_API_KEY = get_secret("XAI_API_KEY")
TMDB_API_KEY = get_secret("TMDB_API_KEY")

DB_PATH = "cineradar.db"

# ==============================================================================
# DATABASE SQLITE (STORICO & RILEVAMENTO NUOVI TITOLI)
# ==============================================================================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS seen_titles (
            norm_key TEXT PRIMARY KEY,
            title TEXT,
            platform TEXT,
            media_type TEXT,
            release_date TEXT,
            first_seen TEXT,
            last_seen TEXT,
            confidence TEXT,
            tmdb_id INTEGER,
            poster_url TEXT,
            overview TEXT,
            vote_average REAL
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS scan_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_time TEXT,
            platforms TEXT,
            total_found INTEGER,
            new_found INTEGER,
            filtered_old INTEGER
        )
        """
    )
    conn.commit()
    conn.close()

def normalize_title(title: str) -> str:
    t = title.lower().strip()
    t = re.sub(r"[^a-z0-9àèéìòù]", "", t)
    return t

def load_seen_keys() -> set:
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT norm_key FROM seen_titles")
    rows = {r[0] for r in c.fetchall()}
    conn.close()
    return rows

def save_results_to_db(items: list, platforms_label: str, filtered_old: int) -> int:
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    new_count = 0

    for item in items:
        nkey = f"{normalize_title(item['title'])}_{item['platform'].lower()}"
        c.execute("SELECT norm_key FROM seen_titles WHERE norm_key = ?", (nkey,))
        exists = c.fetchone()
        if not exists:
            new_count += 1
            c.execute(
                """
                INSERT INTO seen_titles
                (norm_key, title, platform, media_type, release_date, first_seen, last_seen,
                 confidence, tmdb_id, poster_url, overview, vote_average)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    nkey,
                    item["title"],
                    item["platform"],
                    item.get("media_type", "Film"),
                    item.get("release_date", ""),
                    now_str,
                    now_str,
                    item.get("confidence", "Alta"),
                    item.get("tmdb_id"),
                    item.get("poster_url", ""),
                    item.get("overview", ""),
                    item.get("vote_average", 0.0),
                ),
            )
        else:
            c.execute(
                """
                UPDATE seen_titles
                SET last_seen = ?, confidence = ?, release_date = COALESCE(NULLIF(?, ''), release_date)
                WHERE norm_key = ?
                """,
                (now_str, item.get("confidence", "Alta"), item.get("release_date", ""), nkey),
            )

    c.execute(
        """
        INSERT INTO scan_logs (scan_time, platforms, total_found, new_found, filtered_old)
        VALUES (?, ?, ?, ?, ?)
        """,
        (now_str, platforms_label, len(items), new_count, filtered_old),
    )
    conn.commit()
    conn.close()
    return new_count

def get_history_df() -> pd.DataFrame:
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(
        """
        SELECT title AS Titolo, platform AS Piattaforma, media_type AS Tipo,
               release_date AS Uscita, confidence AS Attendibilita,
               vote_average AS Voto_TMDB, first_seen AS Prima_Rilevazione
        FROM seen_titles
        ORDER BY first_seen DESC
        """,
        conn,
    )
    conn.close()
    return df

# ==============================================================================
# 1. TAVILY OSINT SEARCH (SENZA BLOCCHI METADATI + PRIORITÀ DATE)
# ==============================================================================
MESI_IT = {
    1: "gennaio", 2: "febbraio", 3: "marzo", 4: "aprile",
    5: "maggio", 6: "giugno", 7: "luglio", 8: "agosto",
    9: "settembre", 10: "ottobre", 11: "novembre", 12: "dicembre",
}

def prioritize_date_lines(raw_text: str, max_chars: int = 4500) -> str:
    if not raw_text:
        return ""
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    date_pattern = re.compile(
        r"(\b\d{1,2}\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\b"
        r"|\b\d{1,2}/\d{1,2}\b|^[-•*]\s+|stagione\s+\d+|film|serie tv)",
        re.IGNORECASE,
    )
    high_prio = []
    normal = []
    for ln in lines:
        if len(ln) < 4:
            continue
        if date_pattern.search(ln):
            high_prio.append(ln)
        else:
            normal.append(ln)

    combined = "\n".join(high_prio + ["---"] + normal)
    return combined[:max_chars]

def search_streaming_osint(platforms: list, days_window: int = 14) -> tuple[str, int, list]:
    if not TAVILY_API_KEY:
        raise ValueError("TAVILY_API_KEY mancante nei Secrets.")

    client = TavilyClient(api_key=TAVILY_API_KEY)
    now = datetime.now()
    mese_corrente = MESI_IT[now.month]
    anno_corrente = now.year

    queries = []
    if "Netflix" in platforms:
        queries.extend([
            f"uscite Netflix Italia {mese_corrente} {anno_corrente} film serie tv",
            f"nuovi arrivi Netflix {mese_corrente} {anno_corrente} movieplayer OR comingsoon OR badtaste OR wired",
        ])
    if "Prime Video" in platforms:
        queries.extend([
            f"uscite Prime Video Italia {mese_corrente} {anno_corrente} film serie tv",
            f"nuovi arrivi Prime Video {mese_corrente} {anno_corrente} movieplayer OR comingsoon OR badtaste OR wired",
        ])

    collected_blocks = []
    seen_urls = set()
    debug_sources = []

    for q in queries:
        try:
            # Non usiamo include_domains o days rigidi perché Tavily scarta molti siti italiani privi di meta-date
            resp = client.search(
                query=q,
                search_depth="advanced",
                max_results=6,
            )
            for res in resp.get("results", []):
                url = res.get("url", "")
                if not url or url in seen_urls:
                    continue
                title = res.get("title", "N/D")
                title_lower = title.lower()
                if any(bad in title_lower for bad in ["migliori film", "da vedere assolutamente", "classifica", "top 10"]):
                    continue
                seen_urls.add(url)
                debug_sources.append(f"{title} ({url})")
                cleaned_content = prioritize_date_lines(res.get("content", ""), max_chars=4500)
                if cleaned_content:
                    collected_blocks.append(f"FONTE: {title} ({url})\n{cleaned_content}")
        except Exception as e:
            debug_sources.append(f"Errore query '{q}': {e}")

    full_corpus = "\n\n==============================\n\n".join(collected_blocks)
    return full_corpus, len(seen_urls), debug_sources

# ==============================================================================
# 2. MULTI-AGENT AI EXTRACTION (PROMPT ANTI-SEO + JSON STRUTTURATO)
# ==============================================================================
def build_extraction_prompt(corpus: str, platforms: list, days_window: int) -> str:
    today_str = datetime.now().strftime("%Y-%m-%d")
    mese_corrente = MESI_IT[datetime.now().month]
    anno_corrente = datetime.now().year
    plat_str = " e ".join(platforms)
    return f"""Sei un analista OSINT specializzato nelle uscite streaming ufficiali in ITALIA ({plat_str}).
Data odierna: {today_str} ({mese_corrente} {anno_corrente}).

OBIETTIVO:
Estrai TUTTI i Film e le Serie TV usciti o in uscita in Italia su {plat_str} nel mese di {mese_corrente} {anno_corrente} (o fine mese precedente) dalle fonti editoriali fornite sotto.

REGOLE DI ESTRAZIONE:
1. Estrai tutti i titoli associati a una data di uscita o arrivo a catalogo su {plat_str} in Italia.
2. IGNORA solo i film citati come vecchi consigli generici ("da recuperare", "classici intramontabili") senza indicazione di arrivo recente.
3. Indica la data di uscita in formato YYYY-MM-DD (se nel testo c'è solo il giorno es. "12 {mese_corrente}", usa "{anno_corrente}-{datetime.now().month:02d}-12"; se c'è solo il mese, usa "{anno_corrente}-{datetime.now().month:02d}-01").
4. Se è una nuova stagione di una serie, indicalo nel titolo (es. "Nome Serie - Stagione 2").

Restituisci ESCLUSIVAMENTE un array JSON valido (senza markdown, senza testo prima o dopo):
[
  {{
    "title": "Titolo Ufficiale Italiano",
    "original_title": "Titolo originale se presente, altrimenti stringa vuota",
    "platform": "Netflix oppure Prime Video",
    "media_type": "Film oppure Serie TV",
    "release_date": "YYYY-MM-DD",
    "source_hint": "Nome testata"
  }}
]

FONTI EDITORIALI DA ANALIZZARE:
{corpus[:28000]}
"""

def parse_json_array(raw: str) -> list:
    if not raw:
        return []
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    try:
        data = json.loads(cleaned)
        return data if isinstance(data, list) else []
    except Exception:
        return []

def call_gemini(prompt: str) -> tuple[str, list]:
    if not GEMINI_API_KEY:
        return "Gemini", []
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 4096},
    }
    try:
        r = requests.post(url, json=payload, timeout=45)
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        return "Gemini", parse_json_array(text)
    except Exception:
        return "Gemini", []

def call_groq(prompt: str) -> tuple[str, list]:
    if not GROQ_API_KEY:
        return "Groq", []
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    compact_prompt = prompt[:16500]
    payload = {
        "model": "llama-3.3-70b-versatile",
        "messages": [{"role": "user", "content": compact_prompt}],
        "temperature": 0.1,
        "max_tokens": 3000,
    }
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=40)
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"]
        return "Groq", parse_json_array(text)
    except Exception:
        return "Groq", []

def call_grok(prompt: str) -> tuple[str, list]:
    if not XAI_API_KEY:
        return "Grok", []
    url = "https://api.x.ai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {XAI_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": "grok-2-latest",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "max_tokens": 4096,
    }
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=45)
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"]
        return "Grok", parse_json_array(text)
    except Exception:
        return "Grok", []

def run_parallel_agents(corpus: str, platforms: list, days_window: int) -> dict:
    if not corpus.strip():
        return {"Gemini": [], "Groq": [], "Grok": []}
    prompt = build_extraction_prompt(corpus, platforms, days_window)
    results = {}
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = [
            executor.submit(call_gemini, prompt),
            executor.submit(call_groq, prompt),
            executor.submit(call_grok, prompt),
        ]
        for fut in as_completed(futures):
            agent_name, items = fut.result()
            results[agent_name] = items
    return results

# ==============================================================================
# 3. TMDB VALIDATION & ANTI-RECYCLE FILTER + ASYMMETRIC CONSENSUS
# ==============================================================================
def query_tmdb(title: str, original_title: str, media_type: str) -> dict:
    if not TMDB_API_KEY:
        return {}
    endpoint = "tv" if "serie" in media_type.lower() else "movie"
    clean_search = re.sub(r"\s*[-–:]\s*stagione\s*\d+.*$", "", title, flags=re.IGNORECASE).strip()

    for query_str in [clean_search, original_title]:
        if not query_str:
            continue
        try:
            url = f"https://api.themoviedb.org/3/search/{endpoint}"
            params = {
                "api_key": TMDB_API_KEY,
                "query": query_str,
                "language": "it-IT",
                "include_adult": "false",
            }
            r = requests.get(url, params=params, timeout=10)
            if r.status_code != 200:
                continue
            hits = r.json().get("results", [])
            if hits:
                top = hits[0]
                rel_date = top.get("release_date") or top.get("first_air_date") or ""
                poster = (
                    f"https://image.tmdb.org/t/p/w300{top['poster_path']}"
                    if top.get("poster_path")
                    else ""
                )
                return {
                    "tmdb_id": top.get("id"),
                    "tmdb_title": top.get("title") or top.get("name") or title,
                    "tmdb_release_date": rel_date,
                    "poster_url": poster,
                    "overview": top.get("overview", ""),
                    "vote_average": round(float(top.get("vote_average", 0.0)), 1),
                }
        except Exception:
            continue
    return {}

def build_consensus_and_filter(
    agent_outputs: dict,
    days_window: int,
    strict_anti_recycle: bool = True,
) -> tuple[list, int, dict]:
    merged = {}
    agent_counts = {k: len(v) for k, v in agent_outputs.items()}

    for agent_name, items in agent_outputs.items():
        for raw_item in items:
            title = str(raw_item.get("title", "")).strip()
            plat_raw = str(raw_item.get("platform", "")).strip().lower()
            if "netflix" in plat_raw:
                platform = "Netflix"
            elif "prime" in plat_raw or "amazon" in plat_raw:
                platform = "Prime Video"
            else:
                continue

            if not title:
                continue

            base_key = f"{normalize_title(re.sub(r'stagione.*', '', title, flags=re.I))}_{platform.lower()}"
            if base_key not in merged:
                merged[base_key] = {
                    "title": title,
                    "original_title": str(raw_item.get("original_title", "")).strip(),
                    "platform": platform,
                    "media_type": raw_item.get("media_type", "Film"),
                    "release_date": str(raw_item.get("release_date", "")).strip(),
                    "source_hint": str(raw_item.get("source_hint", "")).strip(),
                    "agents": {agent_name},
                }
            else:
                merged[base_key]["agents"].add(agent_name)
                if not merged[base_key]["release_date"] and raw_item.get("release_date"):
                    merged[base_key]["release_date"] = str(raw_item["release_date"]).strip()

    now = datetime.now()
    cutoff_past = now - timedelta(days=max(days_window + 15, 35))
    cutoff_future = now + timedelta(days=32)  # Include tutto il calendario del mese corrente
    old_threshold = now - timedelta(days=730)  # ~24 mesi

    validated_list = []
    filtered_old_count = 0

    for _, entry in merged.items():
        streaming_dt = None
        if re.match(r"^\d{4}-\d{2}-\d{2}$", entry["release_date"]):
            try:
                streaming_dt = datetime.strptime(entry["release_date"], "%Y-%m-%d")
                if streaming_dt < cutoff_past or streaming_dt > cutoff_future:
                    filtered_old_count += 1
                    continue
            except ValueError:
                pass

        tmdb_data = query_tmdb(
            entry["title"], entry["original_title"], entry["media_type"]
        )
        tmdb_rel_str = tmdb_data.get("tmdb_release_date", "")
        is_season_sequel = bool(re.search(r"stagione\s*[2-9]\d*", entry["title"], re.IGNORECASE))

        # Filtro anti-riciclo: scarta solo film molto vecchi (>2 anni) estratti da 1 solo agente senza data precisa
        if strict_anti_recycle and tmdb_rel_str and not is_season_sequel:
            try:
                tmdb_dt = datetime.strptime(tmdb_rel_str[:10], "%Y-%m-%d")
                if tmdb_dt < old_threshold and len(entry["agents"]) < 2 and streaming_dt is None:
                    filtered_old_count += 1
                    continue
            except ValueError:
                pass

        n_agents = len(entry["agents"])
        has_valid_tmdb = bool(tmdb_data.get("tmdb_id"))
        has_exact_date = streaming_dt is not None

        if n_agents >= 2 or (has_exact_date and has_valid_tmdb):
            confidence = "Alta"
        else:
            confidence = "Media"

        entry.update(
            {
                "agents_list": sorted(list(entry["agents"])),
                "confidence": confidence,
                "tmdb_id": tmdb_data.get("tmdb_id"),
                "poster_url": tmdb_data.get("poster_url", ""),
                "overview": tmdb_data.get("overview", "Nessuna sinossi disponibile su TMDB."),
                "vote_average": tmdb_data.get("vote_average", 0.0),
                "tmdb_year": tmdb_rel_str[:4] if tmdb_rel_str else "",
            }
        )
        validated_list.append(entry)

    validated_list.sort(
        key=lambda x: (0 if x["confidence"] == "Alta" else 1, x.get("release_date", "")),
        reverse=False,
    )
    return validated_list, filtered_old_count, agent_counts

# ==============================================================================
# INTERFACCIA STREAMLIT (MOBILE-OPTIMIZED)
# ==============================================================================
init_db()

st.markdown(
    """
    <div class="cr-header">
        <div class="cr-title">📡 CineRadar 8.1</div>
        <div class="cr-sub">Motore OSINT Multi-Agente • Calendari Ufficiali & Filtro Anti-Riciclo TMDB</div>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.expander("⚙️ Parametri Scansione OSINT", expanded=True):
    col1, col2 = st.columns([2, 1])
    with col1:
        selected_platforms = st.multiselect(
            "Piattaforme Italia",
            ["Netflix", "Prime Video"],
            default=["Netflix", "Prime Video"],
        )
    with col2:
        days_window = st.selectbox(
            "Finestra temporale",
            options=[7, 14, 30],
            index=1,
            format_func=lambda d: f"Ultimi {d} giorni",
        )

    col3, col4 = st.columns(2)
    with col3:
        strict_anti_recycle = st.toggle(
            "Filtro Anti-Riciclo TMDB (blocca vecchi film SEO)",
            value=True,
        )
    with col4:
        only_high_conf = st.toggle(
            "Mostra solo attendibilità Alta",
            value=False,
        )

    run_btn = st.button("🚀 Avvia Scansione OSINT", type="primary", use_container_width=True)

if "last_results" not in st.session_state:
    st.session_state["last_results"] = []
    st.session_state["last_stats"] = {}
    st.session_state["debug_sources"] = []

if run_btn:
    if not selected_platforms:
        st.warning("Seleziona almeno una piattaforma.")
    elif not TAVILY_API_KEY:
        st.error("Configura TAVILY_API_KEY nei Secrets di Streamlit Cloud.")
    else:
        seen_before = load_seen_keys()
        with st.status("Esecuzione pipeline OSINT in corso...", expanded=True) as status:
            st.write("🔍 Interrogazione calendari editoriali italiani via Tavily...")
            corpus, n_sources, debug_sources = search_streaming_osint(selected_platforms, days_window)

            st.write(f"🧠 Analisi parallela Multi-Agente su {n_sources} fonti selezionate...")
            agent_outputs = run_parallel_agents(corpus, selected_platforms, days_window)

            st.write("🎬 Validazione date su TMDB & Consensus Engine asimmetrico...")
            results, filtered_old, agent_counts = build_consensus_and_filter(
                agent_outputs, days_window, strict_anti_recycle
            )

            for item in results:
                nkey = f"{normalize_title(item['title'])}_{item['platform'].lower()}"
                item["is_new"] = nkey not in seen_before

            new_count = save_results_to_db(
                results, ", ".join(selected_platforms), filtered_old
            )

            st.session_state["last_results"] = results
            st.session_state["debug_sources"] = debug_sources
            st.session_state["last_stats"] = {
                "total": len(results),
                "new": new_count,
                "filtered_old": filtered_old,
                "sources": n_sources,
                "agents": agent_counts,
            }
            status.update(label="Scansione completata!", state="complete", expanded=False)

results = st.session_state.get("last_results", [])
stats = st.session_state.get("last_stats", {})

if stats:
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Uscite Reali", stats.get("total", 0))
    m2.metric("Mai Visti (NUOVO)", stats.get("new", 0))
    m3.metric("Falsi Positivi Bloccati", stats.get("filtered_old", 0))
    m4.metric("Fonti Analizzate", stats.get("sources", 0))

    ag = stats.get("agents", {})
    if ag:
        st.caption(
            f"Estrazioni per modello: Gemini ({ag.get('Gemini', 0)}) • "
            f"Groq ({ag.get('Groq', 0)}) • Grok ({ag.get('Grok', 0)})"
        )

    with st.expander("🔎 Diagnostica Fonti Tavily", expanded=False):
        for s in st.session_state.get("debug_sources", []):
            st.write(f"- {s}")

tab_live, tab_history = st.tabs(["🎬 Risultati Scansione", "🗄️ Storico Database"])

with tab_live:
    if not results:
        st.info("Nessun risultato visualizzato. Se hai appena avviato la scansione, controlla i contatori sopra o l'elenco Diagnostica Fonti Tavily.")
    else:
        f_col1, f_col2, f_col3 = st.columns(3)
        with f_col1:
            plat_filter = st.selectbox("Filtra Piattaforma", ["Tutte", "Netflix", "Prime Video"])
        with f_col2:
            type_filter = st.selectbox("Filtra Formato", ["Tutti", "Film", "Serie TV"])
        with f_col3:
            only_new = st.checkbox("Solo badge NUOVO", value=False)

        filtered = []
        for r in results:
            if plat_filter != "Tutte" and r["platform"] != plat_filter:
                continue
            if type_filter != "Tutti" and r["media_type"] != type_filter:
                continue
            if only_new and not r.get("is_new", False):
                continue
            if only_high_conf and r.get("confidence") != "Alta":
                continue
            filtered.append(r)

        st.write(f"Visualizzati **{len(filtered)}** titoli:")

        for item in filtered:
            plat_cls = "b-netflix" if item["platform"] == "Netflix" else "b-prime"
            conf_cls = "b-high" if item["confidence"] == "Alta" else "b-med"
            new_badge = '<span class="badge b-new">NUOVO</span>' if item.get("is_new") else ""
            poster_html = (
                f'<img src="{item["poster_url"]}" class="movie-poster" />'
                if item.get("poster_url")
                else '<div class="movie-poster"></div>'
            )
            agents_str = " + ".join(item.get("agents_list", []))
            tmdb_vote = f"⭐ {item['vote_average']}" if item.get("vote_average", 0) > 0 else "⭐ N/D"
            rel_txt = item.get("release_date") or "Data recente"

            card_html = f"""
            <div class="movie-card">
                {poster_html}
                <div class="movie-body">
                    <div class="movie-title">{item['title']}</div>
                    <div class="badge-row">
                        {new_badge}
                        <span class="badge {plat_cls}">{item['platform']}</span>
                        <span class="badge b-type">{item['media_type']}</span>
                        <span class="badge {conf_cls}">Attendibilità {item['confidence']}</span>
                    </div>
                    <div class="movie-meta">📅 {rel_txt} • {tmdb_vote} • AI: {agents_str}</div>
                    <div class="movie-overview">{item.get('overview', '')}</div>
                </div>
            </div>
            """
            st.markdown(card_html, unsafe_allow_html=True)

        exp_col1, exp_col2 = st.columns(2)
        clean_export = [
            {k: v for k, v in x.items() if k != "agents"} for x in filtered
        ]
        with exp_col1:
            st.download_button(
                "⬇️ Esporta JSON",
                data=json.dumps(clean_export, ensure_ascii=False, indent=2),
                file_name=f"cineradar_{datetime.now().strftime('%Y%m%d')}.json",
                mime="application/json",
                use_container_width=True,
            )
        with exp_col2:
            df_exp = pd.DataFrame(clean_export)
            st.download_button(
                "⬇️ Esporta CSV",
                data=df_exp.to_csv(index=False).encode("utf-8"),
                file_name=f"cineradar_{datetime.now().strftime('%Y%m%d')}.csv",
                mime="text/csv",
                use_container_width=True,
            )

with tab_history:
    df_hist = get_history_df()
    if df_hist.empty:
        st.info("Nessun titolo salvato nello storico.")
    else:
        st.dataframe(df_hist, use_container_width=True, hide_index=True)
