
import html
import json
import re
import sqlite3
import time
import urllib.request

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher
from urllib.error import HTTPError
from urllib.parse import quote_plus, urlparse

import pandas as pd
import streamlit as st
from google import genai
from google.genai import types
from tavily import TavilyClient


# ============================================================
# CINERADAR 7.2 - INTELLIGENCE PRO
# ============================================================

APP_VERSION = "7.2"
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
    "grok-4.7",
    "grok-4.3",
]

PLATFORMS = ["Netflix", "Prime Video"]

ITALIAN_MONTHS = {
    "gennaio": 1, "febbraio": 2, "marzo": 3,
    "aprile": 4, "maggio": 5, "giugno": 6,
    "luglio": 7, "agosto": 8, "settembre": 9,
    "ottobre": 10, "novembre": 11, "dicembre": 12,
}

st.set_page_config(
    page_title="CineRadar 7.2 | Intelligence Pro",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ============================================================
# GRAFICA
# ============================================================

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');

:root {
    --bg: #080d15;
    --panel: #111a28;
    --border: #29394e;
    --red: #f0445c;
    --text: #edf3fa;
    --muted: #91a1b5;
}

html, body, [class*="css"] {
    font-family: 'Manrope', sans-serif;
}

.stApp {
    background: radial-gradient(ellipse at 85% 0%, #202e45 0%, transparent 36%), var(--bg);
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
        CREATE TABLE IF NOT EXISTS seen_movies (
            title_norm TEXT NOT NULL,
            platform TEXT NOT NULL,
            first_seen TEXT NOT NULL,
            PRIMARY KEY(title_norm, platform)
        )
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS tmdb_cache (
            title_norm TEXT PRIMARY KEY,
            payload TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """)

        conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_scans_timestamp
        ON scans(timestamp)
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


def get_history(limit=30):
    with db_connect() as conn:
        rows = conn.execute("""
        SELECT id, timestamp, model, movie_count,
               source_count, elapsed
        FROM scans
        ORDER BY id DESC LIMIT ?
        """, (limit,)).fetchall()

    return [dict(row) for row in rows]


def get_scan(scan_id):
    with db_connect() as conn:
        row = conn.execute(
            "SELECT payload FROM scans WHERE id=?",
            (scan_id,)
        ).fetchone()

    return json.loads(row["payload"]) if row else None


def delete_history():
    with db_connect() as conn:
        conn.execute("DELETE FROM scans")
        conn.execute("DELETE FROM seen_movies")

        conn.execute("""
        DELETE FROM sqlite_sequence
        WHERE name='scans'
        """)


# ============================================================
# CLIENT API
# ============================================================

@st.cache_resource
def get_clients(gemini_key, tavily_key):

    gemini = None

    if gemini_key:
        gemini = genai.Client(
            api_key=gemini_key,
            http_options=types.HttpOptions(timeout=90000),
        )

    tavily = TavilyClient(api_key=tavily_key)

    return gemini, tavily


# ============================================================
# UTILITY
# ============================================================

def normalize_title(value):
    text = str(value or "").lower()
    return re.sub(r"[^a-z0-9]", "", text)


def clean_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def normalize_platform(value):
    text = str(value or "").lower()

    if "netflix" in text:
        return "Netflix"

    if "prime" in text or "amazon" in text:
        return "Prime Video"

    return ""


def titles_similar(a, b):

    a = normalize_title(a)
    b = normalize_title(b)

    if not a or not b:
        return False

    if a == b:
        return True

    if min(len(a), len(b)) >= 6:
        if a in b or b in a:
            return True

    return SequenceMatcher(None, a, b).ratio() >= 0.84


def safe_text(value):
    return html.escape(str(value or ""))


def safe_md_label(value):
    return str(value or "").replace("[", "(").replace("]", ")")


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
                int(match.group(1))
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
                    int(match.group(1))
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
            raise ValueError("JSON AI non valido.")

        result = json.loads(cleaned[start:end + 1])

    if not isinstance(result, dict):
        raise ValueError("La risposta AI non è un oggetto JSON.")

    return result


# ============================================================
# TMDB
# ============================================================

def tmdb_request(endpoint, key):

    url = f"https://api.themoviedb.org/3{endpoint}"

    headers = {
        "Accept": "application/json",
        "User-Agent": f"CineRadar/{APP_VERSION}",
    }

    if len(key) > 45:
        headers["Authorization"] = f"Bearer {key}"
    else:
        separator = "&" if "?" in url else "?"
        url += f"{separator}api_key={quote_plus(key)}"

    request = urllib.request.Request(
        url,
        headers=headers,
        method="GET"
    )

    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_tmdb_metadata(title, key):

    norm = normalize_title(title)

    if not norm or not key:
        return None

    with db_connect() as conn:
        cached = conn.execute(
            "SELECT payload FROM tmdb_cache WHERE title_norm=?",
            (norm,)
        ).fetchone()

    if cached:
        return json.loads(cached["payload"])

    try:

        search = tmdb_request(
            f"/search/movie?query={quote_plus(title)}"
            "&language=it-IT&include_adult=false",
            key
        )

        results = search.get("results", [])

        if not results:
            return None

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
            f"/movie/{movie_id}?language=it-IT"
            "&append_to_response=credits,external_ids",
            key
        )

        credits = details.get("credits") or {}

        directors = [
            p["name"]
            for p in credits.get("crew", [])
            if p.get("job") == "Director" and p.get("name")
        ]

        cast = [
            p["name"]
            for p in credits.get("cast", [])[:5]
            if p.get("name")
        ]

        genres = [
            g["name"]
            for g in details.get("genres", [])
            if g.get("name")
        ]

        ext = details.get("external_ids") or {}
        imdb_id = ext.get("imdb_id") or ""
        poster = details.get("poster_path") or ""

        vote = details.get("vote_average")

        meta = {
            "director": ", ".join(directors),
            "cast": ", ".join(cast),
            "genre": ", ".join(genres),
            "rating": f"{vote:.1f}/10 (TMDB)" if vote else "",
            "imdb_url": (
                f"https://www.imdb.com/title/{imdb_id}/"
                if imdb_id else ""
            ),
            "poster_url": (
                f"https://image.tmdb.org/t/p/w342{poster}"
                if poster else ""
            ),
            "overview": details.get("overview", ""),
        }

        with db_connect() as conn:
            conn.execute("""
            INSERT OR REPLACE INTO tmdb_cache
            (title_norm, payload, updated_at)
            VALUES (?, ?, ?)
            """, (
                norm,
                json.dumps(meta, ensure_ascii=False),
                date.today().isoformat()
            ))

        return meta

    except Exception:
        return None


def enrich_movies(movies, key):

    if not key:
        return movies

    targets = [
        m for m in movies
        if m["status"] in ("Verificato", "Probabile")
    ]

    with ThreadPoolExecutor(max_workers=4) as executor:

        futures = {
            executor.submit(
                fetch_tmdb_metadata,
                movie["title"],
                key
            ): movie
            for movie in targets
        }

        for future in as_completed(futures):

            movie = futures[future]

            try:
                meta = future.result()
            except Exception:
                continue

            if not meta:
                continue

            for field in ("director", "cast", "genre"):

                if (
                    meta.get(field)
                    and movie[field] == "Non specificato"
                ):
                    movie[field] = meta[field]

            if meta.get("rating") and movie["imdb_rating"] == "Non indicato":
                movie["imdb_rating"] = meta["rating"]

            if meta.get("poster_url"):
                movie["poster_url"] = meta["poster_url"]

            if meta.get("imdb_url") and not movie["imdb_url"]:
                movie["imdb_url"] = meta["imdb_url"]

            if meta.get("overview"):

                if not movie["plot"]:
                    movie["plot"] = meta["overview"]

                if not movie["description"]:
                    movie["description"] = meta["overview"][:220]

    return movies


# ============================================================
# TAVILY OSINT
# ============================================================

def clean_source_text(raw):

    if not raw:
        return ""

    noise = (
        "accetta i cookie",
        "informativa sulla privacy",
        "gestisci consenso",
        "tutti i diritti riservati",
        "iscriviti alla newsletter",
    )

    lines = []
    seen = set()

    for line in str(raw).splitlines():

        line = clean_text(line)

        if len(line) < 25:
            continue

        if any(x in line.lower() for x in noise):
            continue

        if line not in seen:
            seen.add(line)
            lines.append(line)

    return "\n".join(lines)


def search_one(tavily, platform, query, topic, depth, maximum, days):

    kwargs = {
        "query": query,
        "topic": topic,
        "search_depth": depth,
        "max_results": maximum,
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
                if raw else content
            ),
            "score": item.get("score", 0),
        })

    return results


def search_streaming(tavily, platforms, days, extra, depth, maximum):

    today = date.today()

    month = list(ITALIAN_MONTHS.keys())[today.month - 1]

    month_year = f"{month} {today.year}"

    extra = (extra or "").strip()

    if extra.lower() == "tutti":
        extra = ""

    tasks = []

    for platform in platforms:

        if platform == "Netflix":

            tasks.extend([
                (
                    platform,
                    f"film Netflix Italia catalogo novità {month_year} {extra}",
                    "general"
                ),
                (
                    platform,
                    f"nuovi film Netflix Italia disponibili questa settimana {extra}",
                    "news"
                ),
                (
                    platform,
                    f"Netflix Italia nuovi film catalogo usciti {extra}",
                    "general"
                ),
            ])

        elif platform == "Prime Video":

            tasks.extend([
                (
                    platform,
                    f"film Prime Video Italia catalogo novità {month_year} {extra}",
                    "general"
                ),
                (
                    platform,
                    f"nuovi film Prime Video Italia disponibili questa settimana {extra}",
                    "news"
                ),
                (
                    platform,
                    f"Amazon Prime Video Italia film aggiunti catalogo {extra}",
                    "general"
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
                maximum,
                days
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
                    f"{platform}/{topic}: {str(exc)[:200]}"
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

        elif item["content"] not in unique[url]["content"]:
            unique[url]["content"] += "\n\n" + item["content"]

    sources = list(unique.values())

    sources.sort(
        key=lambda x: str(x.get("published_date") or ""),
        reverse=True
    )

    for i, source in enumerate(sources, 1):
        source["id"] = f"S{i:03d}"

    return sources, errors


# ============================================================
# PROMPT AI
# ============================================================

def make_prompt(sources, platforms, days, extra, compact=False):

    today = date.today()

    start = today - timedelta(days=days)

    max_chars = 11500 if compact else 28000

    per_source = 950 if compact else 2200

    chunks = []
    total = 0

    for source in sources:

        block = f"""
SOURCE ID: {source['id']}
PIATTAFORMA: {source['platform_hint']}
TITOLO: {source['title']}
DATA: {source['published_date']}
URL: {source['url']}
CONTENUTO:
{source['content'][:per_source]}
"""

        if total + len(block) > max_chars and chunks:
            break

        chunks.append(block)
        total += len(block)

    context = "\n\n".join(chunks)

    system = f"""
Sei un analista OSINT specializzato nei cataloghi
streaming italiani.

DATA ODIERNA: {today.isoformat()}

PERIODO: {start.isoformat()} - {today.isoformat()}

PIATTAFORME: {", ".join(platforms)}

FILTRO: {extra or "Nessuno"}

OBIETTIVO:
Identificare film realmente disponibili in streaming
in Italia nel periodo indicato.

ESCLUDI:
- Serie TV ed episodi.
- Trailer.
- Annunci futuri.
- Uscite esclusivamente cinematografiche.
- Uscite esclusivamente estere.
- Film non supportati dalle fonti.

REGOLE:
1. Usa esclusivamente le fonti fornite.
2. Non inventare date.
3. Non confondere data articolo e data uscita.
4. Associa ogni film agli ID fonte pertinenti.
5. Se manca il giorno esatto lascia release_date_iso vuoto.
6. Se la disponibilità italiana non è dimostrata,
   availability_confirmed deve essere false.
7. Non inventare URL IMDb.
8. Non considerare TMDB prova della disponibilità streaming.
9. Restituisci esclusivamente JSON valido.

FORMATO:

{{
 "coverage": "Sintesi ricerca",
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

    prompt = (
        "ANALIZZA LE SEGUENTI FONTI OSINT.\n\n"
        + context
        + "\n\nRestituisci esclusivamente il JSON richiesto."
    )

    return system, prompt


# ============================================================
# API COMPATIBILI OPENAI
# ============================================================

def call_compatible(base_url, key, model, system, prompt):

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

    def send(data):

        request = urllib.request.Request(
            base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(data).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
                "User-Agent": f"CineRadar/{APP_VERSION}",
            },
            method="POST"
        )

        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(
                response.read().decode("utf-8")
            )

    try:
        body = send(payload)

    except HTTPError as exc:

        detail = exc.read().decode(
            "utf-8",
            errors="replace"
        )[:500]

        # Fallback per provider che non accettano JSON mode.
        if exc.code in (400, 422):

            payload.pop("response_format", None)

            try:
                body = send(payload)

            except Exception as second_exc:
                raise RuntimeError(
                    f"Errore API {exc.code}: {detail} | "
                    f"Fallback: {str(second_exc)[:250]}"
                ) from second_exc

        else:
            raise RuntimeError(
                f"HTTP {exc.code}: {detail}"
            ) from exc

    choices = body.get("choices") or []

    if not choices:
        raise ValueError("API senza risultati.")

    content = (
        choices[0]
        .get("message", {})
        .get("content", "")
    )

    if isinstance(content, list):
        content = "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict)
        )

    if not content:
        raise ValueError("Risposta AI vuota.")

    return extract_json(content)


# ============================================================
# MULTI PROVIDER
# ============================================================

def call_provider(
    provider,
    model,
    system,
    prompt,
    gemini_client,
    groq_key,
    xai_key
):

    last_error = None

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
                    )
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
                    prompt
                )

            if provider == "Grok":

                return call_compatible(
                    "https://api.x.ai/v1",
                    xai_key,
                    model,
                    system,
                    prompt
                )

            raise ValueError("Provider non riconosciuto.")

        except Exception as exc:

            last_error = exc

            message = str(exc).lower()

            retryable = any(
                code in message
                for code in (
                    "429",
                    "503",
                    "unavailable",
                    "timeout",
                    "temporarily"
                )
            )

            if attempt == 0 and retryable:
                time.sleep(2.5)
                continue

            break

    raise RuntimeError(str(last_error))


def analyze_parallel(
    providers,
    sources,
    platforms,
    days,
    extra,
    gemini_client,
    groq_key,
    xai_key
):

    full_system, full_prompt = make_prompt(
        sources, platforms, days, extra, False
    )

    compact_system, compact_prompt = make_prompt(
        sources, platforms, days, extra, True
    )

    results = []
    errors = []

    with ThreadPoolExecutor(
        max_workers=min(3, len(providers))
    ) as executor:

        futures = {}

        for provider, model in providers:

            if provider == "Groq":
                system, prompt = compact_system, compact_prompt
            else:
                system, prompt = full_system, full_prompt

            future = executor.submit(
                call_provider,
                provider,
                model,
                system,
                prompt,
                gemini_client,
                groq_key,
                xai_key
            )

            futures[future] = (provider, model)

        for future in as_completed(futures):

            provider, model = futures[future]

            try:

                results.append({
                    "provider": provider,
                    "model": model,
                    "data": future.result()
                })

            except Exception as exc:

                errors.append(
                    f"{provider}/{model}: {str(exc)[:400]}"
                )

    return results, errors


# ============================================================
# CONSENSUS ENGINE
# ============================================================

def consensus_movies(ai_results, sources, days, active_count):

    today = date.today()

    first_day = today - timedelta(days=days)

    required = min(2, max(1, active_count))

    source_map = {
        source["id"]: source
        for source in sources
    }

    groups = []

    for result in ai_results:

        provider = result["provider"]

        for movie in result["data"].get("movies", []):

            if not isinstance(movie, dict):
                continue

            title = clean_text(movie.get("title"))

            platform = normalize_platform(
                movie.get("platform")
            )

            if not title or not platform:
                continue

            group = None

            for candidate in groups:

                if (
                    candidate["platform"] == platform
                    and titles_similar(candidate["title"], title)
                ):
                    group = candidate
                    break

            if group is None:

                group = {
                    "title": title,
                    "platform": platform,
                    "reports": [],
                    "providers": set(),
                    "source_ids": set(),
                }

                groups.append(group)

            group["reports"].append(movie)
            group["providers"].add(provider)

            ids = movie.get("source_ids") or []

            if isinstance(ids, str):
                ids = [ids]

            for sid in ids:

                if sid in source_map:
                    group["source_ids"].add(sid)

    movies = []
    excluded = 0

    for group in groups:

        reports = group["reports"]

        providers = group["providers"]

        def best_value(field, default=""):

            values = [
                str(report.get(field) or "").strip()
                for report in reports
                if report.get(field)
                and str(report.get(field)).strip()
                not in ("Non specificato", "Non indicato")
            ]

            return max(values, key=len) if values else default

        release = None
        readable_date = "Non specificata"

        for report in reports:

            parsed = (
                parse_release_date(report.get("release_date_iso"))
                or parse_release_date(report.get("release_date"))
            )

            if parsed:
                release = parsed

                readable_date = (
                    str(report.get("release_date") or "")
                    or parsed.isoformat()
                )

                break

        if release and not (first_day <= release <= today):
            excluded += 1
            continue

        source_ids = sorted(group["source_ids"])

        evidence_date = best_value("date_evidence")

        evidence_availability = best_value(
            "availability_evidence"
        )

        candidate_titles = [
            normalize_title(group["title"])
        ]

        candidate_titles.extend(
            normalize_title(r.get("title"))
            for r in reports
            if r.get("title")
        )

        title_supported = False

        for sid in source_ids:

            source = source_map[sid]

            searchable = normalize_title(
                source.get("title", "")
                + " "
                + source.get("content", "")
            )

            if any(
                title and title in searchable
                for title in candidate_titles
            ):
                title_supported = True
                break

        confirmed = any(
            report.get("availability_confirmed") is True
            for report in reports
        )

        # Evita di attribuire una verifica forte a più
        # modelli che hanno semplicemente riutilizzato
        # la stessa identica fonte.

        independent_sources = {
            source_map[sid]["url"]
            for sid in source_ids
            if sid in source_map
        }

        if (
            len(providers) >= required
            and release is not None
            and len(independent_sources) >= 2
            and title_supported
            and evidence_date
            and evidence_availability
            and confirmed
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

        for report in reports:

            candidate = str(
                report.get("imdb_url") or ""
            ).strip()

            parsed = urlparse(candidate)

            host = (parsed.netloc or "").lower()

            if (
                parsed.scheme in ("http", "https")
                and (
                    host == "imdb.com"
                    or host.endswith(".imdb.com")
                )
            ):
                imdb_url = candidate
                break

        movies.append({
            "title": group["title"],
            "platform": group["platform"],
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

    movies.sort(
        key=lambda m: (
            order[m["status"]],
            m["release_date_iso"],
            m["title"].lower()
        ),
        reverse=False
    )

    return movies, excluded


# ============================================================
# NUOVI TITOLI
# ============================================================

def tag_new_movies(movies):

    today = date.today().isoformat()

    with db_connect() as conn:

        rows = conn.execute(
            "SELECT title_norm, platform FROM seen_movies"
        ).fetchall()

        known = {
            (row["title_norm"], row["platform"])
            for row in rows
        }

        for movie in movies:

            key = (
                normalize_title(movie["title"]),
                movie["platform"]
            )

            if key not in known:

                movie["is_new"] = True

                conn.execute("""
                INSERT OR IGNORE INTO seen_movies
                (title_norm, platform, first_seen)
                VALUES (?, ?, ?)
                """, (
                    key[0],
                    key[1],
                    today
                ))

                known.add(key)

            else:
                movie["is_new"] = False

    return movies


# ============================================================
# STATISTICHE
# ============================================================

def source_statistics(sources):

    domains = {}

    for source in sources:

        domain = urlparse(source["url"]).netloc.lower()

        domains[domain] = domains.get(domain, 0) + 1

    return {
        "domains": domains,
        "unique_domains": len(domains),
        "sources": len(sources),
    }


# ============================================================
# IMDB
# ============================================================

def imdb_search(title):

    return (
        "https://www.imdb.com/find/?q="
        + quote_plus(title)
        + "&s=tt"
    )


# ============================================================
# RENDER FILM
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
    }.get(movie["status"], "cr-review")

    poster = ""

    if movie.get("poster_url"):
        poster = (
            f'<img class="cr-poster" '
            f'src="{safe_text(movie["poster_url"])}" '
            f'alt="Poster">'
        )

    new_tag = (
        '<span class="cr-tag cr-new">NUOVO</span>'
        if movie.get("is_new")
        else ""
    )

    card = f"""
    <div class="cr-card">
        <div class="cr-card-flex">
            {poster}
            <div style="flex:1;">

                <span class="cr-tag {platform_class}">
                    {safe_text(movie["platform"].upper())}
                </span>

                <span class="cr-tag {status_class}">
                    {safe_text(movie["status"].upper())}
                </span>

                {new_tag}

                <div class="cr-film-title">
                    {index:02d} / {safe_text(movie["title"])}
                </div>

                <div class="cr-meta">
                    USCITA: {safe_text(movie["release_date"])}
                    &nbsp; | &nbsp;
                    GENERE: {safe_text(movie["genre"])}
                    &nbsp; | &nbsp;
                    IMDb: {safe_text(movie["imdb_rating"])}
                    &nbsp; | &nbsp;
                    MODELLI: {movie["provider_count"]}
                </div>

                <div class="cr-description">
                    {safe_text(movie["description"])}
                </div>

            </div>
        </div>
    </div>
    """

    st.markdown(card, unsafe_allow_html=True)

    with st.expander("DETTAGLI E PROVE DOCUMENTALI"):

        c1, c2 = st.columns(2)

        with c1:

            st.markdown("**Regista**")
            st.write(movie["director"])

            st.markdown("**Cast**")
            st.write(movie["cast"])

            st.markdown("**Genere**")
            st.write(movie["genre"])

        with c2:

            st.markdown("**Modelli concordanti**")
            st.write(", ".join(movie["providers"]))

            st.markdown("**Data ISO**")
            st.write(movie["release_date_iso"] or "N/D")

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

        associated = [
            source for source in sources
            if source["id"] in movie["source_ids"]
        ]

        if associated:

            for source in associated:

                label = safe_md_label(source["title"])

                st.markdown(
                    f"- [{source['id']} — {label}]({source['url']})"
                )

        else:
            st.warning("Nessuna fonte associata.")


# ============================================================
# SECRETS
# ============================================================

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
        tavily_key
    )

except Exception as exc:

    st.error(f"Inizializzazione fallita: {exc}")
    st.stop()


# ============================================================
# SIDEBAR
# ============================================================

st.sidebar.markdown("## CINERADAR")

st.sidebar.caption(
    f"INTELLIGENCE PRO / VERSION {APP_VERSION}"
)

st.sidebar.divider()

selected_platforms = st.sidebar.multiselect(
    "PIATTAFORME",
    PLATFORMS,
    default=PLATFORMS
)

days_window = st.sidebar.slider(
    "FINESTRA TEMPORALE",
    1,
    30,
    7
)

extra_filter = st.sidebar.text_input(
    "FILTRO TEMATICO",
    placeholder="Thriller, azione, horror..."
)

search_depth = st.sidebar.selectbox(
    "PROFONDITÀ RICERCA",
    ["basic", "advanced"],
    index=1
)

max_results = st.sidebar.slider(
    "RISULTATI PER RICERCA",
    5,
    20,
    12
)

st.sidebar.divider()

st.sidebar.markdown("### MOTORI AI")

selected_providers = []

if gemini_key:

    gemini_model = st.sidebar.selectbox(
        "Gemini",
        GEMINI_MODELS,
        index=0
    )

    if st.sidebar.checkbox("Attiva Gemini", value=True):
        selected_providers.append(
            ("Gemini", gemini_model)
        )

if groq_key:

    groq_model = st.sidebar.selectbox(
        "Groq",
        GROQ_MODELS,
        index=0
    )

    if st.sidebar.checkbox("Attiva Groq", value=True):
        selected_providers.append(
            ("Groq", groq_model)
        )

if xai_key:

    xai_model = st.sidebar.selectbox(
        "Grok",
        XAI_MODELS,
        index=0
    )

    if st.sidebar.checkbox("Attiva Grok", value=True):
        selected_providers.append(
            ("Grok", xai_model)
        )

st.sidebar.divider()

scan_button = st.sidebar.button(
    "AVVIA SCANSIONE",
    type="primary",
    use_container_width=True,
    disabled=(
        not selected_platforms
        or not selected_providers
    )
)

if st.sidebar.button(
    "RESET RISULTATI",
    use_container_width=True
):

    st.session_state.scan_data = None
    st.rerun()

tmdb_status = "TMDB ATTIVO" if tmdb_key else "TMDB OFF"

st.sidebar.caption(
    f"TAVILY OSINT / MULTI-AGENT / {tmdb_status}"
)


# ============================================================
# HEADER
# ============================================================

st.markdown(f"""
<div class="cr-header">

    <div class="cr-brand">
        CINERADAR / INTELLIGENCE UNIT
    </div>

    <div class="cr-title">
        STREAMING RADAR<span style="color:#f0445c">.</span>
    </div>

    <div class="cr-subtitle">
        ITALIAN STREAMING MONITORING /
        NETFLIX + PRIME VIDEO /
        MULTI-AGENT OSINT ENGINE {APP_VERSION}
    </div>

</div>
""", unsafe_allow_html=True)

st.markdown(
    f"""
    <div class="cr-mono">
        SYSTEM STATUS / ONLINE / ITALY REGION / {tmdb_status}
    </div>
    """,
    unsafe_allow_html=True
)


# ============================================================
# SCANSIONE
# ============================================================

if "scan_data" not in st.session_state:
    st.session_state.scan_data = None


if scan_button:

    started = time.perf_counter()

    with st.status(
        "Avvio motore Intelligence Pro...",
        expanded=True
    ) as status:

        st.write("01 / Raccolta fonti Tavily")

        sources, search_errors = search_streaming(
            tavily_client,
            selected_platforms,
            days_window,
            extra_filter,
            search_depth,
            max_results
        )

        st.write(f"Fonti uniche: {len(sources)}")

        for error in search_errors:
            st.warning(error)

        if not sources:

            status.update(
                label="Ricerca senza risultati",
                state="error"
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
                xai_key
            )

            for error in ai_errors:
                st.warning(error)

            if not ai_results:

                status.update(
                    label="Tutti i modelli hanno fallito",
                    state="error"
                )

                st.error("\n".join(ai_errors))

            else:

                st.write("03 / Consensus Engine")

                movies, excluded = consensus_movies(
                    ai_results,
                    sources,
                    days_window,
                    len(ai_results)
                )

                if tmdb_key and movies:

                    st.write("04 / Arricchimento TMDB")

                    movies = enrich_movies(
                        movies,
                        tmdb_key
                    )

                st.write("05 / Tracciamento nuovi titoli")

                movies = tag_new_movies(movies)

                elapsed = round(
                    time.perf_counter() - started,
                    2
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
                            )
                        }
                        for r in ai_results
                    ]
                }

                try:

                    save_scan(data)

                    st.session_state.scan_data = data

                    status.update(
                        label=f"Scansione completata in {elapsed} secondi",
                        state="complete"
                    )

                except Exception as exc:

                    st.error(
                        f"Risultati elaborati ma archivio non aggiornato: {exc}"
                    )

                    st.session_state.scan_data = data


