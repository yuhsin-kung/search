import argparse
import contextlib
import html
import io
import re
import sys
import time
from urllib.parse import quote, quote_plus, unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

try:
    import search
except Exception:
    search = None

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

EPISODE_LIST_HEADINGS = [
    "Episode List",
    "Episodes",
    "List of Episodes",
    "Anime Episodes",
    "Episode guide",
    "集數",
    "集數列表",
    "各集",
    "各集列表",
]

EPISODE_STORY_HEADINGS = [
    "Plot",
    "Synopsis",
    "Summary",
    "Story",
    "Overview",
]

FANDOM_SEASON_HEADINGS = {
    1: ["Season One", "Season 1", "第一季", "第1季"],
    2: ["Season Two", "Season 2", "第二季", "第2季"],
    3: ["Season Three", "Season 3", "第三季", "第3季"],
    4: ["Season Four", "Season 4", "第四季", "第4季"],
}

SEASON_WORDS = {
    1: ("First", "One"),
    2: ("Second", "Two"),
    3: ("Third", "Three"),
    4: ("Fourth", "Four"),
    5: ("Fifth", "Five"),
    6: ("Sixth", "Six"),
    7: ("Seventh", "Seven"),
    8: ("Eighth", "Eight"),
    9: ("Ninth", "Nine"),
    10: ("Tenth", "Ten"),
}

KNOWN_EPISODE_PAGES = [
    {
        "aliases": [
            "從零開始的異世界生活",
            "从零开始的异世界生活",
            "Re:Zero",
            "Re：從零開始的異世界生活",
            "Re：从零开始的异世界生活",
            "Re:ZERO -Starting Life in Another World-",
        ],
        "pages": [
            "https://rezero.fandom.com/wiki/Season_1",
            "https://rezero.fandom.com/wiki/Anime",
        ],
        "season_episode_ranges": {
            1: (1, 25),
            2: (26, 50),
        },
    },
    {
        "aliases": [
            "86－不存在的戰區",
            "86 Eighty Six",
            "86 Eighty-Six",
            "86 -Eighty Six-",
            "エイティシックス",
        ],
        "pages": [
            "https://86-eighty-six.fandom.com/wiki/Anime",
        ],
        "season_episode_ranges": {
            1: (1, 23),
        },
    },
    {
        "aliases": [
            "排球少年",
            "排球少年！！",
            "排球少年!!",
            "Haikyuu",
            "Haikyū!!",
            "Haikyu!!",
            "ハイキュー!!",
        ],
        "pages": [
            "https://haikyuu.fandom.com/wiki/Episode_Guide",
            "https://en.wikipedia.org/wiki/List_of_Haikyu!!_episodes",
        ],
    },
]


LAST_FIND_EPISODE_SUMMARY_DIAGNOSTICS = []


