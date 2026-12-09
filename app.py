import os
import time
import html
import textwrap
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
# CINERADAR v8.4 - STREAMING ENGINE (NETFLIX & PRIME VIDEO ITALIA)
# ==============================================================================

st.set_page_config(
    page_title="CineRadar 8.4 | Streaming Radar",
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
# CONFIGURAZIONE API KEYS (RICERCA FLESSIBILE CASE-INSENSITIVE & SEZIONI TOML)
# ==============================================================================
def flatten_secrets(obj, prefix="") -> dict:
    flat = {}
    try:
        for k, v in obj.items():
            full_k = f"{prefix}.{k}" if prefix else str(k)
            if hasattr(v, "items"):
                flat.update(flatten_secrets(v, full_k))
            else:
                flat[str(k).upper()] = str(v).strip()
                flat[full_k.upper()] = str(v).strip()
    except Exception:
        pass
    return flat

def load_all_secrets() -> dict:
    merged = {}
    for k, v in os.environ.items():
        if v and v.strip():
            merged[k.upper()] = v.strip()
    try:
        merged.update(flatten_secrets(st.secrets))
    except Exception:
        pass
    return merged

ALL_SECRETS = load_all_secrets()

def get_secret(*exact_keys: str, keywords: tuple = ()) -> str:
    for k in exact_keys:
        val = ALL_SECRETS.get(k.upper(), "")
        if val:
            return val
    if keywords:
        for k, val in ALL_SECRETS.items():
            if val and any(kw.upper() in k for kw in keywords):
                return val
    return ""

TAVILY_API_KEY = get_secret("TAVILY_API_KEY", "TAVILY_KEY", keywords=("TAVILY",))
GEMINI_API_KEY = get_secret("GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_KEY", keywords=("GEMINI",))
GROQ_API_KEY = get_secret("GROQ_API_KEY", "GROQ_KEY", keywords=("GROQ",))
XAI_API_KEY = get_secret(
    "XAI_API_KEY", "GROK_API_KEY", "XAI_KEY", "GROK_KEY", "X_AI_API_KEY",
    keywords=("XAI", "GROK"),
)
TMDB_API_KEY = get_secret("TMDB_API_KEY", "TMDB_KEY", keywords=("TMDB",))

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
# 1. TAVILY SEARCH (QUERY NATURALI + PRIORITÀ DATE)
# ==============================================================================
MESI_IT = {
    1: "gennaio", 2: "febbraio", 3: "marzo", 4: "aprile",
    5: "maggio", 6: "giugno", 7: "luglio", 8: "agosto",
    9: "settembre", 10: "ottobre", 11: "novembre", 12: "dicembre",
}

def prioritize_date_lines(raw_text: str, max_chars: int = 6500) -> str:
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

def _build_streaming_queries(platforms: list) -> list[str]:
    now = datetime.now()
    mese_corrente = MESI_IT[now.month]
    anno_corrente = now.year
    queries = []
    if "Netflix" in platforms:
        queries.extend([
            f"uscite Netflix Italia {mese_corrente} {anno_corrente} calendario film serie tv",
            f"nuovi arrivi Netflix {mese_corrente} {anno_corrente} movieplayer comingsoon",
            f"film serie tv in uscita Netflix {mese_corrente} {anno_corrente} badtaste everyeye",
        ])
    if "Prime Video" in platforms:
        queries.extend([
            f"uscite Prime Video Italia {mese_corrente} {anno_corrente} calendario film serie tv",
            f"nuovi arrivi Prime Video {mese_corrente} {anno_corrente} movieplayer comingsoon",
            f"film serie tv in uscita Prime Video {mese_corrente} {anno_corrente} badtaste everyeye",
        ])
    return queries


def _is_low_value_title(title: str) -> bool:
    t = (title or "").lower()
    return any(bad in t for bad in ["migliori film", "da vedere assolutamente", "classifica", "top 10"])


def search_tavily_sources(platforms: list, search_depth: str = "basic") -> tuple[str, int, list, bool]:
    if not TAVILY_API_KEY:
        return "", 0, ["⚠️ TAVILY_API_KEY non configurata: passo al fallback DuckDuckGo + Jina."], False

    client = TavilyClient(api_key=TAVILY_API_KEY)
    queries = _build_streaming_queries(platforms)
    collected_blocks = []
    seen_urls = set()
    debug_sources = []
    had_quota_or_api_error = False

    for q in queries:
        try:
            resp = client.search(
                query=q,
                search_depth=search_depth,
                max_results=8,
            )
            results_list = resp.get("results", [])
            if not results_list:
                debug_sources.append(f"⚠️ Nessun risultato Tavily per: '{q}'")
            for res in results_list:
                url = res.get("url", "")
                if not url or url in seen_urls:
                    continue
                title = res.get("title", "N/D")
                if _is_low_value_title(title):
                    continue
                seen_urls.add(url)
                cleaned_content = prioritize_date_lines(res.get("content", ""), max_chars=4500)
                debug_sources.append(f"✅ [Tavily] {title} ({len(cleaned_content)} car.) - {url}")
                if cleaned_content:
                    collected_blocks.append(f"FONTE: {title} ({url})\n{cleaned_content}")
        except Exception as e:
            err_str = str(e)
            debug_sources.append(f"❌ Errore Tavily '{q}': {err_str}")
            if any(tok in err_str.lower() for tok in ["429", "quota", "credit", "limit", "unauthorized", "401", "403"]):
                had_quota_or_api_error = True

    full_corpus = "\n\n==============================\n\n".join(collected_blocks)
    return full_corpus, len(seen_urls), debug_sources, had_quota_or_api_error


def _fetch_jina_markdown(url: str, max_chars: int = 6500) -> str:
    try:
        jina_url = f"https://r.jina.ai/{url}"
        r = requests.get(
            jina_url,
            headers={"User-Agent": "CineRadar/8.4", "Accept": "text/plain"},
            timeout=15,
        )
        if r.status_code == 200 and r.text:
            return prioritize_date_lines(r.text, max_chars=max_chars)
    except Exception:
        pass
    return ""


BLOCKED_DOMAINS = (
    "foxnews.com", "fox.com", "eporner.com", "pornhub.com", "xvideos.com", "xnxx.com",
    "redtube.com", "youporn.com", "tiktok.com", "instagram.com", "facebook.com",
    "reddit.com", "foodnetwork.com", "musicletter.it",
    "dictionary.reverso.net", "reverso.net", "treccani.it", "wordreference.com",
    "wikipedia.org", "corriere.it", "repubblica.it", "ansa.it", "gazzetta.it",
)


def _has_platform_mention(text: str, platform_name: str) -> bool:
    low = (text or "").lower()
    if platform_name == "Netflix":
        return "netflix" in low
    if platform_name == "Prime Video":
        return ("prime video" in low) or ("amazon prime" in low) or ("prime" in low and "video" in low)
    return ("netflix" in low) or ("prime video" in low) or ("amazon prime" in low)


def _is_blocked_or_irrelevant_source(
    url: str, title: str, snippet: str, platform_name: str = "", fetched_text: str = ""
) -> bool:
    u = (url or "").lower()
    t = (title or "").lower()
    s = (snippet or "").lower()
    f = (fetched_text or "").lower()
    combined = f"{u} {t} {s} {f}"

    if any(dom in u for dom in BLOCKED_DOMAINS):
        return True

    if "/cinema/calendariouscite" in u and not _has_platform_mention(combined, platform_name):
        return True

    blocked_keywords = (
        "porn", "xxx", "nsfw", "camgirl", "escort", "erotic", "hentai",
        "fox news", "breaking news", "us news", "dictionary", "translation",
        "coniugazione", "sinonimi", "meteo", "oroscopo", "elezioni",
    )
    if any(kw in combined for kw in blocked_keywords):
        return True

    if not _has_platform_mention(f"{u} {t} {s}", platform_name) and not _has_platform_mention(f, platform_name):
        return True

    return False


def _ddg_text_search(query: str, max_results: int = 6) -> list[dict]:
    last_exc = None
    for backend in ("api", "html", "lite", "auto"):
        try:
            from ddgs import DDGS  # type: ignore
            with DDGS() as ddgs:
                rows = list(
                    ddgs.text(
                        query,
                        region="it-it",
                        safesearch="strict",
                        backend=backend,
                        max_results=max_results,
                    )
                )
                if rows:
                    return rows
        except ImportError:
            break
        except TypeError:
            try:
                from ddgs import DDGS  # type: ignore
                with DDGS() as ddgs:
                    rows = list(ddgs.text(query, region="it-it", max_results=max_results))
                    if rows:
                        return rows
            except Exception as exc:
                last_exc = exc
        except Exception as exc:
            last_exc = exc

    try:
        from duckduckgo_search import DDGS  # type: ignore
        with DDGS() as ddgs:
            rows = list(ddgs.text(query, region="it-it", safesearch="strict", max_results=max_results))
            if rows:
                return rows
    except ImportError:
        if last_exc:
            raise last_exc
        raise ImportError("Installa 'ddgs' (o 'duckduckgo-search') per abilitare il fallback DuckDuckGo.")
    except Exception as exc:
        last_exc = exc

    if last_exc:
        raise last_exc
    return []


def search_duckduckgo_jina_sources(platforms: list) -> tuple[str, int, list]:
    now = datetime.now()
    mese_corrente = MESI_IT[now.month]
    anno_corrente = now.year

    platform_queries: list[tuple[str, str]] = []
    if "Netflix" in platforms:
        platform_queries.extend([
            ("Netflix", f"uscite Netflix Italia {mese_corrente} {anno_corrente} film serie tv"),
            ("Netflix", f"nuovi arrivi Netflix {mese_corrente} {anno_corrente} movieplayer comingsoon"),
        ])
    if "Prime Video" in platforms:
        platform_queries.extend([
            ("Prime Video", f"uscite Prime Video Italia {mese_corrente} {anno_corrente} film serie tv"),
            ("Prime Video", f"nuovi arrivi Prime Video {mese_corrente} {anno_corrente} movieplayer comingsoon"),
        ])

    collected_blocks = []
    seen_urls = set()
    debug_sources = []

    for idx, (plat_name, q) in enumerate(platform_queries):
        if idx > 0:
            time.sleep(0.8)
        try:
            results_list = _ddg_text_search(q, max_results=8)
            if not results_list:
                debug_sources.append(f"⚠️ Nessun risultato DuckDuckGo per: '{q}'")
                continue
            fetched_for_query = 0
            for res in results_list:
                url = res.get("href") or res.get("link") or ""
                if not url or url in seen_urls:
                    continue
                title = res.get("title", "N/D")
                snippet = res.get("body") or res.get("snippet") or ""
                pre_txt = f"{url} {title} {snippet}".lower()
                has_it_media_word = any(w in pre_txt for w in ("netflix", "prime video", "amazon prime", "film", "serie tv", "stagione", "streaming", "uscita"))
                if _is_low_value_title(title) or not has_it_media_word or _is_blocked_or_irrelevant_source(url, title, snippet, plat_name):
                    debug_sources.append(f"🚫 Scartata: {title} - {url}")
                    continue
                md_text = ""
                if fetched_for_query < 5:
                    md_text = _fetch_jina_markdown(url, max_chars=4500)
                    fetched_for_query += 1
                if _is_blocked_or_irrelevant_source(url, title, snippet, plat_name, md_text):
                    debug_sources.append(f"🚫 Scartata (non streaming {plat_name}): {title} - {url}")
                    continue
                seen_urls.add(url)
                body_text = md_text or prioritize_date_lines(snippet, max_chars=2500)
                src_tag = "DDG+Jina" if md_text else "DDG-snippet"
                debug_sources.append(f"✅ [{src_tag}] {title} ({len(body_text)} car.) - {url}")
                if body_text:
                    collected_blocks.append(f"FONTE [{plat_name}]: {title} ({url})\n{body_text}")
        except Exception as e:
            debug_sources.append(f"❌ Errore DuckDuckGo '{q}': {e}")

    full_corpus = "\n\n==============================\n\n".join(collected_blocks)
    return full_corpus, len(seen_urls), debug_sources


def search_streaming_sources(
    platforms: list,
    days_window: int = 14,
    prefer_fallback: bool = False,
    tavily_depth: str = "basic",
) -> tuple[str, int, list, str]:
    debug_sources = []
    if prefer_fallback:
        debug_sources.append("ℹ️ Modalità risparmio crediti attiva: uso DuckDuckGo + Jina Reader.")
        corpus, n_sources, ddg_logs = search_duckduckgo_jina_sources(platforms)
        debug_sources.extend(ddg_logs)
        if not corpus.strip():
            debug_sources.append("🔄 DDG/Jina senza risultati: attivo fallback TMDB Discover Italia...")
            tmdb_corpus, tmdb_cnt, tmdb_logs = search_tmdb_streaming_fallback(platforms, days_window)
            debug_sources.extend(tmdb_logs)
            if tmdb_corpus.strip():
                return tmdb_corpus, n_sources + tmdb_cnt, debug_sources, "DDG/Jina + TMDB Discover"
        return corpus, n_sources, debug_sources, "DuckDuckGo + Jina"

    corpus, n_sources, tavily_logs, had_err = search_tavily_sources(platforms, search_depth=tavily_depth)
    debug_sources.extend(tavily_logs)

    if not corpus.strip() or had_err:
        debug_sources.append("🔄 Attivazione fallback automatico DuckDuckGo + Jina Reader...")
        fb_corpus, fb_sources, ddg_logs = search_duckduckgo_jina_sources(platforms)
        debug_sources.extend(ddg_logs)
        merged_parts = [b for b in [corpus.strip(), fb_corpus.strip()] if b]
        merged_corpus = "\n\n==============================\n\n".join(merged_parts)
        total_src = n_sources + fb_sources
        engine = "Tavily + DuckDuckGo/Jina" if fb_corpus.strip() else "Tavily"

        if not merged_corpus.strip():
            debug_sources.append("🔄 Ricerca web vuota: attivo fallback TMDB Discover Italia...")
            tmdb_corpus, tmdb_cnt, tmdb_logs = search_tmdb_streaming_fallback(platforms, days_window)
            debug_sources.extend(tmdb_logs)
            if tmdb_corpus.strip():
                return tmdb_corpus, total_src + tmdb_cnt, debug_sources, f"{engine} + TMDB Discover"

        final_corpus = merged_corpus
        final_src = total_src
        final_engine = engine
    else:
        final_corpus = corpus
        final_src = n_sources
        final_engine = "Tavily"

    if TMDB_API_KEY:
        tmdb_corpus, tmdb_cnt, tmdb_logs = search_tmdb_streaming_fallback(platforms, days_window)
        debug_sources.extend(tmdb_logs)
        if tmdb_corpus.strip():
            parts = [p for p in [final_corpus.strip(), tmdb_corpus.strip()] if p]
            final_corpus = "\n\n==============================\n\n".join(parts)
            final_src += tmdb_cnt
            final_engine = f"{final_engine} + TMDB Discover"

    return final_corpus, final_src, debug_sources, final_engine

def search_tmdb_streaming_fallback(platforms: list, days_window: int = 14) -> tuple[str, int, list]:
    if not TMDB_API_KEY:
        return "", 0, ["⚠️ Fallback TMDB Discover non disponibile: TMDB_API_KEY mancante."]

    provider_map = {}
    if "Netflix" in platforms:
        provider_map["Netflix"] = "8"
    if "Prime Video" in platforms:
        provider_map["Prime Video"] = "119"

    if not provider_map:
        return "", 0, []

    now = datetime.now()
    date_from = (now - timedelta(days=max(days_window, 14))).strftime("%Y-%m-%d")
    date_to = (now + timedelta(days=21)).strftime("%Y-%m-%d")

    blocks = []
    logs = []
    count = 0

    for plat_name, prov_id in provider_map.items():
        for media_kind, date_gte_key, date_lte_key, label_type in [
            ("movie", "release_date.gte", "release_date.lte", "Film"),
            ("tv", "first_air_date.gte", "first_air_date.lte", "Serie TV"),
        ]:
            try:
                url = f"https://api.themoviedb.org/3/discover/{media_kind}"
                params = {
                    "api_key": TMDB_API_KEY,
                    "language": "it-IT",
                    "watch_region": "IT",
                    "with_watch_providers": prov_id,
                    date_gte_key: date_from,
                    date_lte_key: date_to,
                    "sort_by": "popularity.desc",
                    "page": 1,
                }
                r = requests.get(url, params=params, timeout=12)
                if r.status_code != 200:
                    logs.append(f"⚠️ TMDB Discover {plat_name} ({label_type}): HTTP {r.status_code}")
                    continue
                rows = r.json().get("results", [])[:8]
                if rows:
                    lines = []
                    for row in rows:
                        title = row.get("title") or row.get("name") or ""
                        rdate = row.get("release_date") or row.get("first_air_date") or ""
                        if title:
                            lines.append(f"- {title} ({label_type}, data: {rdate})")
                            count += 1
                    if lines:
                        logs.append(f"✅ [TMDB Discover] {plat_name} {label_type}: {len(lines)} titoli")
                        blocks.append(
                            f"FONTE [{plat_name}]: Catalogo {plat_name} Italia ({label_type})\n" + "\n".join(lines)
                        )
            except Exception as exc:
                logs.append(f"❌ Errore TMDB Discover {plat_name} ({label_type}): {exc}")

    return "\n\n==============================\n\n".join(blocks), count, logs

# ==============================================================================
# 2. MULTI-AGENT AI EXTRACTION (GEMINI + GROQ + GROK xAI ATTIVI 2026)
# ==============================================================================
def build_extraction_prompt(corpus: str, platforms: list, max_corpus_chars: int = 34000) -> str:
    today_str = datetime.now().strftime("%Y-%m-%d")
    mese_corrente = MESI_IT[datetime.now().month]
    anno_corrente = datetime.now().year
    plat_str = " e ".join(platforms)
    return f"""Sei un analista specializzato nelle uscite streaming ufficiali in ITALIA ({plat_str}).
Data odierna: {today_str} ({mese_corrente} {anno_corrente}).

OBIETTIVO:
Estrai TUTTI i Film e le Serie TV usciti o in uscita in Italia su {plat_str} nel mese di {mese_corrente} {anno_corrente} (o fine mese precedente) dalle fonti editoriali fornite sotto.

REGOLE DI ESTRAZIONE:
1. Estrai tutti i Film e le Serie TV menzionati come in arrivo, usciti di recente o nel calendario di {plat_str} in Italia nel periodo attuale.
2. IGNORA solo i film citati chiaramente come vecchi consigli generici ("da recuperare", "classici intramontabili") senza arrivo recente.
3. Indica la data di uscita in formato YYYY-MM-DD quando presente (se c'è solo il giorno es. "12 {mese_corrente}", usa "{anno_corrente}-{datetime.now().month:02d}-12"; se la data non è esplicita, usa stringa vuota "").
4. Se è una nuova stagione di una serie, indicalo nel titolo (es. "Nome Serie - Stagione 2").

Restituisci ESCLUSIVAMENTE un oggetto JSON valido con chiave "items":
{{
  "items": [
    {{
      "title": "Titolo Ufficiale Italiano",
      "original_title": "Titolo originale se presente, altrimenti stringa vuota",
      "platform": "Netflix oppure Prime Video",
      "media_type": "Film oppure Serie TV",
      "release_date": "YYYY-MM-DD"
    }}
  ]
}}

FONTI EDITORIALI DA ANALIZZARE:
{corpus[:max_corpus_chars]}
"""

def parse_json_items(raw: str) -> list:
    if not raw:
        return []
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()

    try:
        data = json.loads(cleaned)
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return data["items"]
        if isinstance(data, list):
            return data
    except Exception:
        pass

    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start != -1 and end != -1 and end > start:
        sub = cleaned[start : end + 1]
        try:
            data = json.loads(sub)
            if isinstance(data, list):
                return data
        except Exception:
            recovered = []
            for m in re.finditer(r"\{[^{}]+\}", sub):
                try:
                    obj = json.loads(m.group(0))
                    if isinstance(obj, dict) and obj.get("title"):
                        recovered.append(obj)
                except Exception:
                    continue
            return recovered
    return []

def call_gemini(corpus: str, platforms: list) -> tuple[str, list, str]:
    if not GEMINI_API_KEY:
        return "Gemini", [], "Chiave non trovata nei Secrets"
    prompt = build_extraction_prompt(corpus, platforms, max_corpus_chars=26000)
    candidate_models = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash"]
    last_err = ""
    for model_id in candidate_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={GEMINI_API_KEY}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 4096,
                "responseMimeType": "application/json",
            },
        }
        try:
            r = requests.post(url, json=payload, timeout=45)
            if r.status_code != 200:
                last_err = f"{model_id} -> HTTP {r.status_code}"
                continue
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            items = parse_json_items(text)
            return "Gemini", items, f"OK via {model_id} ({len(items)} titoli)"
        except Exception as e:
            last_err = f"{model_id} -> {e}"
    return "Gemini", [], f"Errore: {last_err}"