# ============================================================
# RISULTATI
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
        unsafe_allow_html=True
    )

    tab_movies, tab_table, tab_sources, tab_history, tab_export = st.tabs([
        "FILM DATABASE",
        "DATA TABLE",
        "SOURCE INTELLIGENCE",
        "ARCHIVIO STORICO",
        "EXPORT CENTER"
    ])

    # --------------------------------------------------------
    # DATABASE FILM
    # --------------------------------------------------------

    with tab_movies:

        f1, f2, f3, f4 = st.columns([1, 1, 1.4, 0.8])

        with f1:

            platform_filter = st.selectbox(
                "Piattaforma",
                ["Tutte"] + PLATFORMS
            )

        with f2:

            status_filter = st.selectbox(
                "Attendibilità",
                [
                    "Tutte",
                    "Verificato",
                    "Probabile",
                    "Da verificare"
                ]
            )

        with f3:

            search_text = st.text_input(
                "Cerca film",
                placeholder="Titolo, genere, regista..."
            )

        with f4:

            st.markdown(
                "<div style='height:28px;'></div>",
                unsafe_allow_html=True
            )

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
                    m["title"]
                    + " "
                    + str(m["genre"])
                    + " "
                    + str(m["director"])
                ).lower()
            ]

        st.caption(
            f"{len(filtered)} film visualizzati su {len(movies)}"
        )

        if not filtered:

            st.warning("Nessun film corrisponde ai filtri.")

        for index, movie in enumerate(filtered, 1):

            render_movie(
                movie,
                sources,
                index
            )

    # --------------------------------------------------------
    # TABELLA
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
                "provider_count"
            ]

            st.dataframe(
                df[columns],
                use_container_width=True,
                hide_index=True
            )

        else:

            st.info("Nessun film individuato.")

    # --------------------------------------------------------
    # FONTI
    # --------------------------------------------------------

    with tab_sources:

        st.markdown("### FONTI OSINT")

        stats = source_statistics(sources)

        x, y = st.columns(2)

        x.metric("Fonti uniche", stats["sources"])
        y.metric("Domini distinti", stats["unique_domains"])

        for source in sources:

            label = safe_md_label(source["title"])

            with st.expander(
                f"{source['id']} — {label}"
            ):

                st.write(
                    "**Piattaforma ricercata:**",
                    source["platform_hint"]
                )

                st.write(
                    "**Pubblicazione:**",
                    source["published_date"] or "N/D"
                )

                st.write(
                    "**Rilevanza Tavily:**",
                    source["score"]
                )

                st.markdown(
                    f"[APRI FONTE ORIGINALE]({source['url']})"
                )

                st.write(
                    (source["content"] or "")[:3000]
                )

        st.markdown("### DOMINI RACCOLTI")

        domain_df = pd.DataFrame([
            {
                "Dominio": domain,
                "Fonti": count
            }
            for domain, count in stats["domains"].items()
        ])

        if not domain_df.empty:

            st.dataframe(
                domain_df,
                use_container_width=True,
                hide_index=True
            )

    # --------------------------------------------------------
    # STORICO
    # --------------------------------------------------------

    with tab_history:

        st.markdown("### ARCHIVIO DELLE SCANSIONI")

        history = get_history()

        if history:

            st.dataframe(
                pd.DataFrame(history),
                use_container_width=True,
                hide_index=True
            )

            options = {
                (
                    f"ID {row['id']} | {row['timestamp']} "
                    f"| {row['movie_count']} film"
                ): row["id"]
                for row in history
            }

            selected_scan = st.selectbox(
                "Carica una scansione precedente",
                list(options.keys())
            )

            if st.button("CARICA SCANSIONE"):

                previous = get_scan(
                    options[selected_scan]
                )

                if previous:

                    st.session_state.scan_data = previous
                    st.rerun()

            if st.button(
                "CANCELLA INTERO ARCHIVIO",
                type="secondary"
            ):

                delete_history()

                st.success("Archivio cancellato.")

                st.rerun()

        else:

            st.info("Non sono presenti scansioni archiviate.")

    # --------------------------------------------------------
    # EXPORT
    # --------------------------------------------------------

    with tab_export:

        st.markdown("### EXPORT CENTER")

        export_payload = {
            "application": "CineRadar",
            "version": APP_VERSION,
            **data
        }

        json_data = json.dumps(
            export_payload,
            ensure_ascii=False,
            indent=2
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
            "provider_count"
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
                file_name="CineRadar_7_2_report.json",
                mime="application/json",
                use_container_width=True
            )

        with c2:

            st.download_button(
                "SCARICA DATABASE CSV",
                data=csv_data,
                file_name="CineRadar_7_2_movies.csv",
                mime="text/csv",
                use_container_width=True
            )