def clean_text(value):
    if not value:
        return ""
    value = html.unescape(str(value))
    value = re.sub(r"\[\s*\d+\s*\]", "", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def normalize_key(value):
    value = clean_text(value).lower()
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", value)


def fetch_soup(url, timeout=20):
    if is_fandom_url(url):
        parsed = urlparse(url)
        match = re.search(r"/wiki/(.+)$", parsed.path)
        if match:
            page_title = unquote(match.group(1))
            api_url = f"{parsed.scheme}://{parsed.netloc}/api.php"
            try:
                response = requests.get(
                    api_url,
                    params={
                        "action": "parse",
                        "page": page_title,
                        "format": "json",
                        "prop": "text",
                        "redirects": 1,
                    },
                    headers=HEADERS,
                    timeout=timeout,
                )
                response.raise_for_status()
                data = response.json()
                html_text = ((data.get("parse") or {}).get("text") or {}).get("*", "")
                if html_text:
                    return BeautifulSoup(html_text, "html.parser")
            except Exception:
                pass

    response = requests.get(url, headers=HEADERS, timeout=timeout)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def is_fandom_url(url):
    host = urlparse(url).netloc.lower()
    return host.endswith(".fandom.com") or host == "fandom.com"


def slugify_query(query):
    query = query.lower()
    query = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", query)
    query = re.sub(r"-+", "-", query)
    return query.strip("-")


def guess_fandom_episode_pages(query):
    slug = slugify_query(query)
    if not re.search(r"[a-z0-9]", slug):
        return []

    compact = slug.replace("-", "")
    hosts = []
    for host_slug in [slug, compact]:
        if host_slug and host_slug not in hosts:
            hosts.append(host_slug)

    pages = []
    page_names = [
        "Season_1",
        "Season_One",
        "Anime",
        "Episodes",
        "Episode_List",
        "List_of_Episodes",
        "List_of_Anime_Episodes",
    ]
    for host in hosts:
        for page_name in page_names:
            pages.append(f"https://{host}.fandom.com/wiki/{page_name}")
    return pages


def known_episode_pages_for_query(query):
    query_key = normalize_key(query)
    if not query_key:
        return []
    pages = []
    for entry in KNOWN_EPISODE_PAGES:
        for alias in entry.get("aliases", []):
            alias_key = normalize_key(alias)
            if alias_key and (alias_key in query_key or query_key in alias_key):
                pages.extend(entry.get("pages", []))
                break
    return pages


def known_episode_range_for_query(query, season):
    query_key = normalize_key(query)
    if not query_key:
        return None
    for entry in KNOWN_EPISODE_PAGES:
        for alias in entry.get("aliases", []):
            alias_key = normalize_key(alias)
            if alias_key and (alias_key in query_key or query_key in alias_key):
                return (entry.get("season_episode_ranges") or {}).get(season)
    return None


def known_fandom_hosts_for_query(query):
    hosts = []
    for page in known_episode_pages_for_query(query):
        if is_fandom_url(page):
            host = urlparse(page).netloc.lower()
            if host and host not in hosts:
                hosts.append(host)
    return hosts


def dedupe_episode_rows_by_number(rows):
    unique_rows = []
    seen_numbers = set()
    for row in rows:
        episode_number = row.get("episode_number")
        if episode_number in seen_numbers:
            continue
        seen_numbers.add(episode_number)
        unique_rows.append(row)
    return unique_rows


def build_fandom_api_search_queries(query, season=None):
    base = clean_text(query)
    queries = []

    def add(value):
        value = clean_text(value)
        if value and value not in queries:
            queries.append(value)

    if season:
        ordinal, cardinal = SEASON_WORDS.get(int(season), (f"Season {season}", str(season)))
        add(f"Season {season} episodes")
        add(f"{ordinal} Season episodes")
        add(f"Season {cardinal} episodes")
        add(f"Season {season}")
        add(f"{ordinal} Season")
        if base:
            add(f"{base} Season {season}")
            add(f"{base} {ordinal} Season")
            add(f"{base} {ordinal} Season episodes")
        add(f"S{season} episodes")

    add("Episode Guide")
    add("Episode List")
    add("List of Episodes")
    add("Episodes")
    if base:
        add(f"{base} Episode Guide")
        add(f"{base} List of Episodes")
        add(f"{base} episodes")
    return queries


def fandom_api_search_pages(host, query, season=None, limit=8):
    if not host or not query:
        return []

    api_url = f"https://{host}/api.php"
    pages = []
    seen = set()
    for search_text in build_fandom_api_search_queries(query, season=season):
        try:
            response = requests.get(
                api_url,
                params={
                    "action": "query",
                    "format": "json",
                    "list": "search",
                    "srsearch": search_text,
                    "srlimit": limit,
                    "utf8": 1,
                },
                headers=HEADERS,
                timeout=15,
            )
            response.raise_for_status()
            data = response.json()
        except Exception:
            continue

        for item in (data.get("query") or {}).get("search", []) or []:
            title = clean_text(item.get("title", ""))
            if not title:
                continue
            title_key = title.lower()
            if not any(marker in title_key for marker in ["episode", "season", "anime", "list"]):
                continue
            page_url = f"https://{host}/wiki/{quote(title.replace(' ', '_'), safe='()!._-')}"
            if page_url in seen:
                continue
            seen.add(page_url)
            pages.append(page_url)
            if len(pages) >= limit:
                return pages
    return pages


def search_fandom_wiki_hosts(query, limit=5):
    hosts = []
    for page_url in search_fandom_pages(query, limit=limit * 3):
        host = urlparse(page_url).netloc.lower()
        if host and host not in hosts:
            hosts.append(host)
        if len(hosts) >= limit:
            break
    return hosts


def search_fandom_api_episode_pages(query, season=None, limit=12):
    hosts = known_fandom_hosts_for_query(query)
    for host in search_fandom_wiki_hosts(query, limit=4):
        if host not in hosts:
            hosts.append(host)

    pages = []
    for host in hosts:
        pages.extend(fandom_api_search_pages(host, query, season=season, limit=limit))
    return list(dict.fromkeys(pages))[:limit]


def search_fandom_pages(query, limit=8):
    if not normalize_key(query):
        return []

    search_url = "https://duckduckgo.com/html/"
    params = {
        "q": (
            f'site:fandom.com/wiki "{query}" '
            '("Episode Guide" OR "Episode List" OR "Episodes" OR "Season One" OR "Season 1" OR "Anime")'
        ),
    }
    try:
        response = requests.get(search_url, params=params, headers=HEADERS, timeout=20)
        response.raise_for_status()
    except Exception:
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    urls = []
    seen = set()
    for link in soup.select("a.result__a, a[href]"):
        href = link.get("href", "")
        match = re.search(r"uddg=([^&]+)", href)
        if match:
            href = unquote(match.group(1))
        if not href.startswith("http") or not is_fandom_url(href):
            continue
        href_key = href.lower()
        if not any(marker in href_key for marker in [
            "episode",
            "episodes",
            "episode_guide",
            "anime",
            "season",
            "list_of",
        ]):
            continue
        if href in seen:
            continue
        seen.add(href)
        urls.append(href)
        if len(urls) >= limit:
            break
    return urls


def search_web_pages(query, domains=None, limit=12):
    search_url = "https://duckduckgo.com/html/"
    domain_text = " ".join(f"site:{domain}" for domain in domains or [])
    search_text = f'{domain_text} "{query}" "Episode List" OR "Episodes" OR "Season 1" OR "第一季"'
    try:
        response = requests.get(search_url, params={"q": search_text}, headers=HEADERS, timeout=20)
        response.raise_for_status()
    except Exception:
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    urls = []
    seen = set()
    for link in soup.select("a.result__a, a[href]"):
        href = link.get("href", "")
        match = re.search(r"uddg=([^&]+)", href)
        if match:
            href = unquote(match.group(1))
        if not href.startswith("http"):
            continue
        if domains and not any(domain in urlparse(href).netloc.lower() for domain in domains):
            continue
        if href in seen:
            continue
        seen.add(href)
        urls.append(href)
        if len(urls) >= limit:
            break
    return urls


def search_wikipedia_pages(query, limit=8):
    candidates = []
    for search_text in [
        f"{query} 第一季",
        f"{query} 第1季",
        f"{query} 集數",
        f"{query} episode list",
    ]:
        try:
            response = requests.get(
                "https://zh.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "format": "json",
                    "list": "search",
                    "srsearch": search_text,
                    "srlimit": limit,
                    "utf8": 1,
                },
                headers=HEADERS,
                timeout=15,
            )
            response.raise_for_status()
            data = response.json()
        except Exception:
            continue

        for item in (data.get("query") or {}).get("search", []) or []:
            title = item.get("title", "")
            if title:
                candidates.append(f"https://zh.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}")

    return list(dict.fromkeys(candidates))[:limit]