def call_groq(corpus: str, platforms: list) -> tuple[str, list, str]:
    if not GROQ_API_KEY:
        return "Groq", [], "Chiave non trovata nei Secrets"
    prompt = build_extraction_prompt(corpus, platforms, max_corpus_chars=15000)
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    candidate_models = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
    last_err = ""
    for model_id in candidate_models:
        payload = {
            "model": model_id,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.1,
            "max_tokens": 3500,
            "response_format": {"type": "json_object"},
        }
        try:
            r = requests.post(url, headers=headers, json=payload, timeout=40)
            if r.status_code != 200:
                last_err = f"{model_id} -> HTTP {r.status_code}"
                continue
            text = r.json()["choices"][0]["message"]["content"]
            items = parse_json_items(text)
            return "Groq", items, f"OK via {model_id} ({len(items)} titoli)"
        except Exception as e:
            last_err = f"{model_id} -> {e}"
    return "Groq", [], f"Errore: {last_err}"

def call_grok(corpus: str, platforms: list) -> tuple[str, list, str]:
    if not XAI_API_KEY:
        return "Grok", [], "Chiave non trovata nei Secrets"
    prompt = build_extraction_prompt(corpus, platforms, max_corpus_chars=24000)
    url = "https://api.x.ai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {XAI_API_KEY}", "Content-Type": "application/json"}
    candidate_models = ["grok-4.20-0309-non-reasoning", "grok-4.3", "grok-4.6"]
    last_err = ""
    for model_id in candidate_models:
        payload = {
            "model": model_id,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.1,
            "max_tokens": 4096,
            "response_format": {"type": "json_object"},
        }
        try:
            r = requests.post(url, headers=headers, json=payload, timeout=45)
            if r.status_code != 200:
                last_err = f"{model_id} -> HTTP {r.status_code}: {r.text[:100]}"
                continue
            text = r.json()["choices"][0]["message"]["content"]
            items = parse_json_items(text)
            return "Grok", items, f"OK via {model_id} ({len(items)} titoli)"
        except Exception as e:
            last_err = f"{model_id} -> {e}"
    return "Grok", [], f"Errore: {last_err}"