# ============================================================
# SCHERMATA INIZIALE
# ============================================================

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
                Raccolta parallela di fonti,
                cataloghi e notizie sullo streaming italiano.
            </div>
        </div>
        """, unsafe_allow_html=True)

    with c2:

        st.markdown("""
        <div class="cr-card">
            <div class="cr-brand">02 / MULTI-AGENT</div>
            <div class="cr-film-title">AI Intelligence</div>
            <div class="cr-description">
                Analisi parallela Gemini, Groq e Grok
                con budget token differenziato.
            </div>
        </div>
        """, unsafe_allow_html=True)

    with c3:

        st.markdown("""
        <div class="cr-card">
            <div class="cr-brand">03 / VALIDATION</div>
            <div class="cr-film-title">Consensus + TMDB</div>
            <div class="cr-description">
                Deduplicazione, controllo date,
                metadati TMDB e tracciamento nuovi titoli.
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

CINERADAR {APP_VERSION} // INTELLIGENCE PRO<br>

TAVILY OSINT / MULTI-AGENT AI / CONSENSUS ENGINE / TMDB CACHE<br>

STREAMING ITALIA / SQLITE ARCHIVE / DATA VALIDATION<br>

SOURCE AVAILABILITY AND MODEL OUTPUTS REQUIRE
INDEPENDENT DOCUMENTARY VERIFICATION.

</div>
""", unsafe_allow_html=True)