def build_candidate_pages(query_or_url, season=None):
    if query_or_url.startswith("http"):
        return [query_or_url]

    pages = []
    known_pages = known_episode_pages_for_query(query_or_url)
    pages.extend(known_pages)
    pages.extend(search_fandom_api_episode_pages(query_or_url, season=season, limit=12))
    pages.extend(search_fandom_pages(query_or_url, limit=8))
    pages.extend(search_web_pages(query_or_url, domains=["fandom.com"], limit=12))
    pages.extend(search_wikipedia_pages(query_or_url, limit=8))
    pages.extend(search_web_pages(query_or_url, domains=["wikipedia.org"], limit=8))
    if not known_pages:
        pages.extend(guess_fandom_episode_pages(query_or_url))
    return list(dict.fromkeys(pages))


def find_heading_node(content, heading_names):
    wanted = {normalize_key(name) for name in heading_names}
    for heading in content.find_all(["h2", "h3"]):
        heading_text = clean_text(heading.get_text(" ", strip=True))
        heading_text = re.sub(r"\[\s*\]", "", heading_text)
        if normalize_key(heading_text) in wanted:
            return heading
    return None


def extract_section_text(soup, heading_names):
    content = soup.select_one(".mw-parser-output") or soup
    heading = find_heading_node(content, heading_names)
    if not heading:
        return ""

    parts = []
    for sibling in heading.find_next_siblings():
        if sibling.name in ["h2", "h3"]:
            break
        if sibling.name in ["p", "ul", "ol"]:
            text = clean_text(sibling.get_text(" ", strip=True))
            if text:
                parts.append(text)
    return "\n".join(parts).strip()


def is_episode_link(href, text):
    value = f"{href} {text}".lower()
    if any(bad in value for bad in ["category:", "file:", "special:", "template:"]):
        return False
    return bool(
        re.search(r"/wiki/(episode|ep)[_%20-]*\d+", href, re.I)
        or re.search(r"\bepisode\s*\d+\b", text, re.I)
        or re.search(r"\bep\.?\s*\d+\b", text, re.I)
    )


def is_episode_title_link_inside_list(href, text):
    if not href.startswith("/wiki/") or not text:
        return False
    value = f"{href} {text}".lower()
    bad_fragments = [
        "category:",
        "file:",
        "special:",
        "template:",
        "cour",
        "anime",
        "volume",
        "light_novel",
        "novel",
        "manga",
        "blu-ray",
        "dvd",
        "opening",
        "ending",
    ]
    if any(fragment in value for fragment in bad_fragments):
        return False
    if re.fullmatch(r"\d+", text):
        return False
    return True


def extract_episode_links(page_url, soup, max_episodes=30):
    content = soup.select_one(".mw-parser-output") or soup
    heading = find_heading_node(content, EPISODE_LIST_HEADINGS)
    if not heading:
        return []

    links = []
    seen = set()
    for sibling in heading.find_next_siblings():
        if sibling.name == "h2":
            break
        if sibling.name not in ["table", "ul", "ol", "p", "div", "center"]:
            continue

        for link in sibling.find_all("a", href=True):
            href = link.get("href", "")
            text = clean_text(link.get_text(" ", strip=True))
            if not is_episode_link(href, text) and not is_episode_title_link_inside_list(href, text):
                continue
            url = urljoin(page_url, href)
            if url in seen:
                continue
            seen.add(url)
            links.append({"title": text or href.rsplit("/", 1)[-1].replace("_", " "), "url": url})
            if max_episodes and len(links) >= max_episodes:
                return links
    return links