def run_parallel_agents(corpus: str, platforms: list) -> tuple[dict, dict]:
    if not corpus.strip():
        return {"Gemini": [], "Groq": [], "Grok": []}, {"Info": "Corpus Tavily vuoto"}
    results = {}
    statuses = {}
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = [
            executor.submit(call_gemini, corpus, platforms),
            executor.submit(call_groq, corpus, platforms),
            executor.submit(call_grok, corpus, platforms),
        ]
        for fut in as_completed(futures):
            agent_name, items, status_msg = fut.result()
            results[agent_name] = items
            statuses[agent_name] = status_msg
    return results, statuses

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
                    "agents": {agent_name},
                }
            else:
                merged[base_key]["agents"].add(agent_name)
                if not merged[base_key]["release_date"] and raw_item.get("release_date"):
                    merged[base_key]["release_date"] = str(raw_item["release_date"]).strip()

    now = datetime.now()
    cutoff_past = now - timedelta(days=max(days_window + 15, 35))
    cutoff_future = now + timedelta(days=32)
    old_threshold = now - timedelta(days=730)

    validated_list = []
    filtered_old_count = 0

    for _, entry in merged.items():
        streaming_dt = None
        if re.match(r"^\d{4}-\d{2}-\d{2}$", entry["release_date"]):
            try:
                streaming_dt = datetime.strptime(entry["release_date"], "%Y-%m-%d")
                if streaming_dt < (now - timedelta(days=90)) or streaming_dt > (now + timedelta(days=60)):
                    filtered_old_count += 1
                    continue
            except ValueError:
                pass

        tmdb_data = query_tmdb(
            entry["title"], entry["original_title"], entry["media_type"]
        )
        tmdb_rel_str = tmdb_data.get("tmdb_release_date", "")
        is_season_sequel = bool(re.search(r"stagione\s*[2-9]\d*", entry["title"], re.IGNORECASE))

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



