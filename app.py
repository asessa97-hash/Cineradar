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
    border: 1px solid var(--