def extract_episode_links_from_candidate_page(page_url, soup, max_episodes=30):
    links = extract_episode_links(page_url, soup, max_episodes=max_episodes)
    if links:
        return links

    content = soup.select_one(".mw-parser-output") or soup
    page_text = clean_text(content.get_text(" ", strip=True))
    if not any(marker.lower() in page_text.lower() for marker in ["episode", "air date", "season", "episodes"]):
        return []

    links = []
    seen = set()
    for container in content.find_all(["table", "ul", "ol"]):
        container_text = clean_text(container.get_text(" ", strip=True))
        if not any(marker.lower() in container_text.lower() for marker in ["episode", "air date", "season"]):
            continue

        for link in container.find_all("a", href=True):
            href = link.get("href", "")
            text = clean_text(link.get_text(" ", strip=True))
            is_direct_episode = is_episode_link(href, text)
            is_title_link = is_episode_title_link_inside_list(href, text)
            if is_title_link and not is_direct_episode:
                row = link.find_parent("tr")
                if row:
                    first_cell = row.find(["td", "th"])
                    first_text = clean_text(first_cell.get_text(" ", strip=True)) if first_cell else ""
                    if not re.fullmatch(r"\d{1,3}", first_text):
                        is_title_link = False
            if not is_direct_episode and not is_title_link:
                continue
            url = urljoin(page_url, href)
            if url in seen:
                continue
            seen.add(url)
            links.append({"title": text or href.rsplit("/", 1)[-1].replace("_", " "), "url": url})
            if max_episodes and len(links) >= max_episodes:
                return links
    return links


def extract_wikipedia_episode_rows(page_url, soup, max_episodes=30):
    if "wikipedia.org" not in urlparse(page_url).netloc.lower():
        return []

    content = soup.select_one(".mw-parser-output") or soup
    rows = []
    seen = set()

    def previous_heading_text(node):
        for previous in node.find_all_previous(["h2", "h3"]):
            text = clean_text(previous.get_text(" ", strip=True))
            text = re.sub(r"\[\s*\]", "", text)
            if text:
                return text
        return ""

    for table in content.find_all("table"):
        table_text = clean_text(table.get_text(" ", strip=True))
        heading_text = previous_heading_text(table)
        is_episode_plot_section = normalize_key(heading_text) in {
            normalize_key("分集劇情"),
            normalize_key("分集剧情"),
            normalize_key("劇集列表"),
            normalize_key("剧集列表"),
            normalize_key("集數列表"),
            normalize_key("集数列表"),
            normalize_key("Episodes"),
        }
        if not any(marker in table_text for marker in ["集數", "標題", "劇情", "簡介", "首播", "上線", "Case"]):
            continue
        if (
            not is_episode_plot_section
            and not any(marker in table_text for marker in ["劇情", "簡介"])
            and "description" not in str(table.get("class", ""))
            and "wikiepisodetable" not in str(table.get("class", ""))
        ):
            continue

        current_episode = None
        for tr in table.find_all("tr"):
            cells = tr.find_all(["td", "th"])
            if not cells:
                continue

            cell_texts = [clean_text(cell.get_text(" ", strip=True)) for cell in cells]
            if len(cells) == 1 and current_episode and len(cell_texts[0]) >= 40:
                current_episode["summary"] = cell_texts[0]
                key = (current_episode["episode_number"], current_episode["summary"][:60])
                if key not in seen:
                    seen.add(key)
                    rows.append(current_episode)
                    current_episode = None
                    if len(rows) >= max_episodes:
                        return rows
                continue

            if len(cells) < 3:
                continue

            row_text = " ".join(cell_texts)
            if not re.search(r"^\d+\s+", row_text) and not re.search(r"第\s*\d+\s*[集話]", row_text):
                continue

            long_cells = [text for text in cell_texts if len(text) >= 40]

            number_match = re.search(r"^\s*(\d+)", cell_texts[0]) or re.search(r"第\s*(\d+)\s*[集話]", row_text)
            episode_number = int(number_match.group(1)) if number_match else len(rows) + 1
            summary = max(long_cells, key=len) if long_cells else ""
            title_candidates = [text for text in cell_texts[1:4] if 0 < len(text) < 80 and text != summary]
            title = title_candidates[0] if title_candidates else f"第 {episode_number} 集"
            if not summary:
                current_episode = {
                    "episode_number": episode_number,
                    "title": title,
                    "url": page_url,
                    "section": "Wikipedia 集數表",
                    "summary": "",
                }
                continue
            key = (episode_number, summary[:60])
            if key in seen:
                continue
            seen.add(key)
            rows.append({
                "episode_number": episode_number,
                "title": title,
                "url": page_url,
                "section": "Wikipedia 集數表",
                "summary": summary,
            })
            if len(rows) >= max_episodes:
                return rows

    return rows


def find_fandom_season_heading(content, page_url="", season=None):
    headings = content.find_all(["h2", "h3", "h4"])
    wanted_keys = set()

    if season and season in FANDOM_SEASON_HEADINGS:
        wanted_keys.update(normalize_key(value) for value in FANDOM_SEASON_HEADINGS[season])

    fragment = urlparse(page_url).fragment
    if fragment:
        wanted_keys.add(normalize_key(fragment.replace("_", " ")))

    if not wanted_keys:
        wanted_keys.update(normalize_key(value) for value in EPISODE_LIST_HEADINGS)

    for heading in headings:
        heading_text = clean_text(heading.get_text(" ", strip=True))
        heading_text = re.sub(r"\[\s*\]", "", heading_text)
        if normalize_key(heading_text) in wanted_keys:
            return heading

    return None