def _is_upcoming_release(item: dict, today_str: str) -> bool:
    rel = str(item.get("release_date") or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", rel):
        return rel > today_str
    return False


def _render_movie_cards(items_list: list) -> None:
    for item in items_list:
        plat_cls = "b-netflix" if item["platform"] == "Netflix" else "b-prime"
        conf_cls = "b-high" if item["confidence"] == "Alta" else "b-med"
        new_badge = '<span class="badge b-new">NUOVO</span>' if item.get("is_new") else ""
        safe_poster = html.escape(item.get("poster_url", ""), quote=True)
        poster_html = (
            f'<img src="{safe_poster}" class="movie-poster" />'
            if safe_poster
            else '<div class="movie-poster"></div>'
        )
        safe_title = html.escape(str(item.get("title", "")))
        safe_platform = html.escape(str(item.get("platform", "")))
        safe_type = html.escape(str(item.get("media_type", "")))
        safe_conf = html.escape(str(item.get("confidence", "")))
        agents_str = html.escape(" + ".join(item.get("agents_list", [])))
        tmdb_vote = f"⭐ {item['vote_average']}" if item.get("vote_average", 0) > 0 else "⭐ N/D"
        rel_txt = html.escape(str(item.get("release_date") or "Data recente"))
        safe_overview = html.escape(str(item.get("overview", "")))

        card_html = (
            f'<div class="movie-card">'
            f'{poster_html}'
            f'<div class="movie-body">'
            f'<div class="movie-title">{safe_title}</div>'
            f'<div class="badge-row">'
            f'{new_badge}'
            f'<span class="badge {plat_cls}">{safe_platform}</span>'
            f'<span class="badge b-type">{safe_type}</span>'
            f'<span class="badge {conf_cls}">Attendibilità {safe_conf}</span>'
            f'</div>'
            f'<div class="movie-meta">📅 {rel_txt} • {tmdb_vote} • AI: {agents_str}</div>'
            f'<div class="movie-overview">{safe_overview}</div>'
            f'</div>'
            f'</div>'
        )
        st.markdown(card_html, unsafe_allow_html=True)

# ==============================================================================
# INTERFACCIA STREAMLIT (MOBILE-OPTIMIZED)
# ==============================================================================
init_db()

st.markdown(
    textwrap.dedent("""
    <div class="cr-header">
        <div class="cr-title">📡 CineRadar 8.4</div>
        <div class="cr-sub">Motore Multi-Agente • Calendari Ufficiali & Filtro Anti-Riciclo TMDB</div>
    </div>
    """).strip(),
    unsafe_allow_html=True,
)

with st.expander("⚙️ Parametri Scansione", expanded=True):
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

    col3, col4, col5 = st.columns(3)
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
    with col5:
        use_ddg_fallback = st.toggle(
            "Risparmia crediti Tavily (usa DDG + Jina)",
            value=False,
        )

    run_btn = st.button("🚀 Avvia Scansione", type="primary", use_container_width=True)

if "last_results" not in st.session_state:
    st.session_state["last_results"] = []
    st.session_state["last_stats"] = {}
    st.session_state["debug_sources"] = []
    st.session_state["agent_statuses"] = {}

if run_btn:
    if not selected_platforms:
        st.warning("Seleziona almeno una piattaforma.")
    elif not TAVILY_API_KEY and not use_ddg_fallback:
        st.info("TAVILY_API_KEY non impostata: avvio diretto su fallback DuckDuckGo + Jina Reader.")
    if selected_platforms:
        seen_before = load_seen_keys()
        effective_fallback = use_ddg_fallback or (not TAVILY_API_KEY)
        with st.status("Esecuzione scansione in corso...", expanded=True) as status:
            st.write("🔍 Interrogazione calendari editoriali italiani (Tavily + fallback DDG/Jina)...")
            corpus, n_sources, debug_sources, engine_used = search_streaming_sources(
                selected_platforms,
                days_window,
                prefer_fallback=effective_fallback,
                tavily_depth="basic",
            )

            st.write(f"🧠 Analisi parallela Multi-Agente su {n_sources} fonti selezionate...")
            agent_outputs, agent_statuses = run_parallel_agents(corpus, selected_platforms)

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
            st.session_state["agent_statuses"] = agent_statuses
            st.session_state["last_stats"] = {
                "total": len(results),
                "new": new_count,
                "filtered_old": filtered_old,
                "sources": n_sources,
                "agents": agent_counts,
                "search_engine": engine_used,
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
    eng_label = stats.get("search_engine", "Tavily")
    if ag:
        st.caption(
            f"Motore ricerca: **{eng_label}** • "
            f"Estrazioni per modello: Gemini ({ag.get('Gemini', 0)}) • "
            f"Groq ({ag.get('Groq', 0)}) • Grok ({ag.get('Grok', 0)})"
        )

    with st.expander("🔎 Diagnostica Fonti & Modelli AI", expanded=(stats.get("total", 0) == 0)):
        st.markdown("**Chiavi rilevate:**")
        st.write(
            f"Tavily: {'✅' if TAVILY_API_KEY else '❌'} | "
            f"Gemini: {'✅' if GEMINI_API_KEY else '❌'} | "
            f"Groq: {'✅' if GROQ_API_KEY else '❌'} | "
            f"Grok (xAI): {'✅' if XAI_API_KEY else '❌'} | "
            f"TMDB: {'✅' if TMDB_API_KEY else '❌'}"
        )
        st.markdown("**Stato Modelli AI:**")
        for k, v in st.session_state.get("agent_statuses", {}).items():
            st.write(f"- **{k}:** {v}")
        st.markdown("**Fonti Tavily:**")
        for s in st.session_state.get("debug_sources", []):
            st.write(f"- {s}")

tab_live, tab_history = st.tabs(["🎬 Risultati Scansione", "🗄️ Storico Database"])

with tab_live:
    if not results:
        st.info("Nessun risultato visualizzato. Apri **Diagnostica Fonti & Modelli AI** qui sopra per vedere il dettaglio tecnico della risposta.")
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

        today_iso = datetime.now().strftime("%Y-%m-%d")
        released_items = [x for x in filtered if not _is_upcoming_release(x, today_iso)]
        upcoming_items = [x for x in filtered if _is_upcoming_release(x, today_iso)]

        st.write(
            f"Visualizzati **{len(filtered)}** titoli: "
            f"**{len(released_items)}** già usciti • **{len(upcoming_items)}** in arrivo"
        )

        st.markdown("### ✅ Già usciti")
        if released_items:
            _render_movie_cards(released_items)
        else:
            st.caption("Nessun titolo già uscito con i filtri attuali.")

        st.markdown("### 🗓️ In arrivo")
        if upcoming_items:
            _render_movie_cards(upcoming_items)
        else:
            st.caption("Nessun titolo in arrivo con i filtri attuali.")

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
