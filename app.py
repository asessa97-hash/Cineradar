from difflib import SequenceMatcher
import html
import json
import re
import sqlite3
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from urllib.error import HTTPError
from urllib.parse import quote_plus, urlparse

import pandas as pd
import streamlit as st
from google import genai
from google.genai import types
from tavily import TavilyClient


# ============================================================
# CINERADAR 7.1 — INTELLIGENCE PRO
# ============================================================

st.set_page_config(
    page_title="CineRadar 7.1 | Intelligence Pro",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

APP_VERSION = "7.1"
DB_PATH = "cineradar.db"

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
    "grok-4-fast",
    "grok-4.3",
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
    --bg: #080d15;
    --panel: #111a28;
    --panel2: #182437;
    --border: #29394e;
    --red: #f0445c;
    --text: #edf3fa;
    --muted: #91a1b5;
}

html, body, [class*="css"] {
    font-family: 'Manrope', sans-serif;
}

.stApp {
    background:
        radial-gradient(ellipse at 85% 0%, #202e45 0%, transparent 36%),
        var(--bg);
    color: var(--text);
}

header[data-testid="stHeader"] {
    background: transparent;
}

.block-container {
    max-width: 1550px;
    padding-top: 1.5rem;
    padding-bottom: 4rem;
}

[data-testid="stSidebar"] {
    background: #0c131e;
    border-right: 1px solid var(--border);
}

[data-testid="stMetric"] {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px;
}

[data-testid="stMetricValue"] {
    color: white;
    font-weight: 800;
}

[data-testid="stMetricLabel"] {
    color: var(--muted);
}

.stButton > button {
    border-radius: 9px;
    min-height: 43px;
    font-weight: 800;
    border: 1px solid var(--border);
}

.stButton > button[kind="primary"] {
    background: var(--red);
    border-color: var(--red);
    color: white;
}

.stButton > button[kind="primary"]:hover {
    background: #ff6075;
    border-color: #ff6075;
}

.cr-header {
    background: linear-gradient(110deg, #182438, #101824 65%, #351b29);
    border: 1px solid #35465e;
    border-radius: 18px;
    padding: 28px;
    margin-bottom: 24px;
}

.cr-brand {
    color: var(--red);
    font-size: 12px;
    letter-spacing: 5px;
    font-weight: 800;
}

.cr-title {
    font-size: clamp(32px, 5vw, 55px);
    font-weight: 800;
    line-height: 1.1;
    color: white;
    margin-top: 9px;
}

.cr-subtitle {
    color: #a9b8cb;
    font-size: 12px;
    margin-top: 12px;
    letter-spacing: 1px;
}

.cr-card {
    background: linear-gradient(145deg, #172438, #101824);
    border: 1px solid #2b3c53;
    border-radius: 13px;
    padding: 18px;
    margin-bottom: 12px;
}

.cr-card-flex {
    display: flex;
    gap: 18px;
    align-items: flex-start;
}

.cr-poster {
    width: 92px;
    min-width: 92px;
    border-radius: 8px;
    border: 1px solid #35465e;
    object-fit: cover;
}

.cr-tag {
    display: inline-block;
    padding: 5px 9px;
    border-radius: 5px;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 1px;
    margin-right: 5px;
}

.cr-netflix {
    background: #501a25;
    color: #ff7889;
}

.cr-prime {
    background: #123b52;
    color: #72d0ff;
}

.cr-confirmed {
    background: #123c30;
    color: #61e3ad;
}

.cr-probable {
    background: #45351c;
    color: #f3cb76;
}

.cr-review {
    background: #373440;
    color: #c7bddb;
}

.cr-new {
    background: #3b1d54;
    color: #d7a6ff;
}

.cr-film-title {
    font-size: 21px;
    font-weight: 800;
    margin: 10px 0;
    color: white;
}

.cr-meta {
    color: #9cacc0;
    font-size: 12px;
    line-height: 2;
}

.cr-description {
    color: #d3dce8;
    font-size: 13px;
    line-height: 1.7;
}

.cr-mono {
    font-family: 'DM Mono', monospace;
    font-size: 11px;
    color: #91a2b8;
}

div[data-testid="stExpander"] {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 11px;
}

.stTabs [aria-selected="true"] {
    color: var(--red) !important;
}

a {
    color: #ff7184 !important;
}

.cr-footer {
    color: #74869c;
    font-family: 'DM Mono', monospace;
    font-size: 10px;
    border-top: 1px solid var(--border);
    padding-top: 15px;
    margin-top: 35px;
}
</style>
""", unsafe_allow_html=True)


# ============================================================
# API CLIENTS
# ============================================================

@st.cache_resource
def get_clients(gemini_key, tavily_key):
    gemini = genai.Client(
        api_key=gemini_key,
        http_options=types.HttpOptions(timeout=90000),
    ) if gemini_key else None

    tavily = TavilyClient(api_key=tavily_key)
    return gemini, tavily


# ============================================================
# DATABASE
# ============================================================

def db_connect():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    with db_connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                model TEXT,
                days INTEGER,
                platforms TEXT,
                coverage TEXT,
                movie_count INTEGER,
                source_count INTEGER,
                elapsed REAL,
                payload TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_scans_timestamp
            ON scans(timestamp)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS seen_movies (
                title_norm TEXT NOT NULL,
                platform TEXT NOT NULL,
                first_seen TEXT NOT NULL,
                PRIMARY KEY (title_norm, platform)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tmdb_cache (
                title_norm TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)


def save_scan(data):
    with db_connect() as conn:
        conn.execute("""
            INSERT INTO scans (
                timestamp, model, days, platforms,
                coverage, movie_count, source_count,
                elapsed, payload
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data["timestamp"],
            data["model"],
            data["days"],
            json.dumps(data["platforms"], ensure_ascii=False),
            data["coverage"],
            len(data["movies"]),
            len(data["sources"]),
            data["elapsed"],
            json.dumps(data, ensure_ascii=False),
        ))


def tag_and_update_seen_movies(movies):
    today_iso = date.today().isoformat()
    with db_connect() as conn:
        rows = conn.execute(
            "SELECT title_norm, platform FROM seen_movies"
        ).fetchall()
        known = {(r["title_norm"], r["platform"]) for r in rows}

        for movie in movies:
            key = (normalize_title(movie["title"]), movie["platform"])
            if key not in known:
                movie["is_new"] = True
                conn.execute(
                    """
                    INSERT OR IGNORE INTO seen_movies (title_norm, platform, first_seen)
                    VALUES (?, ?, ?)
                    """,
                    (key[0], key[1], today_iso),
                )
                known.add(key)
            else:
                movie["is_new"] = False
    return movies


def get_history(limit=30):
    with db_connect() as conn:
        rows = conn.execute("""
            SELECT id, timestamp, model, movie_count,
                   source_count, elapsed
            FROM scans
            ORDER BY id DESC
            LIMIT ?
        """, (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_scan(scan_id):
    with db_connect() as conn:
        row = conn.execute(
            "SELECT payload FROM scans WHERE id = ?",
            (scan_id,),
        ).fetchone()

    return json.loads(row["payload"]) if row else None


def delete_history():
    with db_connect() as conn:
        conn.execute("DELETE FROM scans")
        conn.execute("DELETE FROM seen_movies")
        try:
            conn.execute("DELETE FROM sqlite_sequence WHERE name='scans'")
        except sqlite3.OperationalError:
            pass


# ============================================================
# UTILITIES
# ============================================================

def safe_text(value):
    return html.escape(str(value or ""))


def safe_md_label(value):
    text = str(value or "").replace("[", "(").replace("]", ")")
    return html.escape(text)


def clean_for_match(value):
    text = str(value or "").lower()
    text = text.replace("’", "'").replace("‘", "'").replace("`", "'")
    text = text.replace("–", "-").replace("—", "-")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_source_text(raw_text):
    if not raw_text:
        return ""
    lines = []
    seen_lines = set()
    for line in str(raw_text).splitlines():
        stripped = re.sub(r"\s+", " ", line).strip()
        if len(stripped) < 25:
            continue
        low = stripped.lower()
        if any(
            noise in low
            for noise in (
                "accetta i cookie",
                "informativa sulla privacy",
                "gestisci consenso",
                "tutti i diritti riservati",
                "iscriviti alla newsletter",
            )
        ):
            continue
        if stripped not in seen_lines:
            seen_lines.add(stripped)
            lines.append(stripped)
    return "\n".join(lines)


def normalize_platform(value):
    text = str(value or "").lower()

    if "netflix" in text:
        return "Netflix"

    if "prime" in text or "amazon" in text:
        return "Prime Video"

    return ""


def normalize_title(value):
    text = clean_for_match(value)
    return re.sub(r"[^a-z0-9]", "", text)


def titles_similar(t1, t2):
    n1 = normalize_title(t1)
    n2 = normalize_title(t2)
    if not n1 or not n2:
        return False
    if n1 == n2:
        return True
    if min(len(n1), len(n2)) >= 6 and (n1 in n2 or n2 in n1):
        return True
    return SequenceMatcher(None, n1, n2).ratio() >= 0.82


def imdb_search(title):
    return (
        "https://www.imdb.com/find/?q="
        + quote_plus(title)
        + "&s=tt"
    )


def valid_imdb_url(url):
    try:
        parsed = urlparse(str(url).strip())
        host = (parsed.netloc or "").lower()

        return (
            parsed.scheme in {"http", "https"}
            and (
                host == "imdb.com"
                or host.endswith(".imdb.com")
            )
        )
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

    match = re.search(
        r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b",
        text
    )

    if match:
        try:
            return date(
                int(match.group(3)),
                int(match.group(2)),
                int(match.group(1)),
            )
        except ValueError:
            pass

    match = re.search(
        r"\b(\d{1,2})\s+([a-zàèéìòù]+)\s+(\d{4})\b",
        text
    )

    if match:
        month = ITALIAN_MONTHS.get(match.group(2))

        if month:
            try:
                return date(
                    int(match.group(3)),
                    month,
                    int(match.group(1)),
                )
            except ValueError:
                pass

    return None


def extract_json(raw):
    cleaned = str(raw or "").strip()
    cleaned = re.sub(
        r"^```(?:json)?\s*",
        "",
        cleaned,
        flags=re.I
    )
    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        result = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")

        if start < 0 or end <= start:
            raise ValueError("JSON non valido.")

        result = json.loads(cleaned[start:end + 1])

    if not isinstance(result, dict):
        raise ValueError("La risposta AI non è un oggetto JSON.")

    return result


# ============================================================
# TMDB ENRICHMENT (OPTIONAL, CACHED)
# ============================================================

def tmdb_request(endpoint, tmdb_key):
    url = f"https://api.themoviedb.org/3{endpoint}"
    headers = {
        "Accept": "application/json",
        "User-Agent": f"CineRadar/{APP_VERSION}",
    }
    if len(tmdb_key) > 45:
        headers["Authorization"] = f"Bearer {tmdb_key}"
    else:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}api_key={quote_plus(tmdb_key)}"

    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_tmdb_metadata(title, tmdb_key):
    norm = normalize_title(title)
    if not norm or not tmdb_key:
        return None

    with db_connect() as conn:
        cached = conn.execute(
            "SELECT payload FROM tmdb_cache WHERE title_norm = ?",
            (norm,),
        ).fetchone()
        if cached:
            return json.loads(cached["payload"])

    try:
        search_data = tmdb_request(
            f"/search/movie?query={quote_plus(title)}&language=it-IT&include_adult=false",
            tmdb_key,
        )
        results = search_data.get("results") or []
        if not results:
            return None

        # Preferisci corrispondenza titolo esatta o il primo risultato più popolare
        best = results[0]
        for candidate in results[:5]:
            if (
                normalize_title(candidate.get("title")) == norm
                or normalize_title(candidate.get("original_title")) == norm
            ):
                best = candidate
                break

        movie_id = best["id"]
        details = tmdb_request(
            f"/movie/{movie_id}?language=it-IT&append_to_response=credits,external_ids",
            tmdb_key,
        )

        crew = (details.get("credits") or {}).get("crew") or []
        directors = [
            p["name"] for p in crew
            if p.get("job") == "Director" and p.get("name")
        ]
        cast_list = (details.get("credits") or {}).get("cast") or []
        top_cast = [
            p["name"] for p in cast_list[:5] if p.get("name")
        ]
        genres = [
            g["name"] for g in (details.get("genres") or []) if g.get("name")
        ]

        imdb_id = (details.get("external_ids") or {}).get("imdb_id") or ""
        poster_path = details.get("poster_path") or ""
        vote = details.get("vote_average")

        meta = {
            "director": ", ".join(directors),
            "cast": ", ".join(top_cast),
            "genre": ", ".join(genres),
            "imdb_rating": f"{vote:.1f}/10 (TMDB)" if vote else "",
            "imdb_url": f"https://www.imdb.com/title/{imdb_id}/" if imdb_id else "",
            "poster_url": f"https://image.tmdb.org/t/p/w342{poster_path}" if poster_path else "",
            "overview": str(details.get("overview") or "").strip(),
        }

        with db_connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO tmdb_cache (title_norm, payload, updated_at)
                VALUES (?, ?, ?)
                """,
                (norm, json.dumps(meta, ensure_ascii=False), date.today().isoformat()),
            )
        return meta

    except Exception:
        return None


def enrich_movies_with_tmdb(movies, tmdb_key):
    if not tmdb_key or not movies:
        return movies

    targets = [
        m for m in movies
        if m["status"] in ("Verificato", "Probabile")
    ]
    if not targets:
        return movies

    with ThreadPoolExecutor(max_workers=4) as executor:
        future_map = {
            executor.submit(fetch_tmdb_metadata, m["title"], tmdb_key): m
            for m in targets
        }
        for future in as_completed(future_map):
            movie = future_map[future]
            meta = future.result()
            if not meta:
                continue

            if meta.get("poster_url"):
                movie["poster_url"] = meta["poster_url"]
            if meta.get("director") and movie["director"] == "Non specificato":
                movie["director"] = meta["director"]
            if meta.get("cast") and movie["cast"] == "Non specificato":
                movie["cast"] = meta["cast"]
            if meta.get("genre") and movie["genre"] == "Non specificato":
                movie["genre"] = meta["genre"]
            if meta.get("imdb_rating") and movie["imdb_rating"] == "Non indicato":
                movie["imdb_rating"] = meta["imdb_rating"]
            if meta.get("imdb_url") and not movie["imdb_url"]:
                movie["imdb_url"] = meta["imdb_url"]
            if meta.get("overview") and not movie["plot"]:
                movie["plot"] = meta["overview"]
            if meta.get("overview") and not movie["description"]:
                movie["description"] = meta["overview"][:220] + (
                    "..." if len(meta["overview"]) > 220 else ""
                )

    return movies


# ============================================================
# TAVILY SEARCH
# ============================================================

def search_one(tavily, platform, query, topic, depth, max_results, days):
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
    results = []

    for item in response.get("results", []):
        url = str(item.get("url") or "").strip()
        content = str(item.get("content") or "").strip()
        raw = clean_source_text(item.get("raw_content") or "")

        if not url or not (content or raw):
            continue

        results.append({
            "platform_hint": platform,
            "title": item.get("title", ""),
            "url": url,
            "published_date": item.get("published_date", ""),
            "snippet": content,
            "content": (
                f"ESTRATTO:\n{content}\n\nPAGINA:\n{raw}"
                if raw
                else f"ESTRATTO:\n{content}"
            ),
            "score": item.get("score", 0),
        })

    return results


def search_streaming(
    tavily,
    platforms,
    days,
    extra_filter,
    depth,
    max_results,
):
    today = date.today()
    month = list(ITALIAN_MONTHS.keys())[today.month - 1]
    month_year = f"{month} {today.year}"

    extra = (extra_filter or "").strip()

    if extra.lower() == "tutti":
        extra = ""

    tasks = []

    for platform in platforms:
        if platform == "Netflix":
            tasks.extend([
                (
                    platform,
                    f"film Netflix Italia catalogo novità {month_year} {extra}".strip(),
                    "general",
                ),
                (
                    platform,
                    f"nuovi film Netflix Italia disponibili questa settimana {extra}".strip(),
                    "news",
                ),
                (
                    platform,
                    f"Netflix Italia nuovi film catalogo usciti {extra}".strip(),
                    "general",
                ),
            ])

        elif platform == "Prime Video":
            tasks.extend([
                (
                    platform,
                    f"film Prime Video Italia catalogo novità {month_year} {extra}".strip(),
                    "general",
                ),
                (
                    platform,
                    f"nuovi film Prime Video Italia disponibili questa settimana {extra}".strip(),
                    "news",
                ),
                (
                    platform,
                    f"Amazon Prime Video Italia film aggiunti catalogo {extra}".strip(),
                    "general",
                ),
            ])

    all_results = []
    errors = []

    progress = st.progress(0)
    status = st.empty()

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {
            executor.submit(
                search_one,
                tavily,
                platform,
                query,
                topic,
                depth,
                max_results,
                days,
            ): (platform, topic)
            for platform, query, topic in tasks
        }

        completed = 0

        for future in as_completed(futures):
            platform, topic = futures[future]

            try:
                all_results.extend(future.result())
            except Exception as exc:
                errors.append(
                    f"{platform} / {topic}: {str(exc)[:200]}"
                )

            completed += 1
            progress.progress(completed / len(futures))
            status.caption(
                f"Ricerca OSINT: {completed}/{len(futures)}"
            )

    progress.empty()
    status.empty()

    unique = {}
    for item in all_results:
        url = item["url"].rstrip("/").lower()
        if url not in unique:
            unique[url] = item
        else:
            old = unique[url]
            if item["content"] not in old["content"]:
                old["content"] += "\n\n" + item["content"]

    sources = list(unique.values())

    sources.sort(
        key=lambda x: str(x.get("published_date") or ""),
        reverse=True,
    )

    for index, src in enumerate(sources, start=1):
        src["id"] = f"S{index:03d}"

    return sources, errors


def build_sources_context(sources, max_chars=24000, per_source_limit=2000):
    chunks = []
    total = 0

    for src in sources:
        block = (
            f"SOURCE ID: {src['id']}\n"
            f"PIATTAFORMA: {src['platform_hint']}\n"
            f"TITOLO: {src['title']}\n"
            f"DATA: {src['published_date']}\n"
            f"URL: {src['url']}\n"
            f"CONTENUTO:\n{src['content'][:per_source_limit]}\n"
        )

        if total + len(block) > max_chars and chunks:
            break

        chunks.append(block)
        total += len(block)

    return "\n\n".join(chunks)


# ============================================================
# AI ANALYSIS
# ============================================================

def make_prompt(sources, platforms, days, extra_filter, max_chars=24000, per_source_limit=2000):
    today = date.today()
    start = today - timedelta(days=days)

    system = f"""
Sei un analista OSINT specializzato nei cataloghi streaming italiani.

DATA ODIERNA: {today.isoformat()}
PERIODO: {start.isoformat()} - {today.isoformat()}
PIATTAFORME: {", ".join(platforms)}
FILTRO: {extra_filter or "Nessuno"}

OBIETTIVO:
Identificare film realmente disponibili in streaming in Italia
nel periodo indicato.

ESCLUDI:
- Serie TV e relativi episodi.
- Trailer e annunci futuri oltre {today.isoformat()}.
- Uscite cinematografiche non streaming.
- Film disponibili soltanto all'estero.
- Film non supportati dalle fonti.

REGOLE:
1. Utilizza esclusivamente le fonti fornite per dimostrare
   titolo, piattaforma e data.
2. Non confondere pubblicazione dell'articolo con uscita streaming.
3. Non inventare date.
4. Associa ogni film agli ID delle fonti pertinenti.
5. Se manca il giorno esatto, lascia release_date_iso vuoto.
6. Se la disponibilità italiana non è dimostrata,
   availability_confirmed deve essere false.
7. Non inventare URL IMDb.
8. Se non hai elementi sufficienti, indica Da verificare.
9. Restituisci soltanto JSON valido.

FORMATO:
{{
 "coverage": "Sintesi della ricerca",
 "movies": [
  {{
   "title": "",
   "platform": "",
   "release_date": "",
   "release_date_iso": "",
   "genre": "",
   "director": "",
   "cast": "",
   "imdb_rating": "",
   "imdb_url": "",
   "description": "",
   "plot": "",
   "date_evidence": "",
   "availability_evidence": "",
   "availability_confirmed": false,
   "source_ids": ["S001"]
  }}
 ]
}}
"""

    context = build_sources_context(
        sources,
        max_chars=max_chars,
        per_source_limit=per_source_limit,
    )

    prompt = (
        "ANALIZZA LE SEGUENTI FONTI OSINT.\n\n"
        + context
        + "\n\nRestituisci esclusivamente il JSON richiesto."
    )

    return system, prompt


def call_compatible(
    base_url,
    api_key,
    model,
    system,
    prompt,
):
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.1,
        "max_tokens": 8192,
        "response_format": {"type": "json_object"},
    }

    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": f"CineRadar/{APP_VERSION}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=100) as response:
            body = json.loads(
                response.read().decode("utf-8")
            )

    except HTTPError as exc:
        detail = exc.read().decode(
            "utf-8",
            errors="replace"
        )[:500]

        raise RuntimeError(
            f"HTTP {exc.code}: {detail}"
        ) from exc

    content = body["choices"][0]["message"]["content"]

    if isinstance(content, list):
        content = "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict)
        )

    if not content:
        raise ValueError("Risposta AI vuota.")

    return extract_json(content)


def call_provider(
    provider,
    model,
    system,
    prompt,
    gemini_client,
    groq_key,
    xai_key,
):
    last_exc = None
    for attempt in range(2):
        try:
            if provider == "Gemini":
                response = gemini_client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system,
                        temperature=0.1,
                        max_output_tokens=16384,
                        response_mime_type="application/json",
                    ),
                )

                if not response.text:
                    raise ValueError("Gemini ha restituito una risposta vuota.")

                return extract_json(response.text)

            if provider == "Groq":
                return call_compatible(
                    "https://api.groq.com/openai/v1",
                    groq_key,
                    model,
                    system,
                    prompt,
                )

            if provider == "Grok":
                return call_compatible(
                    "https://api.x.ai/v1",
                    xai_key,
                    model,
                    system,
                    prompt,
                )

            raise ValueError("Provider non riconosciuto.")

        except Exception as exc:
            last_exc = exc
            msg = str(exc)
            if attempt == 0 and any(code in msg for code in ("429", "503", "UNAVAILABLE")):
                time.sleep(2.5)
                continue
            break

    raise last_exc


def analyze_parallel(
    selected_providers,
    sources,
    platforms,
    days,
    extra_filter,
    gemini_client,
    groq_key,
    xai_key,
):
    # Prepara due payload: compatto per Groq (limite 8k TPM free tier), esteso per Gemini/Grok
    sys_full, prompt_full = make_prompt(
        sources, platforms, days, extra_filter,
        max_chars=28000, per_source_limit=2200,
    )
    sys_compact, prompt_compact = make_prompt(
        sources, platforms, days, extra_filter,
        max_chars=11500, per_source_limit=950,
    )

    results = []
    errors = []

    with ThreadPoolExecutor(
        max_workers=min(3, len(selected_providers))
    ) as executor:
        futures = {}
        for provider, model in selected_providers:
            if provider == "Groq":
                sys_msg, usr_msg = sys_compact, prompt_compact
            else:
                sys_msg, usr_msg = sys_full, prompt_full

            futures[
                executor.submit(
                    call_provider,
                    provider,
                    model,
                    sys_msg,
                    usr_msg,
                    gemini_client,
                    groq_key,
                    xai_key,
                )
            ] = (provider, model)

        for future in as_completed(futures):
            provider, model = futures[future]

            try:
                result = future.result()
                results.append({
                    "provider": provider,
                    "model": model,
                    "data": result,
                })

            except Exception as exc:
                errors.append(
                    f"{provider}/{model}: {str(exc)[:400]}"
                )

    return results, errors


# ============================================================
# CONSENSUS ENGINE
# ============================================================

def consensus_movies(ai_results, sources, days, active_provider_count):
    today = date.today()
    first_day = today - timedelta(days=days)
    required_consensus = min(2, max(1, active_provider_count))

    source_map = {
        src["id"]: src for src in sources
    }

    groups = []

    for result in ai_results:
        provider = result["provider"]

        for movie in result["data"].get("movies", []):
            if not isinstance(movie, dict):
                continue

            title = str(movie.get("title") or "").strip()
            platform = normalize_platform(movie.get("platform"))

            if not title or not platform:
                continue

            matched_group = None
            for grp in groups:
                if grp["platform"] == platform and titles_similar(grp["title"], title):
                    matched_group = grp
                    break

            if matched_group is None:
                matched_group = {
                    "title": title,
                    "platform": platform,
                    "reports": [],
                    "providers": set(),
                    "source_ids": set(),
                }
                groups.append(matched_group)
            elif len(title) < len(matched_group["title"]) and len(title) >= 4:
                # Preferisci il titolo più pulito (senza sottotitoli ridondanti)
                matched_group["title"] = title

            matched_group["reports"].append(movie)
            matched_group["providers"].add(provider)

            ids = movie.get("source_ids") or []
            if isinstance(ids, str):
                ids = [ids]

            for sid in ids:
                if sid in source_map:
                    matched_group["source_ids"].add(sid)

    movies = []
    excluded = 0

    for item in groups:
        reports = item["reports"]
        providers = item["providers"]

        def best_value(field, default=""):
            candidates = [
                str(r.get(field)).strip()
                for r in reports
                if r.get(field) not in (None, "", "Non specificato", "Non indicato")
            ]
            if not candidates:
                return default
            return max(candidates, key=len)

        def best_date():
            for r in reports:
                d = (
                    parse_release_date(r.get("release_date_iso"))
                    or parse_release_date(r.get("release_date"))
                )
                if d:
                    readable = str(r.get("release_date") or "").strip() or d.isoformat()
                    return d, readable
            readable_fallback = best_value("release_date", "Non specificata")
            return None, readable_fallback

        release, readable_date = best_date()

        if release and not (first_day <= release <= today):
            excluded += 1
            continue

        source_ids = sorted(item["source_ids"])
        evidence_date = best_value("date_evidence")
        evidence_availability = best_value("availability_evidence")

        # Controllo documentale normalizzato su tutte le varianti di titolo estratte
        candidate_titles = {
            clean_for_match(item["title"]),
            *(clean_for_match(r.get("title")) for r in reports if r.get("title")),
        }
        candidate_titles.discard("")

        title_supported = False
        for sid in source_ids:
            src = source_map[sid]
            searchable = clean_for_match(
                str(src.get("title", "")) + " " + str(src.get("content", ""))
            )
            if any(ct in searchable for ct in candidate_titles):
                title_supported = True
                break

        availability_confirmed = any(
            report.get("availability_confirmed") is True
            for report in reports
        )

        if (
            len(providers) >= required_consensus
            and release is not None
            and source_ids
            and title_supported
            and evidence_date
            and evidence_availability
            and availability_confirmed
        ):
            status = "Verificato"

        elif (
            source_ids
            and title_supported
            and (release or evidence_date)
        ):
            status = "Probabile"

        else:
            status = "Da verificare"

        imdb_url = ""
        for r in reports:
            candidate_url = str(r.get("imdb_url") or "").strip()
            if valid_imdb_url(candidate_url):
                imdb_url = candidate_url
                break

        movies.append({
            "title": item["title"],
            "platform": item["platform"],
            "release_date": readable_date,
            "release_date_iso": release.isoformat() if release else "",
            "status": status,
            "providers": sorted(providers),
            "provider_count": len(providers),
            "genre": best_value("genre", "Non specificato"),
            "director": best_value("director", "Non specificato"),
            "cast": best_value("cast", "Non specificato"),
            "imdb_rating": best_value("imdb_rating", "Non indicato"),
            "imdb_url": imdb_url,
            "poster_url": "",
            "description": best_value("description"),
            "plot": best_value("plot"),
            "date_evidence": evidence_date,
            "availability_evidence": evidence_availability,
            "source_ids": source_ids,
            "is_new": False,
        })

    order = {
        "Verificato": 0,
        "Probabile": 1,
        "Da verificare": 2,
    }

    # Ordina per stato, poi per data ISO decrescente (più recenti prima), poi alfabetico
    movies.sort(
        key=lambda m: (
            order[m["status"]],
            -(int(m["release_date_iso"].replace("-", "")) if m["release_date_iso"] else 0),
            m["title"].lower(),
        )
    )

    return movies, excluded


# ============================================================
# SOURCE QUALITY
# ============================================================

def source_statistics(sources):
    domains = {}

    for src in sources:
        domain = urlparse(src["url"]).netloc.lower()
        domains[domain] = domains.get(domain, 0) + 1

    return {
        "domains": domains,
        "unique_domains": len(domains),
        "sources": len(sources),
    }


# ============================================================
# MOVIE DISPLAY
# ============================================================

def render_movie(movie, sources, index):
    platform_class = (
        "cr-netflix"
        if movie["platform"] == "Netflix"
        else "cr-prime"
    )

    status_class = {
        "Verificato": "cr-confirmed",
        "Probabile": "cr-probable",
        "Da verificare": "cr-review",
    }[movie["status"]]

    new_badge = (
        '<span class="cr-tag cr-new">NUOVO</span>'
        if movie.get("is_new")
        else ""
    )

    poster_html = (
        f'<img class="cr-poster" src="{safe_text(movie["poster_url"])}" alt="Poster">'
        if movie.get("poster_url")
        else ""
    )

    st.markdown(
        f"""
        <div class="cr-card">
            <div class="cr-card-flex">
                {poster_html}
                <div style="flex:1;">
                    <span class="cr-tag {platform_class}">
                        {safe_text(movie['platform'].upper())}
                    </span>
                    <span class="cr-tag {status_class}">
                        {safe_text(movie['status'].upper())}
                    </span>
                    {new_badge}
                    <div class="cr-film-title">
                        {index:02d} / {safe_text(movie['title'])}
                    </div>
                    <div class="cr-meta">
                        USCITA: {safe_text(movie['release_date'])}
                        &nbsp; | &nbsp;
                        GENERE: {safe_text(movie['genre'])}
                        &nbsp; | &nbsp;
                        IMDb: {safe_text(movie['imdb_rating'])}
                        &nbsp; | &nbsp;
                        MODELLI: {movie['provider_count']}
                    </div>
                    <div class="cr-description">
                        {safe_text(movie['description'])}
                    </div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.expander("DETTAGLI E PROVE DOCUMENTALI"):
        col1, col2 = st.columns(2)

        with col1:
            st.markdown("**Regista**")
            st.write(movie["director"])

            st.markdown("**Cast**")
            st.write(movie["cast"])

        with col2:
            st.markdown("**Modelli concordanti**")
            st.write(", ".join(movie["providers"]))

            st.markdown("**Data ISO**")
            st.write(movie["release_date_iso"] or "Non disponibile")

        st.markdown("**Trama**")
        st.write(movie["plot"] or "Non disponibile.")

        st.markdown("**Evidenza data**")
        st.write(movie["date_evidence"] or "Non disponibile.")

        st.markdown("**Evidenza disponibilità Italia**")
        st.write(
            movie["availability_evidence"] or "Non disponibile."
        )

        imdb = movie["imdb_url"] or imdb_search(movie["title"])

        label = (
            "Apri scheda IMDb"
            if movie["imdb_url"]
            else "Cerca su IMDb"
        )

        st.markdown(f"[{label}]({imdb})")

        st.markdown("**Fonti associate**")

        ids = set(movie["source_ids"])
        associated = [
            src for src in sources
            if src["id"] in ids
        ]

        if associated:
            for src in associated:
                st.markdown(
                    f"- [{src['id']} — "
                    f"{safe_md_label(src['title'])}]({src['url']})"
                )
        else:
            st.warning("Nessuna fonte associata.")


# ============================================================
# INITIALIZATION
# ============================================================

if "scan_data" not in st.session_state:
    st.session_state.scan_data = None

try:
    gemini_key = st.secrets.get("GEMINI_API_KEY", "").strip()
    groq_key = st.secrets.get("GROQ_API_KEY", "").strip()
    xai_key = st.secrets.get("XAI_API_KEY", "").strip()
    tavily_key = st.secrets.get("TAVILY_API_KEY", "").strip()
    tmdb_key = st.secrets.get("TMDB_API_KEY", "").strip()

except Exception:
    gemini_key = ""
    groq_key = ""
    xai_key = ""
    tavily_key = ""
    tmdb_key = ""

if not tavily_key:
    st.error("Manca TAVILY_API_KEY nei Secrets.")
    st.stop()

if not any([gemini_key, groq_key, xai_key]):
    st.error("Configura almeno una chiave AI nei Secrets.")
    st.stop()

try:
    init_database()
    gemini_client, tavily_client = get_clients(
        gemini_key,
        tavily_key,
    )
except Exception as exc:
    st.error(f"Inizializzazione fallita: {exc}")
    st.stop()


# ============================================================
# SIDEBAR
# ============================================================

st.sidebar.markdown("## CINERADAR")
st.sidebar.caption(f"INTELLIGENCE PRO / VERSION {APP_VERSION}")
st.sidebar.divider()

selected_platforms = st.sidebar.multiselect(
    "PIATTAFORME",
    PLATFORMS,
    default=PLATFORMS,
)

days_window = st.sidebar.slider(
    "FINESTRA TEMPORALE",
    1,
    30,
    7,
)

extra_filter = st.sidebar.text_input(
    "FILTRO TEMATICO",
    placeholder="Thriller, azione, horror...",
)

search_depth = st.sidebar.selectbox(
    "PROFONDITÀ RICERCA",
    ["basic", "advanced"],
    index=1,
)

max_results = st.sidebar.slider(
    "RISULTATI PER RICERCA",
    5,
    20,
    12,
)

st.sidebar.divider()
st.sidebar.markdown("### MOTORI AI")

selected_providers = []

if gemini_key:
    gemini_model = st.sidebar.selectbox(
        "Gemini",
        GEMINI_MODELS,
        index=0,
    )
    if st.sidebar.checkbox("Attiva Gemini", value=True):
        selected_providers.append(("Gemini", gemini_model))

if groq_key:
    groq_model = st.sidebar.selectbox(
        "Groq",
        GROQ_MODELS,
        index=0,
    )
    if st.sidebar.checkbox("Attiva Groq", value=True):
        selected_providers.append(("Groq", groq_model))

if xai_key:
    xai_model = st.sidebar.selectbox(
        "Grok",
        XAI_MODELS,
        index=0,
    )
    if st.sidebar.checkbox("Attiva Grok", value=True):
        selected_providers.append(("Grok", xai_model))

st.sidebar.divider()

scan_button = st.sidebar.button(
    "AVVIA SCANSIONE",
    type="primary",
    use_container_width=True,
    disabled=(
        not selected_platforms
        or not selected_providers
    ),
)

if st.sidebar.button(
    "RESET RISULTATI",
    use_container_width=True,
):
    st.session_state.scan_data = None
    st.rerun()

tmdb_status = "TMDB Attivo" if tmdb_key else "TMDB Off"
st.sidebar.caption(
    f"Tavily OSINT / Multi-Agent AI / Consensus / {tmdb_status}"
)


# ============================================================
# HEADER
# ============================================================

st.markdown(f"""
<div class="cr-header">
    <div class="cr-brand">CINERADAR / INTELLIGENCE UNIT</div>
    <div class="cr-title">
        STREAMING RADAR<span style="color:#f0445c">.</span>
    </div>
    <div class="cr-subtitle">
        ITALIAN STREAMING MONITORING
        / NETFLIX + PRIME VIDEO
        / MULTI-AGENT OSINT ENGINE {APP_VERSION}
    </div>
</div>
""", unsafe_allow_html=True)

st.markdown(
    f'<div class="cr-mono">SYSTEM STATUS / ONLINE / ITALY REGION / {tmdb_status.upper()}</div>',
    unsafe_allow_html=True,
)


# ============================================================
# SCAN EXECUTION
# ============================================================

if scan_button:
    started = time.perf_counter()

    with st.status(
        "Avvio motore Intelligence Pro...",
        expanded=True,
    ) as status:

        st.write("01 / Raccolta fonti Tavily")

        sources, search_errors = search_streaming(
            tavily_client,
            selected_platforms,
            days_window,
            extra_filter,
            search_depth,
            max_results,
        )

        st.write(f"Fonti uniche: {len(sources)}")

        for error in search_errors:
            st.warning(error)

        if not sources:
            status.update(
                label="Ricerca senza risultati",
                state="error",
            )
            st.error(
                "Nessuna fonte recuperata. "
                "Controlla Tavily o modifica i parametri."
            )

        else:
            st.write(
                "02 / Analisi parallela: "
                + ", ".join(p for p, _ in selected_providers)
            )

            ai_results, ai_errors = analyze_parallel(
                selected_providers,
                sources,
                selected_platforms,
                days_window,
                extra_filter,
                gemini_client,
                groq_key,
                xai_key,
            )

            for error in ai_errors:
                st.warning(error)

            if not ai_results:
                status.update(
                    label="Tutti i modelli hanno fallito",
                    state="error",
                )
                st.error("\n".join(ai_errors))

            else:
                st.write("03 / Consensus engine & deduplicazione")

                movies, excluded = consensus_movies(
                    ai_results,
                    sources,
                    days_window,
                    len(ai_results),
                )

                if tmdb_key and movies:
                    st.write("04 / Arricchimento metadati TMDB")
                    movies = enrich_movies_with_tmdb(movies, tmdb_key)

                movies = tag_and_update_seen_movies(movies)

                elapsed = round(
                    time.perf_counter() - started,
                    2,
                )

                used_models = ", ".join(
                    f"{r['provider']}:{r['model']}"
                    for r in ai_results
                )

                data = {
                    "timestamp": datetime.now().strftime(
                        "%d/%m/%Y %H:%M:%S"
                    ),
                    "model": used_models,
                    "days": days_window,
                    "platforms": selected_platforms,
                    "coverage": "; ".join(
                        str(r["data"].get("coverage", ""))
                        for r in ai_results
                        if r["data"].get("coverage")
                    ),
                    "movies": movies,
                    "sources": sources,
                    "excluded": excluded,
                    "elapsed": elapsed,
                    "errors": search_errors + ai_errors,
                    "ai_results": [
                        {
                            "provider": r["provider"],
                            "model": r["model"],
                            "movie_count": len(
                                r["data"].get("movies", [])
                            ),
                        }
                        for r in ai_results
                    ],
                }

                try:
                    save_scan(data)
                    st.session_state.scan_data = data

                    status.update(
                        label=(
                            f"Scansione completata "
                            f"in {elapsed} secondi"
                        ),
                        state="complete",
                    )

                except Exception as exc:
                    st.error(
                        f"Risultati elaborati ma archivio non aggiornato: {exc}"
                    )
                    st.session_state.scan_data = data


# ============================================================
# DASHBOARD
# ============================================================

data = st.session_state.scan_data

if data:

    movies = data["movies"]
    sources = data["sources"]

    verified = sum(
        m["status"] == "Verificato"
        for m in movies
    )

    probable = sum(
        m["status"] == "Probabile"
        for m in movies
    )

    review = sum(
        m["status"] == "Da verificare"
        for m in movies
    )

    netflix = sum(
        m["platform"] == "Netflix"
        for m in movies
    )

    prime = sum(
        m["platform"] == "Prime Video"
        for m in movies
    )

    new_count = sum(
        bool(m.get("is_new"))
        for m in movies
    )

    st.divider()
    st.markdown("### INTELLIGENCE OVERVIEW")

    c1, c2, c3, c4, c5, c6 = st.columns(6)

    c1.metric("FILM INDIVIDUATI", len(movies))
    c2.metric("NUOVI", new_count)
    c3.metric("VERIFICATI", verified)
    c4.metric("PROBABILI", probable)
    c5.metric("NETFLIX", netflix)
    c6.metric("PRIME VIDEO", prime)

    st.markdown("### SCAN METRICS")

    a, b, c, d = st.columns(4)

    a.metric("FONTI", len(sources))
    b.metric("ESCLUSI", data["excluded"])
    c.metric("DA VERIFICARE", review)
    d.metric("TEMPO", f"{data['elapsed']} s")

    if data["coverage"]:
        st.info(data["coverage"])

    st.markdown(
        f"""
        <div class="cr-mono">
        LAST SCAN: {safe_text(data['timestamp'])}
        / MODEL: {safe_text(data['model'])}
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab_movies, tab_table, tab_sources, tab_history, tab_export = st.tabs([
        "FILM DATABASE",
        "DATA TABLE",
        "SOURCE INTELLIGENCE",
        "ARCHIVIO STORICO",
        "EXPORT CENTER",
    ])

    # --------------------------------------------------------
    # FILM DATABASE
    # --------------------------------------------------------

    with tab_movies:

        f1, f2, f3, f4 = st.columns([1, 1, 1.4, 0.8])

        with f1:
            platform_filter = st.selectbox(
                "Piattaforma",
                ["Tutte"] + PLATFORMS,
            )

        with f2:
            status_filter = st.selectbox(
                "Attendibilità",
                [
                    "Tutte",
                    "Verificato",
                    "Probabile",
                    "Da verificare",
                ],
            )

        with f3:
            search_text = st.text_input(
                "Cerca film",
                placeholder="Titolo, genere, regista...",
            )

        with f4:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            only_new = st.checkbox("Solo nuovi")

        filtered = movies

        if platform_filter != "Tutte":
            filtered = [
                m for m in filtered
                if m["platform"] == platform_filter
            ]

        if status_filter != "Tutte":
            filtered = [
                m for m in filtered
                if m["status"] == status_filter
            ]

        if only_new:
            filtered = [
                m for m in filtered
                if m.get("is_new")
            ]

        if search_text:
            term = search_text.lower()

            filtered = [
                m for m in filtered
                if term in (
                    m["title"] + " "
                    + str(m["genre"]) + " "
                    + str(m["director"])
                ).lower()
            ]

        st.caption(
            f"{len(filtered)} film visualizzati su {len(movies)}"
        )

        if not filtered:
            st.warning("Nessun film corrisponde ai filtri.")

        for index, movie in enumerate(filtered, 1):
            render_movie(movie, sources, index)

    # --------------------------------------------------------
    # DATA TABLE
    # --------------------------------------------------------

    with tab_table:

        if movies:
            df = pd.DataFrame(movies)

            columns = [
                "title",
                "platform",
                "release_date",
                "status",
                "is_new",
                "genre",
                "director",
                "imdb_rating",
                "provider_count",
            ]

            st.dataframe(
                df[columns],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("Nessun film individuato.")

    # --------------------------------------------------------
    # SOURCES
    # --------------------------------------------------------

    with tab_sources:

        st.markdown("### FONTI OSINT")

        stats = source_statistics(sources)

        x, y = st.columns(2)
        x.metric("Fonti uniche", stats["sources"])
        y.metric("Domini distinti", stats["unique_domains"])

        for src in sources:

            with st.expander(
                f"{src['id']} — {safe_md_label(src['title'])}"
            ):
                st.write(
                    "**Piattaforma ricercata:**",
                    src["platform_hint"],
                )

                st.write(
                    "**Pubblicazione:**",
                    src["published_date"] or "N/D",
                )

                st.write(
                    "**Rilevanza Tavily:**",
                    src["score"],
                )

                st.markdown(
                    f"[APRI FONTE ORIGINALE]({src['url']})"
                )

                st.write(
                    (src["content"] or "")[:3000]
                )

        st.markdown("### DOMINI RACCOLTI")

        domain_df = pd.DataFrame(
            [
                {"Dominio": domain, "Fonti": count}
                for domain, count in stats["domains"].items()
            ]
        )

        if not domain_df.empty:
            st.dataframe(
                domain_df,
                use_container_width=True,
                hide_index=True,
            )

    # --------------------------------------------------------
    # HISTORY
    # --------------------------------------------------------

    with tab_history:

        st.markdown("### ARCHIVIO DELLE SCANSIONI")

        history = get_history()

        if history:
            history_df = pd.DataFrame(history)

            st.dataframe(
                history_df,
                use_container_width=True,
                hide_index=True,
            )

            scan_options = {
                f"ID {row['id']} | {row['timestamp']} | "
                f"{row['movie_count']} film": row["id"]
                for row in history
            }

            selected_scan = st.selectbox(
                "Carica una scansione precedente",
                list(scan_options.keys()),
            )

            if st.button("CARICA SCANSIONE"):
                previous = get_scan(
                    scan_options[selected_scan]
                )

                if previous:
                    st.session_state.scan_data = previous
                    st.rerun()

            if st.button(
                "CANCELLA INTERO ARCHIVIO",
                type="secondary",
            ):
                delete_history()
                st.success("Archivio cancellato.")
                st.rerun()

        else:
            st.info("Non sono ancora presenti scansioni archiviate.")

    # --------------------------------------------------------
    # EXPORT
    # --------------------------------------------------------

    with tab_export:

        st.markdown("### EXPORT CENTER")

        export_payload = {
            "application": "CineRadar",
            "version": APP_VERSION,
            **data,
        }

        json_data = json.dumps(
            export_payload,
            ensure_ascii=False,
            indent=2,
        )

        columns = [
            "title",
            "platform",
            "release_date",
            "status",
            "is_new",
            "genre",
            "director",
            "imdb_rating",
            "provider_count",
        ]

        csv_df = (
            pd.DataFrame(movies)[columns]
            if movies
            else pd.DataFrame(columns=columns)
        )

        csv_data = csv_df.to_csv(
            index=False
        ).encode("utf-8-sig")

        c1, c2 = st.columns(2)

        with c1:
            st.download_button(
                "SCARICA REPORT JSON",
                data=json_data,
                file_name="CineRadar_7_1_report.json",
                mime="application/json",
                use_container_width=True,
            )

        with c2:
            st.download_button(
                "SCARICA DATABASE CSV",
                data=csv_data,
                file_name="CineRadar_7_1_movies.csv",
                mime="text/csv",
                use_container_width=True,
            )

else:

    st.divider()
    st.markdown("### RADAR IN ATTESA DI SCANSIONE")

    c1, c2, c3 = st.columns(3)

    with c1:
        st.markdown("""
        <div class="cr-card">
            <div class="cr-brand">01 / DISCOVERY</div>
            <div class="cr-film-title">Tavily OSINT</div>
            <div class="cr-description">
                Raccolta parallela di fonti, cataloghi e notizie
                sullo streaming italiano.
            </div>
        </div>
        """, unsafe_allow_html=True)

    with c2:
        st.markdown("""
        <div class="cr-card">
            <div class="cr-brand">02 / MULTI-AGENT</div>
            <div class="cr-film-title">AI Intelligence</div>
            <div class="cr-description">
                Analisi parallela Gemini, Groq e Grok con budget
                token ottimizzato per ciascun modello.
            </div>
        </div>
        """, unsafe_allow_html=True)

    with c3:
        st.markdown("""
        <div class="cr-card">
            <div class="cr-brand">03 / VALIDATION</div>
            <div class="cr-film-title">Consensus + TMDB</div>
            <div class="cr-description">
                Fuzzy matching, controllo date, metadati TMDB
                in cache e tracciamento titoli nuovi.
            </div>
        </div>
        """, unsafe_allow_html=True)

    st.info(
        "Configura i motori AI nella barra laterale "
        "e avvia la scansione."
    )


# ============================================================
# FOOTER
# ============================================================

st.markdown(f"""
<div class="cr-footer">
    CINERADAR {APP_VERSION} // INTELLIGENCE PRO
    <br>
    TAVILY OSINT / MULTI-AGENT AI / CONSENSUS ENGINE / TMDB CACHE
    <br>
    STREAMING ITALIA / SQLITE ARCHIVE / DATA VALIDATION
    <br>
    SOURCE AVAILABILITY AND MODEL OUTPUTS REQUIRE
    INDEPENDENT DOCUMENTARY VERIFICATION.
</div>
""", unsafe_allow_html=True)