def find_real_season_block_by_keywords(text, season=None):
    if not text:
        return ""

    lines = [clean_text(line) for line in text.splitlines() if clean_text(line)]
    current_names = {normalize_key(name) for name in FANDOM_SEASON_HEADINGS.get(season or 1, [])}
    next_names = {normalize_key(name) for name in FANDOM_SEASON_HEADINGS.get((season or 1) + 1, [])}
    if not current_names:
        current_names = {normalize_key(name) for name in EPISODE_LIST_HEADINGS}

    start = None
    for index, line in enumerate(lines):
        if normalize_key(line) not in current_names:
            continue
        lookahead = "\n".join(lines[index:index + 80])
        if (
            "Episode Number" in lookahead
            or "Episode Title" in lookahead
            or "Original Air Date" in lookahead
            or re.search(r'\n\s*1\s*\n\s*["“]', lookahead)
            or re.search(r'\b1\s+["“][^"\n”]+["”]\s+[A-Z][a-z]+ \d{1,2},?\s+\d{4}', lookahead)
        ):
            start = index
            break

    if start is None:
        return ""

    end = len(lines)
    for index in range(start + 1, len(lines)):
        if next_names and normalize_key(lines[index]) in next_names:
            end = index
            break

    return "\n".join(lines[start:end])


def get_fandom_season_section_text(page_url, soup, season=None):
    content = soup.select_one(".mw-parser-output") or soup
    heading = find_fandom_season_heading(content, page_url=page_url, season=season)
    if heading:
        parts = []
        for sibling in heading.find_next_siblings():
            if sibling.name == "h2":
                break
            text = sibling.get_text("\n", strip=True)
            if text:
                parts.append(text)
        if parts:
            return "\n".join(parts)

    return find_real_season_block_by_keywords(
        content.get_text("\n", strip=True),
        season=season,
    )


def extract_fandom_episode_guide_rows(page_url, soup, season=None, max_episodes=30):
    if not is_fandom_url(page_url):
        return []

    content = soup.select_one(".mw-parser-output") or soup
    heading = find_fandom_season_heading(content, page_url=page_url, season=season)
    if not heading:
        return []

    rows = []
    seen = set()
    current_episode = None

    for sibling in heading.find_next_siblings():
        if sibling.name == "h2":
            break
        if sibling.name not in ["table", "ul", "ol", "p", "div", "center"]:
            continue

        for tr in sibling.find_all("tr"):
            cells = tr.find_all(["td", "th"])
            if not cells:
                continue

            cell_texts = [clean_text(cell.get_text(" ", strip=True)) for cell in cells]
            if len(cells) == 1 and current_episode and len(cell_texts[0]) >= 40:
                current_episode["summary"] = cell_texts[0]
                key = (current_episode["episode_number"], current_episode["summary"][:80])
                if key not in seen:
                    seen.add(key)
                    rows.append(current_episode)
                    current_episode = None
                    if max_episodes and len(rows) >= max_episodes:
                        return rows
                continue

            row_text = " ".join(cell_texts)
            number_match = re.search(r"^\s*(\d{1,3})\b", cell_texts[0] if cell_texts else "") or re.search(r"\bEpisode\s*(\d{1,3})\b", row_text, re.I)
            if not number_match:
                continue

            episode_number = int(number_match.group(1))
            long_cells = [text for text in cell_texts if len(text) >= 40]
            summary = max(long_cells, key=len) if long_cells else ""
            title_candidates = [
                text for text in cell_texts[1:4]
                if 0 < len(text) < 100 and text != summary and not re.fullmatch(r"\d+", text)
            ]
            title = title_candidates[0] if title_candidates else f"Episode {episode_number}"

            if not summary:
                current_episode = {
                    "episode_number": episode_number,
                    "title": title,
                    "url": page_url,
                    "section": "Fandom Episode Guide",
                    "summary": "",
                }
                continue

            key = (episode_number, summary[:80])
            if key in seen:
                continue
            seen.add(key)
            rows.append({
                "episode_number": episode_number,
                "title": title,
                "url": page_url,
                "section": "Fandom Episode Guide",
                "summary": summary,
            })
            if max_episodes and len(rows) >= max_episodes:
                return rows

    return rows


