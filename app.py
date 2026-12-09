import textwrap
import streamlit as st

st.set_page_config(page_title="Catalogo", layout="wide")

CUSTOM_CSS = """
<style>
.movie-card {
    background: #16181d;
    border: 1px solid #2b2f3a;
    border-radius: 10px;
    padding: 14px 16px;
    margin-bottom: 14px;
}
.movie-title {
    font-size: 1.1rem;
    font-weight: 700;
    margin-bottom: 8px;
}
.badges {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 8px;
}
.badge {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
}
.b-netflix {
    background: #e50914;
    color: #ffffff;
}
.b-type {
    background: #2b3142;
    color: #e6e9f0;
}
.b-high {
    background: #1f5133;
    color: #8ef0b2;
}
.movie-meta {
    font-size: 0.88rem;
    opacity: 0.85;
    margin-bottom: 6px;
}
.movie-overview {
    font-size: 0.94rem;
    line-height: 1.45;
}
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def render_movie_card(
    title: str,
    platform: str,
    media_type: str,
    reliability: str,
    release_date: str,
    rating: str,
    genre: str,
    overview: str,
) -> None:
    html = textwrap.dedent(f"""
    <div class="movie-card">
        <div class="movie-title">{title}</div>
        <div class="badges">
            <span class="badge b-netflix">{platform}</span>
            <span class="badge b-type">{media_type}</span>
            <span class="badge b-high">{reliability}</span>
        </div>
        <div class="movie-meta">📅 {release_date} • ⭐ {rating} • {genre}</div>
        <div class="movie-overview">{overview}</div>
    </div>
    """).strip()

    st.markdown(html, unsafe_allow_html=True)


items = [
    {
        "title": "Titolo Esempio 1",
        "platform": "Netflix",
        "media_type": "Serie TV",
        "reliability": "Attendibilità Alta",
        "release_date": "2026-12-01",
        "rating": "6.0",
        "genre": "Dramma",
        "overview": "Descrizione completa senza indentazione iniziale.",
    },
    {
        "title": "Titolo Esempio 2",
        "platform": "Netflix",
        "media_type": "Serie TV",
        "reliability": "Attendibilità Alta",
        "release_date": "2026-12-01",
        "rating": "7.8",
        "genre": "Thriller",
        "overview": "Seconda scheda renderizzata correttamente.",
    },
]

for item in items:
    render_movie_card(**item)
