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
