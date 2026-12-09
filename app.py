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

    parts = [
        '<div class="cr-card"><div class="cr-card-flex">',
        poster_html,
        '<div style="flex:1;">',
        f'<span class="cr-tag {platform_class}">',
        safe_text(movie["platform"].upper()),
        '</span>',
        f'<span class="cr-tag {status_class}">',
        safe_text(movie["status"].upper()),
        '</span>',
        new_badge,
        '<div class="cr-film-title">',
        f'{index:02d} / {safe_text(movie["title"])}',
        '</div>',
        '<div class="cr-meta">',
        f'USCITA: {safe_text(movie["release_date"])} &nbsp; | &nbsp; ',
        f'GENERE: {safe_text(movie["genre"])} &nbsp; | &nbsp; ',
        f'IMDb: {safe_text(movie["imdb_rating"])} &nbsp; | &nbsp; ',
        f'MODELLI: {movie["provider_count"]}',
        '</div>',
        '<div class="cr-description">',
        safe_text(movie["description"]),
        '</div>',
        '</div></div></div>',
    ]

    st.markdown("".join(parts), unsafe_allow_html=True)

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
