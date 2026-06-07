import re
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup


HEADERS = {"User-Agent": "Mozilla/5.0"}


def clean_text(value):
    if not value:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def normalize_key(value):
    return re.sub(r"[^a-z0-9\u3040-\u30ff\u4e00-\u9fff]+", "", clean_text(value).lower())


def looks_like_official_url(url, title_hints):
    host = urlparse(url).netloc.lower()
    if not host or any(blocked in host for blocked in ["wikipedia.org", "fandom.com", "youtube.com"]):
        return False
    value = f"{host} {url.lower()}"
    if any(marker in value for marker in ["official", "anime", "tv", ".jp", "story", "episode"]):
        return True
    hint_keys = [normalize_key(hint) for hint in title_hints if hint]
    compact_host = normalize_key(host)
    return any(hint_key and hint_key in compact_host for hint_key in hint_keys)


def search_official_episode_pages(titles, limit=6, max_queries=6, timeout=5):
    queries = []
    for title in titles[:2]:
        queries.extend([
            f"{title} official episode",
            f"{title} story",
            f"{title} episode",
            f"{title} あらすじ",
            f"{title} 各話",
            f"{title} 公式",
        ])
    queries = queries[:max_queries]

    candidates = []
    seen = set()
    for index, query in enumerate(queries, 1):
        try:
            response = requests.get(
                "https://duckduckgo.com/html/",
                params={"q": query},
                headers=HEADERS,
                timeout=timeout,
            )
            response.raise_for_status()
        except Exception:
            continue

        soup = BeautifulSoup(response.text, "html.parser")
        for link in soup.select("a.result__a, a[href]"):
            href = link.get("href", "")
            if not href.startswith("http"):
                continue
            if href in seen or not looks_like_official_url(href, titles):
                continue
            seen.add(href)
            candidates.append(href)
            if len(candidates) >= limit:
                return candidates
    return candidates


def parse_official_episode_page(url, html_text, max_episodes=100):
    soup = BeautifulSoup(html_text, "html.parser")
    rows = []
    seen_numbers = set()
    episode_markers = re.compile(r"(?:第\s*(\d{1,3})\s*[話集]|episode\s*(\d{1,3})|ep\.?\s*(\d{1,3}))", re.I)

    for node in soup.find_all(["article", "section", "li", "div"]):
        text = clean_text(node.get_text(" ", strip=True))
        if len(text) < 45:
            continue
        if not any(marker in text.lower() for marker in ["episode", "story", "synopsis", "あらすじ", "各話", "第"]):
            continue
        match = episode_markers.search(text)
        if not match:
            continue
        episode_number = int(next(group for group in match.groups() if group))
        if episode_number in seen_numbers:
            continue
        seen_numbers.add(episode_number)

        heading = node.find(["h1", "h2", "h3", "h4"])
        title = clean_text(heading.get_text(" ", strip=True)) if heading else f"第 {episode_number} 集"
        link = node.find("a", href=True)
        episode_url = urljoin(url, link.get("href")) if link else url
        rows.append({
            "episode_number": episode_number,
            "title": title,
            "url": episode_url,
            "story_text": text,
            "summary": text,
        })
        if len(rows) >= max_episodes:
            break

    rows.sort(key=lambda row: row.get("episode_number") or 0)
    return rows


def find_official_episode_summaries(titles, season=None, expected_episode_count=None):
    titles = [title for title in titles if title]
    if not titles:
        return None

    for url in search_official_episode_pages(titles):
        try:
            response = requests.get(url, headers=HEADERS, timeout=6)
            response.raise_for_status()
        except Exception:
            continue
        episodes = parse_official_episode_page(url, response.text)
        if not episodes:
            continue
        return {
            "source_name": "官方網站單集簡介",
            "source_url": url,
            "work_title": titles[0],
            "season_number": season,
            "expected_episode_count": expected_episode_count,
            "episodes_found": len(episodes),
            "episode_count": len(episodes),
            "episodes": episodes,
        }
    return None