def extract_fandom_episode_guide_rows_from_text(page_url, soup, season=None, max_episodes=30):
    if not is_fandom_url(page_url):
        return []

    text = html.unescape(get_fandom_season_section_text(page_url, soup, season=season))
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    text = text.strip()
    if not text:
        return []

    section_text = text.strip()
    if not section_text:
        return []

    month_name = (
        "January|February|March|April|May|June|July|August|September|October|November|December"
    )
    date_text = rf"(?:{month_name})\s+\d{{1,2}},?\s+\d{{4}}"
    lines = [
        clean_text(line)
        for line in section_text.split("\n")
        if clean_text(line)
    ]
    header_keys = {
        normalize_key("Episode Number"),
        normalize_key("Episode Title"),
        normalize_key("Original Air Date (JP)"),
        normalize_key("Original Air Date"),
    }
    rows = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if normalize_key(line) in header_keys:
            index += 1
            continue

        compact_match = re.match(
            rf"^\s*(\d{{1,3}})\s+\"?(.+?)\"?\s+{date_text}(?:\s+(.*))?$",
            line,
            re.I,
        )
        if compact_match:
            episode_number = int(compact_match.group(1))
            title = clean_text(compact_match.group(2).strip('"'))
            summary_parts = []
            if compact_match.group(3):
                summary_parts.append(compact_match.group(3))
            lookahead = index + 1
            while lookahead < len(lines):
                next_line = lines[lookahead]
                if re.match(rf"^\s*\d{{1,3}}\s+(?:\"?.+?\"?\s+)?{date_text}", next_line, re.I):
                    break
                if re.fullmatch(r"\d{1,3}", next_line):
                    break
                if normalize_key(next_line) in header_keys:
                    lookahead += 1
                    continue
                summary_parts.append(next_line)
                lookahead += 1

            summary = clean_text(" ".join(summary_parts))
            summary = re.sub(r"^Image:\s*[^.。!?！？]{0,120}", "", summary).strip()
            if len(summary) >= 40:
                rows.append({
                    "episode_number": episode_number,
                    "title": title or f"Episode {episode_number}",
                    "url": page_url,
                    "section": "Fandom Episode Guide",
                    "summary": summary,
                })
                if max_episodes and len(rows) >= max_episodes:
                    return rows
            index = lookahead
            continue

        if re.fullmatch(r"\d{1,3}", line):
            episode_number = int(line)
            title = ""
            summary_parts = []
            lookahead = index + 1
            if lookahead < len(lines):
                title = clean_text(lines[lookahead].strip('"'))
                lookahead += 1
            if lookahead < len(lines) and re.fullmatch(date_text, lines[lookahead], re.I):
                lookahead += 1
            while lookahead < len(lines):
                next_line = lines[lookahead]
                if re.match(rf"^\s*\d{{1,3}}\s+(?:\"?.+?\"?\s+)?{date_text}", next_line, re.I):
                    break
                if re.fullmatch(r"\d{1,3}", next_line):
                    break
                if normalize_key(next_line) in header_keys:
                    lookahead += 1
                    continue
                summary_parts.append(next_line)
                lookahead += 1

            summary = clean_text(" ".join(summary_parts))
            summary = re.sub(r"^Image:\s*[^.。!?！？]{0,120}", "", summary).strip()
            if len(summary) >= 40:
                rows.append({
                    "episode_number": episode_number,
                    "title": title or f"Episode {episode_number}",
                    "url": page_url,
                    "section": "Fandom Episode Guide",
                    "summary": summary,
                })
                if max_episodes and len(rows) >= max_episodes:
                    return rows
            index = lookahead
            continue

        index += 1

    if rows:
        return rows

    episode_pattern = re.compile(
        r"(?ms)(?:^|\n)\s*(\d{1,3})\s*\n+\s*\"?([^\n\"]{2,120})\"?\s*\n+\s*(?:[A-Z][a-z]+ \d{1,2}, \d{4}|[A-Z][a-z]+ \d{1,2} \d{4}|[^\n]{0,40})\s*\n+(.*?)(?=\n\s*\d{1,3}\s*\n+\s*\"?[^\n\"]{2,120}\"?\s*\n+|$)"
    )
    for match in episode_pattern.finditer(section_text):
        episode_number = int(match.group(1))
        title = clean_text(match.group(2).strip('"'))
        summary = clean_text(match.group(3))
        summary = re.sub(r"^Image:\s*[^.。!?！？]{0,120}", "", summary).strip()
        if len(summary) < 40:
            continue
        rows.append({
            "episode_number": episode_number,
            "title": title or f"Episode {episode_number}",
            "url": page_url,
            "section": "Fandom Episode Guide",
            "summary": summary,
        })
        if max_episodes and len(rows) >= max_episodes:
            break

    return rows


def extract_episode_story(episode_url, fallback_title=""):
    soup = fetch_soup(episode_url)
    heading = soup.select_one("#firstHeading")
    title = clean_text(heading.get_text(" ", strip=True)) if heading else ""
    title = title or fallback_title or episode_url.rsplit("/", 1)[-1].replace("_", " ")

    story_parts = []
    for section in EPISODE_STORY_HEADINGS:
        text = extract_section_text(soup, [section])
        if text:
            story_parts.append((section, text))

    if not story_parts:
        return None

    section, text = story_parts[0]
    return {
        "title": title,
        "url": episode_url,
        "section": section,
        "summary": text,
    }


def score_episode_result(result):
    episodes = result.get("episodes") or []
    source_page = result.get("source_page", "")
    score = len(episodes) * 10
    if any(marker in source_page for marker in ["Episode_Guide", "Episode_List", "List_of_Episodes"]):
        score += 50
    if any(marker in source_page for marker in ["Season_1", "Season_One"]):
        score += 20
    if "(Episode)" in source_page or re.search(r"/wiki/(?:Episode|Ep)[_%20-]*\d+", source_page, re.I):
        score -= 50
    return score


def source_matches_filter(page_url, source_filter=None):
    if not source_filter:
        return True
    if source_filter == "wikipedia":
        return "wikipedia.org" in urlparse(page_url).netloc.lower()
    if source_filter == "fandom":
        return is_fandom_url(page_url)
    return True


def find_episode_summaries(query_or_url, max_episodes=None, season=None, source_filter=None):
    global LAST_FIND_EPISODE_SUMMARY_DIAGNOSTICS
    LAST_FIND_EPISODE_SUMMARY_DIAGNOSTICS = []
    candidate_pages = [
        page for page in build_candidate_pages(query_or_url, season=season)
        if source_matches_filter(page, source_filter=source_filter)
    ]
    LAST_FIND_EPISODE_SUMMARY_DIAGNOSTICS.append(
        f"查詢「{query_or_url}」找到 {len(candidate_pages)} 個候選集數頁。"
    )
    known_range = None
    if season and not query_or_url.startswith("http"):
        known_range = known_episode_range_for_query(query_or_url, season)

    seen_pages = set()
    best_result = None
    for page_url in candidate_pages:
        if page_url in seen_pages:
            continue
        seen_pages.add(page_url)

        try:
            soup = fetch_soup(page_url)
        except Exception as error:
            LAST_FIND_EPISODE_SUMMARY_DIAGNOSTICS.append(
                f"- {page_url}：連線或讀取失敗（{type(error).__name__}: {error}）"
            )
            continue

        wikipedia_rows = extract_wikipedia_episode_rows(page_url, soup, max_episodes=max_episodes or 100)
        if wikipedia_rows:
            LAST_FIND_EPISODE_SUMMARY_DIAGNOSTICS.append(
                f"- {page_url}：解析到 Wikipedia 集數資料 {len(wikipedia_rows)} 集。"
            )
            result = {
                "source_page": page_url,
                "source_name": "Wikipedia Episode List",
                "episode_count": len(wikipedia_rows),
                "total_episode_links": len(wikipedia_rows),
                "episodes": wikipedia_rows,
            }
            if best_result is None or score_episode_result(result) > score_episode_result(best_result):
                best_result = result
            continue

        if not is_fandom_url(page_url):
            LAST_FIND_EPISODE_SUMMARY_DIAGNOSTICS.append(
                f"- {page_url}：不是 Fandom 頁面，且沒有解析到 Wikipedia 集數資料。"
            )
            continue

        table_rows = extract_fandom_episode_guide_rows(page_url, soup, season=season, max_episodes=max_episodes or 100)
        text_fallback_rows = extract_fandom_episode_guide_rows_from_text(
            page_url,
            soup,
            season=season,
            max_episodes=max_episodes or 100,
        )
        fandom_rows = text_fallback_rows if len(text_fallback_rows) > len(table_rows) else table_rows
        fandom_rows = dedupe_episode_rows_by_number(fandom_rows)
        if fandom_rows:
            LAST_FIND_EPISODE_SUMMARY_DIAGNOSTICS.append(
                f"- {page_url}：解析到 Fandom Episode Guide {len(fandom_rows)} 集。"
            )
            result = {
                "source_page": page_url,
                "source_name": "Fandom Episode Guide",
                "episode_count": len(fandom_rows),
                "total_episode_links": len(fandom_rows),
                "episodes": fandom_rows,
            }
            if best_result is None or score_episode_result(result) > score_episode_result(best_result):
                best_result = result
            continue

        episode_links = extract_episode_links_from_candidate_page(page_url, soup, max_episodes=100)
        if not episode_links:
            LAST_FIND_EPISODE_SUMMARY_DIAGNOSTICS.append(
                f"- {page_url}：有讀到頁面，但沒有解析到 Episode Guide 表格或單集連結。"
            )
            continue

        episodes = []
        links_to_fetch = episode_links
        total_episode_links = len(episode_links)
        absolute_start_number = 1
        if known_range:
            start, end = known_range
            links_to_fetch = episode_links[start - 1:end]
            total_episode_links = len(links_to_fetch)
            absolute_start_number = start
        if max_episodes:
            links_to_fetch = links_to_fetch[:max_episodes]
        for index, link in enumerate(links_to_fetch, 1):
            try:
                episode = extract_episode_story(link["url"], fallback_title=link.get("title", ""))
                if episode:
                    episode["episode_number"] = index
                    if known_range:
                        episode["absolute_episode_number"] = absolute_start_number + index - 1
                    episodes.append(episode)
            except Exception:
                continue

        if episodes:
            LAST_FIND_EPISODE_SUMMARY_DIAGNOSTICS.append(
                f"- {page_url}：從單集頁解析到劇情資料 {len(episodes)} 集。"
            )
            result = {
                "source_page": page_url,
                "source_name": "Fandom 單集頁",
                "episode_count": len(episodes),
                "total_episode_links": total_episode_links,
                "episodes": episodes,
            }
            if best_result is None or score_episode_result(result) > score_episode_result(best_result):
                best_result = result

    if best_result is None:
        LAST_FIND_EPISODE_SUMMARY_DIAGNOSTICS.append("沒有任何候選頁解析出可用單集資料。")
    return best_result


def format_episode_label(number, total):
    if total and number == total:
        return f"第 {number} 集／最終回"
    return f"第 {number} 集"


def build_raw_episode_rows(result):
    total = result.get("total_episode_links", 0)
    rows = []
    for episode in result["episodes"]:
        label = format_episode_label(episode["episode_number"], total)
        rows.append({
            "label": label,
            "title": episode.get("title", ""),
            "summary": clean_text(episode.get("summary", "")),
        })
    return rows


def generate_chinese_episode_rows(rows):
    if search is None or getattr(search, "genai", None) is None or not getattr(search, "gemini_client", None):
        return None

    source_text = "\n\n".join(
        f"{row['label']}\n標題：{row['title']}\n原文劇情：{row['summary'][:1800]}"
        for row in rows
    )
    prompt = f"""
請把下面所有單集劇情整理成台灣繁體中文 TSV 表格。

要求：
1. 只根據原文內容，不要補沒有提到的劇情。
2. 每集簡介約 60 到 120 個中文字。
3. 必須輸出兩欄，欄位用 Tab 分隔。
4. 第一行固定輸出：集數\t中文單集簡介
5. 每一集都要輸出，不要省略。
6. 不要輸出 Markdown，不要用表格符號。
7. 不要保留英文轉場詞；例如 elsewhere、meanwhile 都要翻成自然的繁體中文。

單集資料：
{source_text}
"""
    for attempt in range(3):
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                response = search.generate_gemini_content_with_retry(
                    model="gemini-2.5-flash",
                    contents=prompt,
                    purpose="Gemini 批次整理中文單集簡介",
                    max_retries=3,
                )
            text = (response.text or "").strip()
            if text and "集數" in text and "中文單集簡介" in text and re.search(r"[\u4e00-\u9fff]", text):
                return text
        except Exception:
            pass
        if attempt < 2:
            time.sleep(3)
    return None


def polish_chinese_summary_text(summary):
    summary = clean_text(summary)
    replacements = {
        "elsewhere，": "另一方面，",
        "Elsewhere，": "另一方面，",
        "elsewhere,": "另一方面，",
        "Elsewhere,": "另一方面，",
        " meanwhile，": " 同時，",
        " Meanwhile，": " 同時，",
        " meanwhile,": " 同時，",
        " Meanwhile,": " 同時，",
    }
    for old, new in replacements.items():
        summary = summary.replace(old, new)
    summary = re.sub(r"\belsewhere\b\s*[,，]?", "另一方面，", summary, flags=re.IGNORECASE)
    summary = re.sub(r"\bmeanwhile\b\s*[,，]?", "同時，", summary, flags=re.IGNORECASE)
    summary = re.sub(r"，\s*，", "，", summary)
    summary = re.sub(r"，\s+", "，", summary)
    summary = re.sub(r"\s+", " ", summary)
    return summary.strip()


def normalize_translated_tsv_labels(tsv_text, rows):
    if not tsv_text:
        return tsv_text

    lines = [line for line in tsv_text.strip().splitlines() if line.strip()]
    if not lines:
        return tsv_text

    output = ["集數\t中文單集簡介"]
    data_lines = lines[1:] if "中文單集簡介" in lines[0] else lines
    for index, row in enumerate(rows):
        summary = ""
        if index < len(data_lines):
            parts = data_lines[index].split("\t", 1)
            summary = parts[1] if len(parts) > 1 else data_lines[index]
        summary = polish_chinese_summary_text(summary)
        output.append(f"{row['label']}\t{summary}")
    return "\n".join(output)


def print_tsv_episode_summaries(result):
    rows = build_raw_episode_rows(result)
    translated_tsv = generate_chinese_episode_rows(rows)
    if translated_tsv:
        print(normalize_translated_tsv_labels(translated_tsv, rows))
        return

    print("集數\t中文單集簡介")
    for row in rows:
        label = row["label"]
        summary = polish_chinese_summary_text(row["summary"])
        summary = summary.replace("\t", " ").replace("\n", " ")
        print(f"{label}\t{summary}")


def main():
    parser = argparse.ArgumentParser(description="尋找 Episode List，並輸出「集數 / 中文單集簡介」。")
    parser.add_argument("query_or_url", nargs="?", help="作品名稱，或 Fandom Anime / Episode List 網址")
    parser.add_argument("--season", type=int, default=None, help="要抓第幾季；輸入作品名稱時必填")
    parser.add_argument("--max-episodes", type=int, default=None, help="最多抓幾集；預設不限制，抓完整季")
    parser.add_argument("--debug", action="store_true", help="顯示來源頁、單集頁與原始區塊資訊")
    args = parser.parse_args()

    query_or_url = args.query_or_url
    if not query_or_url:
        query_or_url = input("請輸入作品名稱或 Fandom Episode List 網址：").strip()
    if not query_or_url:
        print("沒有輸入內容，結束。")
        return 1

    season = args.season
    if not query_or_url.startswith("http") and season is None:
        season_text = input("請輸入要抓第幾季（例如 1）：").strip()
        if season_text.isdigit():
            season = int(season_text)
        else:
            print("沒有輸入有效季數，結束。")
            return 1

    result = find_episode_summaries(query_or_url, max_episodes=args.max_episodes, season=season)
    if not result:
        print("找不到可用的 Episode List 或單集簡介。")
        return 1

    if args.debug:
        print(f"來源頁：{result['source_page']}")
        print(f"抓到集數：{result['episode_count']}")
        for episode in result["episodes"]:
            print(f"{episode['episode_number']}. {episode['title']}｜{episode['section']}｜{episode['url']}")

    print_tsv_episode_summaries(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
