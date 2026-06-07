import requests
import re
import html
import random
import time
import json
import os
import math
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from datetime import date
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from difflib import SequenceMatcher
from pathlib import Path

import answer_cache

try:
    from google import genai
    from google.genai import types
except ImportError:
    genai = None
    types = None


# =========================
# 0. 基本設定
# =========================

# TMDB v3 API key 請用環境變數設定，避免把金鑰寫進程式碼。
TMDB_API_KEY = os.getenv("TMDB_API_KEY")

# Gemini API key 請用環境變數設定：
# setx GEMINI_API_KEY "你的 Gemini API key"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

TMDB_BASE_URL = "https://api.themoviedb.org/3"
ANILIST_URL = "https://graphql.anilist.co"

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

TMDB_HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

DEBUG = False
SHOW_WIKI_KEYWORDS = False
USE_YOUTUBE_AUDIO_TRANSCRIPT = os.getenv("USE_YOUTUBE_AUDIO_TRANSCRIPT", "1").strip().lower() not in {"0", "false", "no"}
MAX_GEMINI_AUDIO_FILE_BYTES = 24 * 1024 * 1024
MIN_YOUTUBE_CANDIDATE_SCORE = 90
LAST_TRANSCRIPT_FAILURE_REASON = ""
PENDING_CACHE_ANSWERS = {}
TRANSCRIPT_NAME_HINTS = [
    name.strip()
    for name in os.getenv("TRANSCRIPT_NAME_HINTS", "").split(",")
    if name.strip()
]
HOMOPHONE_TERM_HINTS = [
    item.strip()
    for item in os.getenv("HOMOPHONE_TERM_HINTS", "王靈=>亡靈,豬羅=>豬玀,白細種=>白系種,領皮=>臉皮").split(",")
    if item.strip()
]

POPULAR_CHINESE_TITLE_ALIASES = {
    "咒術": ["咒術迴戰", "Jujutsu Kaisen", "呪術廻戦"],
    "咒迴": ["咒術迴戰", "Jujutsu Kaisen", "呪術廻戦"],
    "咒術迴戰": ["咒術迴戰", "Jujutsu Kaisen", "呪術廻戦"],
    "呪術廻戦": ["咒術迴戰", "Jujutsu Kaisen", "呪術廻戦"],
    "Jujutsu Kaisen": ["咒術迴戰", "Jujutsu Kaisen", "呪術廻戦"],
    "86": ["86－不存在的戰區", "86 Eighty-Six", "エイティシックス"],
    "不存在的戰區": ["86－不存在的戰區", "86 Eighty-Six"],
    "鈴芽之旅": ["鈴芽之旅", "鈴芽的門鎖", "鈴芽戶締", "すずめの戸締まり", "Suzume"],
    "鈴芽的門鎖": ["鈴芽之旅", "鈴芽的門鎖", "鈴芽戶締", "すずめの戸締まり", "Suzume"],
    "鈴芽戶締": ["鈴芽之旅", "鈴芽的門鎖", "鈴芽戶締", "すずめの戸締まり", "Suzume"],
}

YOUTUBE_CHINESE_TITLE_ALIASES = {
    "有利的詐欺": ["有益的詐欺", "有益的欺詐", "有益的欺诈"],
    "鈴芽之旅": ["鈴芽的門鎖", "鈴芽戶締"],
    "阿凡達：水之道": ["阿凡達2", "阿凡達 2", "阿凡达2", "阿凡达 2", "阿凡達：水之道", "阿凡达：水之道"],
}

KNOWN_WORK_ALIAS_GROUPS = [
    ["咒術迴戰", "咒術", "咒迴", "Jujutsu Kaisen", "呪術廻戦"],
    ["86－不存在的戰區", "86 Eighty-Six", "エイティシックス"],
    ["鈴芽之旅", "鈴芽的門鎖", "鈴芽戶締", "すずめの戸締まり", "Suzume"],
    ["阿凡達", "Avatar", "阿凡達：水之道", "阿凡達2", "阿凡達：火與燼", "阿凡達3"],
]

KNOWN_UNRELEASED_TITLE_PATTERNS = [
    "排球少年vs小巨人",
    "排球少年對戰小巨人",
    "排球少年對決小巨人",
    "排球少年大戰小巨人",
    "排球少年!!vs小巨人",
    "排球少年!!對戰小巨人",
    "排球少年!!對決小巨人",
    "排球少年!!大戰小巨人",
    "排球少年！！vs小巨人",
    "排球少年！！對戰小巨人",
    "排球少年！！對決小巨人",
    "排球少年！！大戰小巨人",
    "排球少年vs小さな巨人",
    "排球少年!!vs小さな巨人",
    "排球少年！！vs小さな巨人",
    "劇場版排球少年vs小巨人",
    "劇場版排球少年對戰小巨人",
    "劇場版排球少年對決小巨人",
    "劇場版排球少年大戰小巨人",
    "劇場版排球少年!!vs小巨人",
    "劇場版排球少年!!對戰小巨人",
    "劇場版排球少年!!對決小巨人",
    "劇場版排球少年!!大戰小巨人",
    "劇場版排球少年！！vs小巨人",
    "劇場版排球少年！！對戰小巨人",
    "劇場版排球少年！！對決小巨人",
    "劇場版排球少年！！大戰小巨人",
    "劇場版排球少年vs小さな巨人",
    "劇場版排球少年!!vs小さな巨人",
    "劇場版排球少年！！vs小さな巨人",
]

KNOWN_ANIME_SEASON_GUIDES = [
    {
        "canonical_title": "排球少年！！",
        "work_aliases": ["排球少年", "排球少年！！", "排球少年!!", "Haikyu!!", "Haikyuu!!", "ハイキュー!!"],
        "total_seasons": 4,
        "seasons": [
            {
                "season_number": 1,
                "display_title": "排球少年！！",
                "season_display_title": "排球少年！！ 第一季",
                "aliases": ["排球少年", "排球少年！！", "排球少年!!", "Haikyu!!", "Haikyuu!!", "ハイキュー!!", "Season 1", "第一季", "第1季"],
                "episode_count": 25,
                "date": "2014-04-06",
            },
            {
                "season_number": 2,
                "display_title": "排球少年！！ 第二季",
                "aliases": ["排球少年！！ 第二季", "排球少年!! 第二季", "Haikyu!! Second Season", "Haikyuu!! Second Season", "ハイキュー!! セカンドシーズン", "セカンドシーズン", "Second Season", "第二季", "第2季"],
                "episode_count": 25,
                "date": "2015-10-04",
            },
            {
                "season_number": 3,
                "display_title": "排球少年！！ 烏野高校 VS 白鳥澤學園高校",
                "aliases": ["排球少年!! 烏野高校 VS 白鳥澤學園高校", "排球少年！！ 烏野高校 VS 白鳥澤學園高校", "烏野高校 VS 白鳥澤學園高校", "ハイキュー!! 烏野高校 VS 白鳥沢学園高校", "Karasuno High School vs Shiratorizawa Academy", "第三季", "第3季"],
                "episode_count": 10,
                "date": "2016-10-07",
            },
            {
                "season_number": 4,
                "display_title": "排球少年！！ 第四季",
                "aliases": ["排球少年！！ 第四季", "排球少年!! 第四季", "Haikyu!! To The Top", "Haikyuu!! To The Top", "ハイキュー!! TO THE TOP", "TO THE TOP", "第四季", "第4季"],
                "episode_count": 25,
                "date": "2020-01-10",
            },
        ],
    },
    {
        "canonical_title": "咒術迴戰",
        "work_aliases": ["咒術迴戰", "咒術", "咒迴", "Jujutsu Kaisen", "呪術廻戦"],
        "total_seasons": 4,
        "seasons": [
            {
                "season_number": 1,
                "display_title": "咒術迴戰（第1季）",
                "aliases": ["咒術迴戰", "Jujutsu Kaisen", "呪術廻戦"],
                "episode_count": 24,
            },
            {
                "season_number": 2,
                "display_title": "咒術迴戰 第2期",
                "aliases": ["咒術迴戰 第2期", "咒術迴戰 第二季", "懷玉·玉折", "懷玉玉折", "澀谷事變", "渋谷事変", "第2季", "第二季"],
                "episode_count": 23,
                "date": "2023",
            },
            {
                "season_number": 3,
                "display_title": "咒術迴戰 死滅迴游 前篇",
                "aliases": ["死滅迴游 前篇", "死滅回游 前編", "死滅迴遊 前篇", "死滅回遊篇", "第3季", "第三季"],
                "episode_count": 12,
                "date": "2026",
            },
            {
                "season_number": 4,
                "display_title": "咒術迴戰 死滅迴游 後篇",
                "aliases": ["死滅迴游 後篇", "死滅迴遊 後篇", "第4季", "第四季"],
                "episode_count": None,
                "date": "TBA",
            },
        ],
    }
]

gemini_client = None
if genai is not None and GEMINI_API_KEY:
    gemini_client = genai.Client(api_key=GEMINI_API_KEY)


def extract_retry_delay_seconds(error_text):
    if not error_text:
        return None

    match = re.search(r"retryDelay['\"]?\s*:\s*['\"]?(\d+)s", error_text)
    if match:
        return int(match.group(1))

    match = re.search(r"Please retry in\s+([0-9.]+)s", error_text, re.I)
    if match:
        return max(1, int(float(match.group(1))))

    return None


def is_retryable_gemini_error(error_text):
    if not error_text:
        return False
    retryable_markers = [
        "503",
        "UNAVAILABLE",
        "RESOURCE_EXHAUSTED",
        "429",
        "high demand",
        "Please retry",
        "retryDelay",
    ]
    return any(marker.lower() in error_text.lower() for marker in retryable_markers)


def get_gemini_busy_message(error_text):
    text = str(error_text or "").lower()
    if "503" in text or "unavailable" in text or "high demand" in text:
        return "Gemini 現在比較忙"
    if "429" in text or "resource_exhausted" in text:
        return "Gemini 目前請求量比較高"
    return "Gemini 暫時沒有回應"


def generate_gemini_content_with_retry(model, contents, purpose="Gemini 產生內容", max_retries=3):
    if not gemini_client:
        raise RuntimeError("Gemini client 尚未初始化")

    default_delays = [5, 10, 20]
    last_error = None

    for attempt in range(max_retries + 1):
        try:
            return gemini_client.models.generate_content(
                model=model,
                contents=contents
            )
        except Exception as e:
            last_error = e
            error_text = str(e)

            if attempt >= max_retries or not is_retryable_gemini_error(error_text):
                raise

            retry_delay = extract_retry_delay_seconds(error_text)
            if retry_delay is None:
                retry_delay = default_delays[min(attempt, len(default_delays) - 1)]

            retry_delay = min(retry_delay, 30)
            busy_message = get_gemini_busy_message(error_text)
            if "503" in error_text or "unavailable" in error_text.lower() or "high demand" in error_text.lower():
                print(f"Gemini 目前伺服器較忙，系統將等待 {retry_delay} 秒後自動重試。")
            else:
                print(f"{busy_message}，系統將等待 {retry_delay} 秒後自動重試。")
            if DEBUG:
                print(f"{purpose} 暫時失敗：{error_text}")
            time.sleep(retry_delay)

    raise last_error


def debug_startup():
    if not DEBUG:
        return

    print("\n========== Debug 檢查 ==========")
    print("目前執行的檔案：", __file__)

    if not TMDB_API_KEY:
        print("目前讀到的 TMDB_API_KEY：尚未設定")
    else:
        print("目前讀到的 TMDB_API_KEY 前五碼：", TMDB_API_KEY[:5])

    if not GEMINI_API_KEY:
        print("目前讀到的 GEMINI_API_KEY：尚未設定")
    else:
        print("目前讀到的 GEMINI_API_KEY：已設定")

    print("================================\n")


def remember_cache_candidate(cache_type, payload, answer_text):
    if cache_type == "story_summary" and is_no_complete_story_info(answer_text):
        print("這次沒有產生完整劇情精華，不存入第二則劇情精華快取。")
        return
    if answer_text:
        PENDING_CACHE_ANSWERS[cache_type] = {
            "payload": payload,
            "answer_text": answer_text,
        }


def get_manual_cache_title_from_package(package):
    selected = (package or {}).get("selected_work") or {}
    return selected.get("display_title") or selected.get("title") or ""


def get_manual_cache_title_from_option(selected_option):
    selected_option = selected_option or {}
    representative = selected_option.get("representative") or {}
    return selected_option.get("display_title") or representative.get("title") or ""


def get_manual_cache_season(value):
    if not value:
        return None
    return value.get("season_number") or parse_season_number_from_title(value.get("display_title", ""))


# =========================
# 1. JSON 工具與搜尋關鍵字工具
# =========================

def extract_json_array(text):
    if not text:
        return None

    text = text.strip()

    if text.startswith("```"):
        text = text.replace("```json", "").replace("```JSON", "").replace("```", "").strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    match = re.search(r"\[.*\]", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return None

    return None

# =========================
# 2. 文字清洗
# =========================

def clean_text(text):
    if not text:
        return "目前沒有簡介"

    text = html.unescape(text)
    text = re.sub(r"<.*?>", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def normalize_for_match(text):
    if not text:
        return ""

    text = text.lower()
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]+", "", text)
    return text


def similarity(a, b):
    return SequenceMatcher(None, normalize_for_match(a), normalize_for_match(b)).ratio()


def add_unique_text(values, value):
    if not value:
        return

    value = str(value).strip()
    if not value:
        return

    value_key = normalize_for_match(value)
    if not value_key:
        return

    existing_keys = {normalize_for_match(item) for item in values}
    if value_key not in existing_keys:
        values.append(value)


def get_item_match_texts(item):
    texts = []
    for value in [
        item.get("title", ""),
        item.get("original_title", ""),
        item.get("display_title", ""),
    ]:
        add_unique_text(texts, value)

    for alias in item.get("aliases", []) or []:
        add_unique_text(texts, alias)

    return texts


def score_texts_against_keyword(texts, keyword):
    keyword_key = normalize_for_match(keyword)
    if not keyword_key:
        return 0

    best_score = 0
    for text in texts:
        text_key = normalize_for_match(text)
        if not text_key:
            continue

        score = similarity(text, keyword)
        is_short_numeric_keyword = keyword_key.isdigit() and len(keyword_key) <= 2

        if is_short_numeric_keyword and keyword_key != text_key:
            if keyword_key in text_key:
                score = min(score, 0.25)
            best_score = max(best_score, score)
            continue

        if keyword_key == text_key:
            score += 0.7
        elif keyword_key in text_key:
            score += 0.4
        elif text_key in keyword_key:
            score += 0.25

        best_score = max(best_score, score)

    return best_score


def get_matching_known_alias_group(search_keywords):
    keyword_keys = {normalize_for_match(keyword) for keyword in search_keywords or []}
    for alias_group in KNOWN_WORK_ALIAS_GROUPS:
        alias_keys = {normalize_for_match(alias) for alias in alias_group}
        if keyword_keys & alias_keys:
            return alias_group
    return None


def item_matches_known_alias_group(item, alias_group):
    if not alias_group:
        return True

    item_texts = get_item_match_texts(item)
    item_keys = [normalize_for_match(text) for text in item_texts]
    alias_keys = [normalize_for_match(alias) for alias in alias_group]

    for item_key in item_keys:
        if not item_key:
            continue
        for alias_key in alias_keys:
            if not alias_key:
                continue
            if alias_key in item_key or item_key in alias_key:
                return True

    return False


def is_avatar_movie_alias_group(alias_group):
    alias_keys = {normalize_for_match(alias) for alias in alias_group or []}
    return normalize_for_match("阿凡達") in alias_keys and normalize_for_match("Avatar") in alias_keys


def item_matches_known_work_constraints(item, alias_group):
    if not item_matches_known_alias_group(item, alias_group):
        return False

    if is_avatar_movie_alias_group(alias_group):
        work_type = get_effective_work_type(item) or item.get("type", "")
        if work_type != "電影":
            return False

        origin_countries = item.get("origin_country") or item.get("origin_countries") or []
        if isinstance(origin_countries, str):
            origin_countries = [origin_countries]
        if origin_countries and "US" not in origin_countries:
            return False

    return True


def is_tba_or_undated_item(item):
    if not item:
        return False

    values = [
        item.get("date", ""),
        item.get("status", ""),
        item.get("title", ""),
        item.get("original_title", ""),
    ]
    text_key = normalize_for_match(" ".join(str(value) for value in values if value))
    if any(normalize_for_match(pattern) in text_key for pattern in KNOWN_UNRELEASED_TITLE_PATTERNS):
        return True

    tba_markers = [
        "tba",
        "tbd",
        "未定",
        "待定",
        "日期未定",
        "放送時期未定",
    ]
    return any(normalize_for_match(marker) in text_key for marker in tba_markers)


def is_future_release_date(date_value, today=None):
    if not date_value:
        return False

    today = today or date.today()
    date_text = str(date_value).strip()

    full_date_match = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", date_text)
    if full_date_match:
        year, month, day = (int(part) for part in full_date_match.groups())
        try:
            return date(year, month, day) > today
        except ValueError:
            return False

    year_match = re.fullmatch(r"\s*(\d{4})\s*", date_text)
    if year_match:
        return int(year_match.group(1)) > today.year

    return False


def is_future_release_item(item, today=None):
    if not item:
        return False
    return is_future_release_date(item.get("date", ""), today=today)


def is_tba_or_undated_option(option):
    if not option:
        return False

    if is_tba_or_undated_item(option.get("representative") or {}) or is_future_release_item(option.get("representative") or {}):
        return True
    for item in option.get("related_sources", []) or []:
        if is_tba_or_undated_item(item) or is_future_release_item(item):
            return True
    fallback_item = {"title": option.get("display_title", ""), "date": option.get("date", "")}
    return is_tba_or_undated_item(fallback_item) or is_future_release_item(fallback_item)


def get_option_texts(option):
    if not option:
        return []

    texts = []
    add_unique_text(texts, option.get("display_title", ""))
    representative = option.get("representative") or {}
    for value in get_item_match_texts(representative):
        add_unique_text(texts, value)
    for item in option.get("related_sources", []) or []:
        for value in get_item_match_texts(item):
            add_unique_text(texts, value)
    return texts


def normalize_anime_guide_key(text):
    return normalize_youtube_match_text(normalize_common_title_text(text or ""))


def find_known_anime_season_info(option_or_title):
    if not option_or_title:
        return None

    if isinstance(option_or_title, dict):
        option = option_or_title
        work_type = option.get("type") or (option.get("representative") or {}).get("type")
        if work_type and work_type != "動漫":
            return None
        texts = get_option_texts(option)
    else:
        texts = [str(option_or_title)]

    text_keys = [normalize_anime_guide_key(text) for text in texts if text]
    if not text_keys:
        return None

    for guide in KNOWN_ANIME_SEASON_GUIDES:
        work_alias_keys = [normalize_anime_guide_key(alias) for alias in guide.get("work_aliases", [])]
        if not any(alias_key and any(alias_key in text_key for text_key in text_keys) for alias_key in work_alias_keys):
            continue

        seasons = list(guide.get("seasons", []))
        # 先判斷有明確篇章名/季名的續季，再判斷只有主標題的第一季。
        seasons = [season for season in seasons if season.get("season_number") != 1] + [
            season for season in seasons if season.get("season_number") == 1
        ]
        for season in seasons:
            for alias in season.get("aliases", []):
                alias_key = normalize_anime_guide_key(alias)
                if not alias_key:
                    continue

                for text_key in text_keys:
                    if text_key == alias_key or alias_key in text_key:
                        # 避免「劇場版」或其他續季只因為含主標題被當成第一季。
                        if season.get("season_number") == 1 and text_key != alias_key and alias_key in work_alias_keys:
                            continue
                        return {
                            "canonical_title": guide.get("canonical_title"),
                            "total_seasons": guide.get("total_seasons"),
                            **season,
                        }

    return None


def apply_known_anime_season_metadata(option):
    if not option:
        return option

    season_info = find_known_anime_season_info(option)
    if not season_info:
        return option

    option["season_number"] = season_info.get("season_number")
    option["known_total_seasons"] = season_info.get("total_seasons")
    if season_info.get("episode_count"):
        option["episode_count"] = season_info.get("episode_count")
    should_apply_known_title_fields = season_info.get("canonical_title") == "排球少年！！"
    if should_apply_known_title_fields and season_info.get("date"):
        option["date"] = season_info.get("date")

    option["season_display_title"] = season_info.get("season_display_title") or season_info.get("display_title")
    if should_apply_known_title_fields and season_info.get("display_title"):
        option["display_title"] = season_info.get("display_title")

    representative = option.get("representative") or {}
    if representative:
        representative["season_number"] = option.get("season_number")
        representative["known_total_seasons"] = option.get("known_total_seasons")
        if option.get("episode_count"):
            representative["episode_count"] = option.get("episode_count")
        if should_apply_known_title_fields and season_info.get("date"):
            representative["date"] = season_info.get("date")

    for item in option.get("related_sources", []) or []:
        item["season_number"] = option.get("season_number")
        item["known_total_seasons"] = option.get("known_total_seasons")
        if option.get("episode_count"):
            item["episode_count"] = option.get("episode_count")
        if should_apply_known_title_fields and season_info.get("date"):
            item["date"] = season_info.get("date")

    return option


# =========================
# 3. 作品類型判斷
# =========================

def get_work_type(item, tmdb_type):
    genre_ids = item.get("genre_ids", [])

    if tmdb_type == "movie":
        return "電影"

    if 16 in genre_ids:
        return "動漫"

    if tmdb_type == "tv":
        return "影集"

    return "未知"


def get_effective_work_type(item):
    if not item:
        return ""
    if item.get("source") == "TMDB Movie" or item.get("anime_format") == "MOVIE":
        return "電影"
    return item.get("type", "")


# =========================
# 4. 排序邏輯
# =========================

def calculate_rank(title, keyword, item):
    popularity = item.get("popularity", 0) or 0
    score = item.get("vote_average", 0) or 0
    vote_count = item.get("vote_count", 0) or 0

    rank = popularity + score * 3 + vote_count * 0.01

    title_lower = title.lower()
    keyword_lower = keyword.lower()

    if title_lower == keyword_lower:
        rank += 100
    elif keyword_lower and keyword_lower in title_lower:
        rank += 50

    return rank


def calculate_anime_rank(title, romaji_title, english_title, native_title, keyword, item):
    popularity = item.get("popularity") or 0
    score = item.get("averageScore") or 0

    rank = popularity * 0.01 + score * 0.5

    titles = [
        title,
        romaji_title,
        english_title,
        native_title
    ]
    for synonym in item.get("synonyms", []) or []:
        add_unique_text(titles, synonym)

    for t in titles:
        if not t:
            continue

        if keyword.lower() == t.lower():
            rank += 100
        elif keyword.lower() in t.lower():
            rank += 50

    return rank


# =========================
# 5. TMDB 資料整理
# =========================

def get_tmdb_detail_overview(tmdb_id, media_type, language="en-US"):
    """
    TMDB 搜尋結果在 zh-TW 沒有簡介時，改抓詳細頁的英文簡介當備用。
    media_type 可填 movie 或 tv。
    """
    if not tmdb_id:
        return ""

    if media_type == "movie":
        url = f"{TMDB_BASE_URL}/movie/{tmdb_id}"
    elif media_type == "tv":
        url = f"{TMDB_BASE_URL}/tv/{tmdb_id}"
    else:
        return ""

    params = {
        "api_key": TMDB_API_KEY,
        "language": language
    }

    try:
        response = requests.get(url, params=params, headers=TMDB_HEADERS, timeout=10)

        if DEBUG:
            print(f"TMDB {media_type} 詳細資料狀態碼：", response.status_code)
            print(f"TMDB {media_type} 詳細資料回傳前 200 字：", response.text[:200])

        response.raise_for_status()
        data = response.json()
        return data.get("overview", "") or ""

    except Exception:
        return ""


def normalize_movie(item, keyword=""):
    title = item.get("title") or item.get("original_title") or "未知標題"

    overview = item.get("overview") or ""
    if not overview:
        overview = get_tmdb_detail_overview(
            item.get("id"),
            media_type="movie",
            language="en-US"
        )

    return {
        "tmdb_id": item.get("id"),
        "anilist_id": None,
        "jikan_id": None,
        "type": get_work_type(item, "movie"),
        "title": title,
        "original_title": item.get("original_title", ""),
        "date": item.get("release_date") or "未知日期",
        "overview": clean_text(overview),
        "score": item.get("vote_average", 0) or 0,
        "popularity": item.get("popularity", 0) or 0,
        "origin_country": item.get("origin_country", []),
        "source": "TMDB Movie",
        "rank_score": calculate_rank(title, keyword, item)
    }


def is_stage_or_live_movie_item(item):
    """
    TMDB Movie 會收錄舞台劇影像、現場演出、live band 或主題樂園 4D 體驗。
    這些不屬於一般動畫電影搜尋結果，避免混進作品選單。
    """
    title = item.get("title") or ""
    original_title = item.get("original_title") or ""
    text = f"{title} {original_title}"
    text_key = normalize_for_match(text)

    stage_markers = [
        "舞台",
        "stage",
        "stageplay",
        "withliveband",
        "liveband",
        "the real 4-d",
        "the real 4d",
        "real4d",
        "real4-d",
        "真實4d",
        "真實 4d",
        "4-d",
        "4d",
        "ユニバーサルスタジオ",
        "universal studios",
    ]
    return any(normalize_for_match(marker) in text_key for marker in stage_markers)


def normalize_tv(item, keyword=""):
    title = item.get("name") or item.get("original_name") or "未知標題"

    overview = item.get("overview") or ""
    if not overview:
        overview = get_tmdb_detail_overview(
            item.get("id"),
            media_type="tv",
            language="en-US"
        )

    return {
        "tmdb_id": item.get("id"),
        "anilist_id": None,
        "jikan_id": None,
        "type": get_work_type(item, "tv"),
        "title": title,
        "original_title": item.get("original_name", ""),
        "date": item.get("first_air_date") or "未知日期",
        "overview": clean_text(overview),
        "score": item.get("vote_average", 0) or 0,
        "popularity": item.get("popularity", 0) or 0,
        "origin_country": item.get("origin_country", []),
        "source": "TMDB TV",
        "rank_score": calculate_rank(title, keyword, item)
    }


# =========================
# 6. AniList 資料整理
# =========================

def normalize_anilist_anime(item, keyword=""):
    title_info = item.get("title", {}) or {}

    romaji_title = title_info.get("romaji") or ""
    english_title = title_info.get("english") or ""
    native_title = title_info.get("native") or ""
    aliases = []
    for value in [romaji_title, english_title, native_title]:
        add_unique_text(aliases, value)
    for synonym in item.get("synonyms", []) or []:
        add_unique_text(aliases, synonym)

    title = english_title or romaji_title or native_title or "未知標題"

    start_date = item.get("startDate", {}) or {}
    year = start_date.get("year") or "未知年份"

    description = clean_text(item.get("description"))

    score = item.get("averageScore") or 0
    popularity = item.get("popularity") or 0
    anime_format = item.get("format")
    work_type = "電影" if anime_format == "MOVIE" else "動漫"

    return {
        "tmdb_id": None,
        "anilist_id": item.get("id"),
        "jikan_id": item.get("idMal"),
        "mal_id": item.get("idMal"),
        "type": work_type,
        "title": title,
        "original_title": native_title or romaji_title,
        "date": year,
        "overview": description,
        "episode_count": item.get("episodes"),
        "anime_format": anime_format,
        "anime_season": item.get("season"),
        "anime_season_year": item.get("seasonYear"),
        "score": round(score / 10, 2) if score else 0,
        "popularity": popularity,
        "source": "AniList",
        "aliases": aliases,
        "rank_score": calculate_anime_rank(
            title,
            romaji_title,
            english_title,
            native_title,
            keyword,
            item
        )
    }


# =========================
# 8. 搜尋電影、影集、動漫
# =========================

def check_tmdb_api_key():
    if not TMDB_API_KEY:
        return False
    return True


def search_movies(keyword):
    if not check_tmdb_api_key():
        print("尚未設定 TMDB_API_KEY，略過電影搜尋")
        return []

    url = f"{TMDB_BASE_URL}/search/movie"

    params = {
        "api_key": TMDB_API_KEY,
        "query": keyword,
        "language": "zh-TW"
    }

    try:
        response = requests.get(url, params=params, headers=TMDB_HEADERS, timeout=10)

        if DEBUG:
            print("TMDB Movie 狀態碼：", response.status_code)
            print("TMDB Movie 回傳前 200 字：", response.text[:200])

        response.raise_for_status()
        data = response.json()

        results = []
        for item in data.get("results", []):
            if is_stage_or_live_movie_item(item):
                continue
            results.append(normalize_movie(item, keyword))

        return results

    except requests.exceptions.RequestException as e:
        print(f"搜尋電影時發生連線錯誤：{e}")
        return []
    except ValueError:
        print("搜尋電影時回傳資料不是有效 JSON")
        return []
    except Exception as e:
        print(f"搜尋電影時發生未知錯誤：{e}")
        return []


def search_tv(keyword):
    if not check_tmdb_api_key():
        print("尚未設定 TMDB_API_KEY，略過影集搜尋")
        return []

    url = f"{TMDB_BASE_URL}/search/tv"

    params = {
        "api_key": TMDB_API_KEY,
        "query": keyword,
        "language": "zh-TW"
    }

    try:
        response = requests.get(url, params=params, headers=TMDB_HEADERS, timeout=10)

        if DEBUG:
            print("TMDB TV 狀態碼：", response.status_code)
            print("TMDB TV 回傳前 200 字：", response.text[:200])

        response.raise_for_status()
        data = response.json()

        results = []
        for item in data.get("results", []):
            results.append(normalize_tv(item, keyword))

        return results

    except requests.exceptions.RequestException as e:
        print(f"搜尋影集時發生連線錯誤：{e}")
        return []
    except ValueError:
        print("搜尋影集時回傳資料不是有效 JSON")
        return []
    except Exception as e:
        print(f"搜尋影集時發生未知錯誤：{e}")
        return []


def search_anime_anilist(keyword):
    query = """
    query ($search: String) {
      Page(page: 1, perPage: 5) {
        media(search: $search, type: ANIME, sort: POPULARITY_DESC) {
          id
          idMal
          title {
            romaji
            english
            native
          }
          synonyms
          format
          description(asHtml: false)
          startDate {
            year
          }
          episodes
          season
          seasonYear
          averageScore
          popularity
          siteUrl
        }
      }
    }
    """

    variables = {
        "search": keyword
    }

    try:
        response = requests.post(
            ANILIST_URL,
            json={
                "query": query,
                "variables": variables
            },
            headers=HEADERS,
            timeout=10
        )

        response.raise_for_status()
        data = response.json()

        if "errors" in data:
            print("AniList 搜尋發生錯誤：", data["errors"])
            return []

        anime_items = data.get("data", {}).get("Page", {}).get("media", [])

        results = []
        for item in anime_items:
            if item.get("format") in {"SPECIAL", "OVA", "ONA"}:
                continue
            results.append(normalize_anilist_anime(item, keyword))

        return results

    except requests.exceptions.RequestException as e:
        print(f"搜尋 AniList 動漫時發生連線錯誤：{e}")
        return []
    except ValueError:
        print("搜尋 AniList 動漫時回傳資料不是有效 JSON")
        return []
    except Exception as e:
        print(f"搜尋 AniList 動漫時發生未知錯誤：{e}")
        return []


# =========================
# 9. 搜尋結果處理
# =========================

def remove_duplicate_results(results):
    unique_results = []
    seen_keys = set()

    for item in results:
        title_key = normalize_for_match(item.get("title", ""))
        original_key = normalize_for_match(item.get("original_title", ""))
        source_key = item.get("source", "")

        key = title_key or original_key
        if not key:
            continue

        # TMDB 同一部作品通常有 id，優先用 id 判斷
        if item.get("tmdb_id"):
            key = f"tmdb-{item.get('tmdb_id')}"
        elif item.get("anilist_id"):
            key = f"anilist-{item.get('anilist_id')}"
        elif item.get("jikan_id"):
            key = f"jikan-{item.get('jikan_id')}"
        else:
            key = f"{source_key}-{key}"

        if key in seen_keys:
            continue

        seen_keys.add(key)
        unique_results.append(item)

    return unique_results


def filter_relevant_results(results, search_keywords, min_score=0.35, user_keyword=""):
    filtered_results = []
    known_alias_group = get_matching_known_alias_group(search_keywords)
    user_keyword_key = normalize_for_match(user_keyword)
    use_user_anchor = len(user_keyword_key) >= 4

    for item in results:
        if is_tba_or_undated_item(item) or is_future_release_item(item):
            continue

        if known_alias_group and not item_matches_known_work_constraints(item, known_alias_group):
            continue

        best_score = 0
        match_texts = get_item_match_texts(item)
        user_score = score_texts_against_keyword(match_texts, user_keyword) if user_keyword else 0

        for keyword in search_keywords:
            best_score = max(best_score, score_texts_against_keyword(match_texts, keyword))

        if use_user_anchor and user_score < 0.45 and best_score < 1.15:
            continue

        if best_score >= min_score:
            item["match_score"] = round(best_score, 3)
            item["user_match_score"] = round(user_score, 3)
            filtered_results.append(item)

    return filtered_results


def get_source_priority(item):
    source = item.get("source", "")

    if source in ["TMDB Movie", "TMDB TV"]:
        return 1
    if source == "AniList":
        return 2
    return 9


def extract_year(date_value):
    if not date_value:
        return "未知年份"

    date_text = str(date_value)
    match = re.search(r"\d{4}", date_text)

    if match:
        return match.group(0)

    return "未知年份"


def find_best_keyword_match(item, search_keywords):
    best_keyword = ""
    best_score = 0
    match_texts = get_item_match_texts(item)

    for keyword in search_keywords:
        current_score = score_texts_against_keyword(match_texts, keyword)

        if current_score > best_score:
            best_score = current_score
            best_keyword = keyword

    return best_keyword, best_score


def remove_cross_source_duplicates(results, search_keywords):
    """
    搜尋結果顯示用：去除跨資料來源重複作品。
    例如同一部作品同時出現在 TMDB、AniList 時，只留一筆給使用者選。
    注意：這只影響「搜尋結果列表」，不影響後續多來源彙整。
    """
    grouped = {}

    for item in results:
        work_type = item.get("type", "")
        year = extract_year(item.get("date", ""))
        best_keyword, best_score = find_best_keyword_match(item, search_keywords)

        if best_score >= 0.45:
            key = f"{work_type}-{year}-{normalize_for_match(best_keyword)}"
        else:
            title = item.get("title", "")
            original_title = item.get("original_title", "")
            key = f"{work_type}-{year}-{normalize_for_match(title)}-{normalize_for_match(original_title)}"

        if key not in grouped:
            grouped[key] = item
        else:
            old_item = grouped[key]
            old_priority = get_source_priority(old_item)
            new_priority = get_source_priority(item)

            if new_priority < old_priority:
                grouped[key] = item
            elif new_priority == old_priority:
                old_score = old_item.get("rank_score", 0)
                new_score = item.get("rank_score", 0)

                if new_score > old_score:
                    grouped[key] = item

    return list(grouped.values())


def get_display_group_key(item):
    mal_id = item.get("mal_id") or item.get("jikan_id")
    if mal_id:
        return f"mal-{mal_id}"

    if item.get("tmdb_id"):
        return f"tmdb-{item.get('source', '')}-{item.get('tmdb_id')}"

    if item.get("anilist_id"):
        return f"anilist-{item.get('anilist_id')}"

    year = extract_year(item.get("date", ""))
    title_key = normalize_for_match(item.get("title", ""))
    original_key = normalize_for_match(item.get("original_title", ""))
    return f"{item.get('type', '')}-{year}-{title_key}-{original_key}"


def choose_group_representative(items):
    return sorted(
        items,
        key=lambda x: (
            get_source_priority(x),
            -x.get("match_score", 0),
            -x.get("rank_score", 0),
            -x.get("popularity", 0),
        ),
    )[0]


def can_merge_into_display_group(item, group_items):
    representative = choose_group_representative(group_items)

    item_type = get_effective_work_type(item)
    representative_type = get_effective_work_type(representative)
    if item_type and representative_type and item_type != representative_type:
        return False

    item_year = extract_year(item.get("date", ""))
    representative_year = extract_year(representative.get("date", ""))
    if item_year != "未知年份" and representative_year != "未知年份" and item_year != representative_year:
        return False

    item_mal_id = item.get("mal_id") or item.get("jikan_id")
    representative_mal_id = representative.get("mal_id") or representative.get("jikan_id")
    if item_mal_id and representative_mal_id:
        return item_mal_id == representative_mal_id

    group_texts = []
    for group_item in group_items:
        for value in get_item_match_texts(group_item):
            add_unique_text(group_texts, value)

    item_texts = get_item_match_texts(item)
    best_score = 0
    for keyword in item_texts:
        best_score = max(best_score, score_texts_against_keyword(group_texts, keyword))

    return best_score >= 0.8


def group_results_for_display(sorted_results):
    groups = []

    for item in sorted_results:
        group_key = get_display_group_key(item)
        matched_group = None

        for group in groups:
            if group["keys"].get(group_key) or can_merge_into_display_group(item, group["items"]):
                matched_group = group
                break

        if matched_group is None:
            matched_group = {"keys": {}, "items": []}
            groups.append(matched_group)

        matched_group["keys"][group_key] = True
        matched_group["items"].append(item)

    return [group["items"] for group in groups]


def is_same_selected_work(candidate, selected, search_keywords):
    """
    多來源彙整用：判斷候選資料是否和使用者選定的是同一部作品。
    這裡會比較作品類型、年份與標題相似度，避免把第二季或無關作品混進來。
    """
    selected_type = selected.get("type", "")
    candidate_type = candidate.get("type", "")

    if selected_type and candidate_type and selected_type != candidate_type:
        return False

    selected_year = extract_year(selected.get("date", ""))
    candidate_year = extract_year(candidate.get("date", ""))

    if selected_year != "未知年份" and candidate_year != "未知年份":
        if selected_year != candidate_year:
            return False

    selected_title = selected.get("title", "")
    selected_original = selected.get("original_title", "")

    compare_keywords = []
    for value in [selected_title, selected_original] + (selected.get("aliases", []) or []) + search_keywords:
        add_unique_text(compare_keywords, value)

    best_score = 0
    match_texts = get_item_match_texts(candidate)

    for keyword in compare_keywords:
        best_score = max(best_score, score_texts_against_keyword(match_texts, keyword))

    candidate["intro_match_score"] = round(best_score, 3)

    return best_score >= 0.35


def collect_related_source_items(selected):
    """
    使用者選定作品後，重新搜尋同一部作品在不同資料來源的資料。
    目標是保留 TMDB、AniList 等不同來源，交給 Gemini 彙整成中文作品介紹。
    """
    base_keywords = []

    for value in [
        selected.get("title", ""),
        selected.get("original_title", ""),
        selected.get("display_title", ""),
    ] + (selected.get("aliases", []) or []):
        add_unique_text(base_keywords, value)

    wiki_keywords = []
    for value in base_keywords:
        for keyword in generate_search_keywords_by_wikipedia(value, max_keywords=8, use_gemini=False):
            if keyword and keyword not in wiki_keywords:
                wiki_keywords.append(keyword)

    search_keywords = []
    for value in base_keywords + wiki_keywords:
        add_unique_text(search_keywords, value)

    search_keywords = search_keywords[:12]

    related_results = []

    for keyword in search_keywords:
        related_results += search_movies(keyword)
        related_results += search_tv(keyword)
        related_results += search_anime_anilist(keyword)

    related_results = remove_duplicate_results(related_results)

    same_work_items = []
    for item in related_results:
        if is_same_selected_work(item, selected, search_keywords):
            same_work_items.append(item)

    # 確保使用者選定的那筆一定在資料包裡
    selected_key = (
        selected.get("source"),
        selected.get("tmdb_id"),
        selected.get("anilist_id"),
        selected.get("jikan_id"),
        selected.get("title")
    )

    existing_keys = set()
    for item in same_work_items:
        key = (
            item.get("source"),
            item.get("tmdb_id"),
            item.get("anilist_id"),
            item.get("jikan_id"),
            item.get("title")
        )
        existing_keys.add(key)

    if selected_key not in existing_keys:
        selected_copy = dict(selected)
        selected_copy["intro_match_score"] = 1.0
        same_work_items.insert(0, selected_copy)

    # 同一個資料來源如果有多筆，只留最像選定作品、或排序分數最高的那筆
    best_by_source = {}

    for item in same_work_items:
        source = item.get("source", "未知來源")
        old_item = best_by_source.get(source)

        if old_item is None:
            best_by_source[source] = item
            continue

        old_score = (old_item.get("intro_match_score", 0), old_item.get("rank_score", 0))
        new_score = (item.get("intro_match_score", 0), item.get("rank_score", 0))

        if new_score > old_score:
            best_by_source[source] = item

    sorted_items = sorted(
        best_by_source.values(),
        key=lambda x: (get_source_priority(x), -x.get("intro_match_score", 0))
    )

    return sorted_items[:5]


def clean_final_intro_text(text):
    """
    移除 Gemini 偶爾仍然輸出的「適合觀眾」區塊，並強制作品介紹最多 300 字。
    """
    if not text:
        return text

    patterns = [
        r"\n適合觀眾[：:]\s*[\s\S]*$",
        r"\n適合對象[：:]\s*[\s\S]*$",
        r"\n推薦觀眾[：:]\s*[\s\S]*$",
    ]

    cleaned = reduce_unnecessary_quote_marks(text.strip())
    cleaned = remove_casting_info_from_intro(cleaned)
    for pattern in patterns:
        cleaned = re.sub(pattern, "", cleaned).strip()

    cleaned = enforce_intro_overview_limit(cleaned, max_chars=300)
    return cleaned


def remove_casting_info_from_intro(text):
    """
    第一則作品介紹只保留角色與劇情，不保留演員、配音或聲優資訊。
    """
    if not text:
        return text

    cast_patterns = [
        r"[（(][^（）()]{1,30}(?:飾演|饰演|主演|配音|聲演|声演|聲優|声优)[^（）()]{0,12}[）)]",
        r"[（(][^（）()]{1,20}\s+飾[^（）()]{0,12}[）)]",
    ]
    cleaned = text
    for pattern in cast_patterns:
        cleaned = re.sub(pattern, "", cleaned)
    cleaned = re.sub(r"\s+([，。！？；：、])", r"\1", cleaned)
    cleaned = re.sub(r"([（(])\s+|\s+([）)])", lambda m: m.group(1) or m.group(2), cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip()


def reduce_unnecessary_quote_marks(text):
    if not text:
        return text

    quoted_terms_to_unquote = [
        "86區人民",
        "86區",
        "先鋒戰隊",
        "破壞者",
        "軍團",
        "辛",
        "蕾娜",
        "白系種",
        "豬玀",
        "凌海市",
        "四方集團",
        "季凡",
        "季平",
        "季廷山",
        "莫文聲",
        "莫文華",
        "蕭局",
    ]
    for term in quoted_terms_to_unquote:
        text = text.replace(f"「{term}」", term)
        text = text.replace(f"『{term}』", term)
        text = text.replace(f"《{term}》", term)

    return text


def clean_intro_overview_opening(overview):
    """
    移除第一則作品介紹開頭常見的「本季、這季」等空泛導語句，
    讓介紹直接進入劇情內容。
    """
    if not overview:
        return overview

    cleaned = overview.strip()

    season_opening = r"(?:在|於)?(?:本季|這季|此季|該季|本季度|這一季|這個季度|這個季節)(?:中|裡|內)?"
    cleaned = re.sub(
        rf"^{season_opening}[^。！？!?]*[。！？!?]\s*",
        "",
        cleaned,
        count=1,
    ).strip()
    cleaned = re.sub(
        rf"^{season_opening}[，,、：:\s]*",
        "",
        cleaned,
    ).strip()
    return cleaned


def enforce_intro_overview_limit(text, max_chars=300):
    if not text:
        return text

    marker = "作品介紹："
    if marker not in text:
        text = clean_intro_overview_opening(text)
        return text[:max_chars].rstrip() if len(text) > max_chars else text

    before, overview = text.split(marker, 1)
    overview = clean_intro_overview_opening(overview)
    overview = re.sub(r"\s*\n+\s*", " ", overview).strip()
    overview = re.sub(r"\s{2,}", " ", overview)
    if len(overview) <= max_chars:
        return f"{before.rstrip()}\n\n{marker}\n{overview}".strip()

    clipped = overview[:max_chars].rstrip()
    clipped = re.sub(r"[，、；：,.!?！？。]*$", "", clipped)
    clipped += "..."
    return f"{before.rstrip()}\n\n{marker}\n{clipped}".strip()


def search_all(keyword, limit=15):
    """
    搜尋原始候選資料。
    這裡只做「同資料來源同 ID」去重複，不做跨來源合併。
    原因：同一部作品在 TMDB / AniList 的資料都可能有參考價值，
    後面會再整理成中文選項，並保留多來源資料給介紹彙整使用。
    """
    search_keywords = generate_search_keywords_by_wikipedia(keyword)

    if SHOW_WIKI_KEYWORDS:
        print("\nWikipedia 條目標題 / 第一段外文名取得的搜尋關鍵字：")
        for k in search_keywords:
            print("-", k)

    all_results = []

    for search_keyword in search_keywords:
        all_results += search_movies(search_keyword)
        all_results += search_tv(search_keyword)
        all_results += search_anime_anilist(search_keyword)

    all_results = remove_duplicate_results(all_results)

    all_results = filter_relevant_results(
        all_results,
        search_keywords,
        min_score=0.35,
        user_keyword=keyword
    )

    all_results = sorted(
        all_results,
        key=lambda x: (
            x.get("user_match_score", 0),
            x.get("match_score", 0),
            x.get("rank_score", 0)
        ),
        reverse=True
    )

    return all_results[:limit]


# =========================
# 10. Gemini 整理中文選項
# =========================

def make_result_summary_for_ai(results):
    """
    將原始搜尋結果整理成比較短的 JSON，交給 Gemini 判斷哪些是同一部作品。
    """
    summary = []

    for i, item in enumerate(results):
        overview = item.get("overview", "") or ""
        if len(overview) > 180:
            overview = overview[:180] + "..."

        summary.append({
            "index": i,
            "source": item.get("source", ""),
            "title": item.get("title", ""),
            "original_title": item.get("original_title", ""),
            "type": item.get("type", ""),
            "date": item.get("date", ""),
            "year": extract_year(item.get("date", "")),
            "score": item.get("score", 0),
            "overview": overview
        })

    return summary


def preferred_chinese_title(items, fallback_title="未知作品"):
    """
    Gemini 無法使用時的備用邏輯：優先挑中文標題顯示。
    """
    for item in items:
        for alias in item.get("aliases", []) or []:
            if is_traditional_chinese_alias(alias):
                return normalize_common_title_text(alias)

    for item in items:
        title = normalize_common_title_text(item.get("title", ""))
        if is_traditional_chinese_alias(title):
            return title

    for item in items:
        original_title = normalize_common_title_text(item.get("original_title", ""))
        if is_traditional_chinese_alias(original_title):
            return original_title

    for item in items:
        for alias in item.get("aliases", []) or []:
            normalized_alias = normalize_common_title_text(alias)
            if has_chinese_text(normalized_alias):
                return normalized_alias

    return normalize_common_title_text(fallback_title)


TITLE_TRANSLATION_CACHE = {}
RECOMMENDATION_TRANSLATION_CACHE = {}
GEMINI_INPUT_RESOLVE_CACHE = {}
YOUTUBE_ALIAS_RESOLVE_CACHE = {}
WIKIPEDIA_SEASON_METADATA_CACHE = {}

KNOWN_FANDOM_ANIME_PAGES = [
    {
        "aliases": ["86－不存在的戰區", "86 Eighty-Six", "86 -Eighty Six-", "エイティシックス"],
        "url": "https://86-eighty-six.fandom.com/wiki/Anime",
    }
]

COMMON_SIMPLIFIED_TO_TRADITIONAL = {
    "最后": "最後",
    "之后": "之後",
    "以后": "以後",
    "幕后": "幕後",
    "后续": "後續",
    "后果": "後果",
    "后悔": "後悔",
    "后宫": "後宮",
    "后院": "後院",
    "后天": "後天",
    "后半": "後半",
    "后记": "後記",
    "后传": "後傳",
    "后篇": "後篇",
    "万": "萬",
    "专": "專",
    "业": "業",
    "东": "東",
    "丝": "絲",
    "丢": "丟",
    "两": "兩",
    "严": "嚴",
    "丧": "喪",
    "个": "個",
    "丰": "豐",
    "临": "臨",
    "与": "與",
    "为": "為",
    "丽": "麗",
    "举": "舉",
    "义": "義",
    "乌": "烏",
    "乐": "樂",
    "乔": "喬",
    "习": "習",
    "乡": "鄉",
    "书": "書",
    "买": "買",
    "乱": "亂",
    "争": "爭",
    "于": "於",
    "亏": "虧",
    "云": "雲",
    "亚": "亞",
    "产": "產",
    "亲": "親",
    "亵": "褻",
    "亿": "億",
    "仅": "僅",
    "从": "從",
    "仓": "倉",
    "仪": "儀",
    "们": "們",
    "价": "價",
    "众": "眾",
    "优": "優",
    "会": "會",
    "伟": "偉",
    "传": "傳",
    "伤": "傷",
    "伦": "倫",
    "伪": "偽",
    "体": "體",
    "余": "餘",
    "佛": "佛",
    "侦": "偵",
    "侠": "俠",
    "侣": "侶",
    "侥": "僥",
    "侧": "側",
    "侨": "僑",
    "侩": "儈",
    "侪": "儕",
    "侬": "儂",
    "俩": "倆",
    "俭": "儉",
    "债": "債",
    "倾": "傾",
    "假": "假",
    "偿": "償",
    "傲": "傲",
    "儿": "兒",
    "党": "黨",
    "兰": "蘭",
    "关": "關",
    "兴": "興",
    "兽": "獸",
    "内": "內",
    "冈": "岡",
    "册": "冊",
    "军": "軍",
    "农": "農",
    "冲": "衝",
    "决": "決",
    "况": "況",
    "冻": "凍",
    "净": "淨",
    "凄": "淒",
    "准": "準",
    "凉": "涼",
    "减": "減",
    "凑": "湊",
    "凤": "鳳",
    "凭": "憑",
    "凯": "凱",
    "击": "擊",
    "凿": "鑿",
    "刘": "劉",
    "则": "則",
    "刚": "剛",
    "创": "創",
    "删": "刪",
    "别": "別",
    "刹": "剎",
    "剂": "劑",
    "剐": "剮",
    "剑": "劍",
    "剧": "劇",
    "剩": "剩",
    "剪": "剪",
    "劝": "勸",
    "办": "辦",
    "务": "務",
    "动": "動",
    "励": "勵",
    "劲": "勁",
    "劳": "勞",
    "势": "勢",
    "勋": "勳",
    "匀": "勻",
    "区": "區",
    "医": "醫",
    "华": "華",
    "协": "協",
    "单": "單",
    "卖": "賣",
    "卢": "盧",
    "卫": "衛",
    "却": "卻",
    "卵": "卵",
    "厂": "廠",
    "厅": "廳",
    "历": "歷",
    "厉": "厲",
    "压": "壓",
    "厌": "厭",
    "县": "縣",
    "参": "參",
    "双": "雙",
    "发": "發",
    "变": "變",
    "叙": "敘",
    "叶": "葉",
    "号": "號",
    "叹": "嘆",
    "叽": "嘰",
    "吓": "嚇",
    "吕": "呂",
    "吗": "嗎",
    "听": "聽",
    "启": "啟",
    "吴": "吳",
    "呐": "吶",
    "呕": "嘔",
    "员": "員",
    "呛": "嗆",
    "呜": "嗚",
    "咏": "詠",
    "咙": "嚨",
    "咒": "咒",
    "咸": "鹹",
    "哑": "啞",
    "哗": "嘩",
    "哟": "喲",
    "唤": "喚",
    "唿": "呼",
    "啰": "囉",
    "啸": "嘯",
    "喂": "餵",
    "喷": "噴",
    "喽": "嘍",
    "嗫": "囁",
    "团": "團",
    "园": "園",
    "国": "國",
    "图": "圖",
    "圆": "圓",
    "圣": "聖",
    "场": "場",
    "坏": "壞",
    "块": "塊",
    "坚": "堅",
    "坛": "壇",
    "坝": "壩",
    "坞": "塢",
    "坟": "墳",
    "坠": "墜",
    "垄": "壟",
    "垒": "壘",
    "垦": "墾",
    "垫": "墊",
    "埋": "埋",
    "城": "城",
    "执": "執",
    "堕": "墮",
    "墙": "牆",
    "壮": "壯",
    "声": "聲",
    "壳": "殼",
    "壶": "壺",
    "处": "處",
    "备": "備",
    "复": "復",
    "够": "夠",
    "头": "頭",
    "夹": "夾",
    "夺": "奪",
    "奋": "奮",
    "奖": "獎",
    "奥": "奧",
    "妈": "媽",
    "妇": "婦",
    "妹": "妹",
    "始": "始",
    "姗": "姍",
    "姜": "姜",
    "娱": "娛",
    "娄": "婁",
    "娇": "嬌",
    "娘": "娘",
    "婴": "嬰",
    "孙": "孫",
    "学": "學",
    "宁": "寧",
    "宝": "寶",
    "实": "實",
    "宠": "寵",
    "审": "審",
    "宫": "宮",
    "宽": "寬",
    "宾": "賓",
    "对": "對",
    "寻": "尋",
    "导": "導",
    "寿": "壽",
    "将": "將",
    "尔": "爾",
    "尘": "塵",
    "尝": "嘗",
    "尸": "屍",
    "层": "層",
    "届": "屆",
    "属": "屬",
    "岁": "歲",
    "岛": "島",
    "岭": "嶺",
    "岳": "嶽",
    "峡": "峽",
    "崭": "嶄",
    "嵘": "嶸",
    "巅": "巔",
    "币": "幣",
    "帅": "帥",
    "师": "師",
    "帐": "帳",
    "带": "帶",
    "帧": "幀",
    "帮": "幫",
    "帘": "簾",
    "干": "幹",
    "并": "並",
    "广": "廣",
    "庄": "莊",
    "庆": "慶",
    "庐": "廬",
    "库": "庫",
    "应": "應",
    "庙": "廟",
    "废": "廢",
    "开": "開",
    "异": "異",
    "弃": "棄",
    "张": "張",
    "弥": "彌",
    "弯": "彎",
    "弹": "彈",
    "强": "強",
    "归": "歸",
    "当": "當",
    "录": "錄",
    "彷": "彷",
    "彻": "徹",
    "径": "徑",
    "征": "徵",
    "德": "德",
    "忆": "憶",
    "忏": "懺",
    "忧": "憂",
    "怀": "懷",
    "态": "態",
    "怂": "慫",
    "总": "總",
    "恋": "戀",
    "恒": "恆",
    "恳": "懇",
    "恶": "惡",
    "惊": "驚",
    "惧": "懼",
    "惨": "慘",
    "惩": "懲",
    "惫": "憊",
    "惬": "愜",
    "惯": "慣",
    "愤": "憤",
    "愿": "願",
    "慈": "慈",
    "慑": "懾",
    "懒": "懶",
    "战": "戰",
    "户": "戶",
    "扎": "紮",
    "扑": "撲",
    "执": "執",
    "扩": "擴",
    "扫": "掃",
    "扬": "揚",
    "扰": "擾",
    "折": "折",
    "抚": "撫",
    "抛": "拋",
    "抢": "搶",
    "护": "護",
    "报": "報",
    "担": "擔",
    "拟": "擬",
    "拢": "攏",
    "拣": "揀",
    "拥": "擁",
    "拦": "攔",
    "拨": "撥",
    "择": "擇",
    "挂": "掛",
    "挚": "摯",
    "挛": "攣",
    "挤": "擠",
    "挥": "揮",
    "损": "損",
    "换": "換",
    "据": "據",
    "捷": "捷",
    "掳": "擄",
    "掷": "擲",
    "揽": "攬",
    "搁": "擱",
    "搂": "摟",
    "携": "攜",
    "摄": "攝",
    "摆": "擺",
    "摇": "搖",
    "摊": "攤",
    "撕": "撕",
    "撵": "攆",
    "擞": "擻",
    "敌": "敵",
    "敛": "斂",
    "数": "數",
    "斋": "齋",
    "斗": "鬥",
    "斩": "斬",
    "断": "斷",
    "无": "無",
    "旧": "舊",
    "时": "時",
    "旷": "曠",
    "昆": "崑",
    "昙": "曇",
    "昼": "晝",
    "晋": "晉",
    "晓": "曉",
    "晕": "暈",
    "暂": "暫",
    "暗": "暗",
    "暴": "暴",
    "曲": "曲",
    "术": "術",
    "朴": "朴",
    "机": "機",
    "杀": "殺",
    "杂": "雜",
    "权": "權",
    "条": "條",
    "来": "來",
    "杨": "楊",
    "杰": "傑",
    "极": "極",
    "构": "構",
    "枪": "槍",
    "枫": "楓",
    "柜": "櫃",
    "柯": "柯",
    "标": "標",
    "栋": "棟",
    "栏": "欄",
    "树": "樹",
    "栖": "棲",
    "样": "樣",
    "核": "核",
    "根": "根",
    "格": "格",
    "档": "檔",
    "桥": "橋",
    "梦": "夢",
    "检": "檢",
    "楼": "樓",
    "榄": "欖",
    "槛": "檻",
    "横": "橫",
    "樱": "櫻",
    "欢": "歡",
    "欧": "歐",
    "欲": "欲",
    "欺": "欺",
    "歼": "殲",
    "殁": "歿",
    "残": "殘",
    "殴": "毆",
    "毁": "毀",
    "毕": "畢",
    "毙": "斃",
    "气": "氣",
    "氢": "氫",
    "氛": "氛",
    "汉": "漢",
    "汤": "湯",
    "沟": "溝",
    "没": "沒",
    "沧": "滄",
    "沪": "滬",
    "泪": "淚",
    "泷": "瀧",
    "洁": "潔",
    "洒": "灑",
    "洛": "洛",
    "测": "測",
    "济": "濟",
    "浓": "濃",
    "浙": "浙",
    "浜": "濱",
    "涂": "塗",
    "涛": "濤",
    "涧": "澗",
    "涨": "漲",
    "涩": "澀",
    "渊": "淵",
    "渔": "漁",
    "渗": "滲",
    "温": "溫",
    "游": "遊",
    "湾": "灣",
    "湿": "濕",
    "满": "滿",
    "滨": "濱",
    "漆": "漆",
    "潇": "瀟",
    "潜": "潛",
    "澜": "瀾",
    "灭": "滅",
    "灯": "燈",
    "灵": "靈",
    "灾": "災",
    "灿": "燦",
    "炉": "爐",
    "炎": "炎",
    "炜": "煒",
    "点": "點",
    "炼": "煉",
    "烂": "爛",
    "烈": "烈",
    "烟": "煙",
    "烦": "煩",
    "烧": "燒",
    "烨": "燁",
    "热": "熱",
    "焰": "焰",
    "爱": "愛",
    "爷": "爺",
    "牵": "牽",
    "犹": "猶",
    "狈": "狽",
    "狐": "狐",
    "独": "獨",
    "狭": "狹",
    "狮": "獅",
    "狱": "獄",
    "猎": "獵",
    "猫": "貓",
    "献": "獻",
    "兽": "獸",
    "现": "現",
    "玑": "璣",
    "环": "環",
    "玺": "璽",
    "珑": "瓏",
    "琐": "瑣",
    "琼": "瓊",
    "瑶": "瑤",
    "璎": "瓔",
    "瓮": "甕",
    "电": "電",
    "画": "畫",
    "畅": "暢",
    "畴": "疇",
    "疗": "療",
    "疮": "瘡",
    "疯": "瘋",
    "痪": "瘓",
    "痴": "癡",
    "瘾": "癮",
    "癫": "癲",
    "皱": "皺",
    "盏": "盞",
    "盐": "鹽",
    "监": "監",
    "盖": "蓋",
    "盗": "盜",
    "盘": "盤",
    "眯": "瞇",
    "着": "著",
    "睁": "睜",
    "瞒": "瞞",
    "瞩": "矚",
    "矫": "矯",
    "矿": "礦",
    "码": "碼",
    "砖": "磚",
    "砍": "砍",
    "砚": "硯",
    "硕": "碩",
    "碍": "礙",
    "碎": "碎",
    "礼": "禮",
    "祷": "禱",
    "祸": "禍",
    "禁": "禁",
    "离": "離",
    "种": "種",
    "秘": "祕",
    "积": "積",
    "称": "稱",
    "稻": "稻",
    "穷": "窮",
    "窃": "竊",
    "窍": "竅",
    "窝": "窩",
    "竞": "競",
    "笔": "筆",
    "笼": "籠",
    "筑": "築",
    "筛": "篩",
    "筝": "箏",
    "筹": "籌",
    "签": "簽",
    "简": "簡",
    "箫": "簫",
    "篮": "籃",
    "篱": "籬",
    "簇": "簇",
    "籁": "籟",
    "类": "類",
    "籽": "籽",
    "粘": "黏",
    "粤": "粵",
    "粮": "糧",
    "糊": "糊",
    "系": "系",
    "紧": "緊",
    "纠": "糾",
    "红": "紅",
    "纤": "纖",
    "约": "約",
    "级": "級",
    "纪": "紀",
    "纬": "緯",
    "纯": "純",
    "纱": "紗",
    "纲": "綱",
    "纳": "納",
    "纵": "縱",
    "纷": "紛",
    "纸": "紙",
    "纹": "紋",
    "纺": "紡",
    "纽": "紐",
    "线": "線",
    "练": "練",
    "组": "組",
    "绅": "紳",
    "细": "細",
    "织": "織",
    "终": "終",
    "绍": "紹",
    "经": "經",
    "结": "結",
    "绘": "繪",
    "给": "給",
    "络": "絡",
    "绝": "絕",
    "统": "統",
    "绢": "絹",
    "绣": "繡",
    "继": "繼",
    "绩": "績",
    "绪": "緒",
    "续": "續",
    "绳": "繩",
    "维": "維",
    "绵": "綿",
    "综": "綜",
    "绿": "綠",
    "缀": "綴",
    "缅": "緬",
    "缆": "纜",
    "缎": "緞",
    "缓": "緩",
    "缔": "締",
    "缚": "縛",
    "缝": "縫",
    "缠": "纏",
    "缤": "繽",
    "缩": "縮",
    "缪": "繆",
    "缭": "繚",
    "网": "網",
    "罗": "羅",
    "罚": "罰",
    "罢": "罷",
    "罩": "罩",
    "羁": "羈",
    "美": "美",
    "羡": "羨",
    "翘": "翹",
    "耻": "恥",
    "职": "職",
    "联": "聯",
    "聪": "聰",
    "肃": "肅",
    "肠": "腸",
    "肤": "膚",
    "肿": "腫",
    "胀": "脹",
    "胆": "膽",
    "胜": "勝",
    "胧": "朧",
    "脏": "髒",
    "脑": "腦",
    "脚": "腳",
    "脱": "脫",
    "脸": "臉",
    "腊": "臘",
    "腾": "騰",
    "舆": "輿",
    "舰": "艦",
    "艺": "藝",
    "节": "節",
    "芜": "蕪",
    "苍": "蒼",
    "苏": "蘇",
    "苹": "蘋",
    "范": "範",
    "茧": "繭",
    "荆": "荊",
    "荐": "薦",
    "荧": "螢",
    "药": "藥",
    "莹": "瑩",
    "获": "獲",
    "莲": "蓮",
    "营": "營",
    "萧": "蕭",
    "萨": "薩",
    "葱": "蔥",
    "蓝": "藍",
    "蓦": "驀",
    "蔷": "薔",
    "蔼": "藹",
    "蕴": "蘊",
    "虚": "虛",
    "虫": "蟲",
    "蚁": "蟻",
    "虽": "雖",
    "虾": "蝦",
    "蚀": "蝕",
    "蚕": "蠶",
    "蛊": "蠱",
    "蛮": "蠻",
    "蜕": "蛻",
    "蜗": "蝸",
    "蝉": "蟬",
    "蝎": "蠍",
    "衔": "銜",
    "补": "補",
    "衬": "襯",
    "袭": "襲",
    "装": "裝",
    "裆": "襠",
    "裤": "褲",
    "褛": "褸",
    "见": "見",
    "观": "觀",
    "规": "規",
    "视": "視",
    "览": "覽",
    "觉": "覺",
    "触": "觸",
    "订": "訂",
    "认": "認",
    "讥": "譏",
    "讨": "討",
    "让": "讓",
    "训": "訓",
    "议": "議",
    "记": "記",
    "讲": "講",
    "讳": "諱",
    "讶": "訝",
    "许": "許",
    "论": "論",
    "讼": "訟",
    "讽": "諷",
    "设": "設",
    "访": "訪",
    "诀": "訣",
    "证": "證",
    "评": "評",
    "识": "識",
    "诈": "詐",
    "诉": "訴",
    "诊": "診",
    "词": "詞",
    "译": "譯",
    "试": "試",
    "诗": "詩",
    "诚": "誠",
    "话": "話",
    "诞": "誕",
    "诡": "詭",
    "询": "詢",
    "该": "該",
    "详": "詳",
    "语": "語",
    "误": "誤",
    "诱": "誘",
    "说": "說",
    "请": "請",
    "诸": "諸",
    "诺": "諾",
    "读": "讀",
    "课": "課",
    "谁": "誰",
    "调": "調",
    "谅": "諒",
    "谈": "談",
    "谍": "諜",
    "谋": "謀",
    "谎": "謊",
    "谐": "諧",
    "谕": "諭",
    "谜": "謎",
    "谢": "謝",
    "谣": "謠",
    "谨": "謹",
    "谬": "謬",
    "谭": "譚",
    "谱": "譜",
    "谷": "谷",
    "豆": "豆",
    "贝": "貝",
    "负": "負",
    "贡": "貢",
    "财": "財",
    "责": "責",
    "贤": "賢",
    "败": "敗",
    "账": "帳",
    "货": "貨",
    "质": "質",
    "贩": "販",
    "贪": "貪",
    "贫": "貧",
    "购": "購",
    "贯": "貫",
    "贱": "賤",
    "贴": "貼",
    "贵": "貴",
    "贷": "貸",
    "费": "費",
    "贺": "賀",
    "贼": "賊",
    "贾": "賈",
    "资": "資",
    "赌": "賭",
    "赏": "賞",
    "赔": "賠",
    "赖": "賴",
    "赚": "賺",
    "赛": "賽",
    "赞": "讚",
    "赠": "贈",
    "赢": "贏",
    "赵": "趙",
    "赶": "趕",
    "趋": "趨",
    "跃": "躍",
    "跄": "蹌",
    "踪": "蹤",
    "车": "車",
    "轨": "軌",
    "轩": "軒",
    "转": "轉",
    "轮": "輪",
    "软": "軟",
    "轰": "轟",
    "轴": "軸",
    "轻": "輕",
    "载": "載",
    "辉": "輝",
    "辈": "輩",
    "辆": "輛",
    "辐": "輻",
    "辑": "輯",
    "输": "輸",
    "辖": "轄",
    "辞": "辭",
    "辩": "辯",
    "边": "邊",
    "辽": "遼",
    "达": "達",
    "迁": "遷",
    "过": "過",
    "迈": "邁",
    "运": "運",
    "还": "還",
    "这": "這",
    "进": "進",
    "远": "遠",
    "违": "違",
    "连": "連",
    "迟": "遲",
    "迩": "邇",
    "迪": "迪",
    "迹": "跡",
    "适": "適",
    "选": "選",
    "逊": "遜",
    "递": "遞",
    "逻": "邏",
    "遗": "遺",
    "避": "避",
    "邓": "鄧",
    "邮": "郵",
    "郑": "鄭",
    "邻": "鄰",
    "郁": "鬱",
    "郊": "郊",
    "郎": "郎",
    "郡": "郡",
    "部": "部",
    "酝": "醞",
    "酱": "醬",
    "酿": "釀",
    "释": "釋",
    "里": "裡",
    "鉴": "鑑",
    "针": "針",
    "钉": "釘",
    "钓": "釣",
    "钟": "鐘",
    "钢": "鋼",
    "钥": "鑰",
    "钦": "欽",
    "钧": "鈞",
    "钱": "錢",
    "钲": "鉦",
    "钻": "鑽",
    "铁": "鐵",
    "铃": "鈴",
    "银": "銀",
    "铜": "銅",
    "铭": "銘",
    "错": "錯",
    "锡": "錫",
    "锦": "錦",
    "键": "鍵",
    "锈": "鏽",
    "锋": "鋒",
    "锁": "鎖",
    "锅": "鍋",
    "锤": "錘",
    "镇": "鎮",
    "镜": "鏡",
    "镰": "鐮",
    "长": "長",
    "门": "門",
    "闭": "閉",
    "问": "問",
    "闯": "闖",
    "闲": "閒",
    "间": "間",
    "闷": "悶",
    "闸": "閘",
    "阁": "閣",
    "阅": "閱",
    "阎": "閻",
    "队": "隊",
    "阳": "陽",
    "阴": "陰",
    "阵": "陣",
    "阶": "階",
    "际": "際",
    "陆": "陸",
    "陇": "隴",
    "陈": "陳",
    "陨": "隕",
    "险": "險",
    "随": "隨",
    "隐": "隱",
    "隶": "隸",
    "难": "難",
    "雏": "雛",
    "雾": "霧",
    "霁": "霽",
    "霉": "黴",
    "韩": "韓",
    "页": "頁",
    "顶": "頂",
    "顺": "順",
    "须": "須",
    "顽": "頑",
    "顾": "顧",
    "顿": "頓",
    "预": "預",
    "领": "領",
    "颈": "頸",
    "频": "頻",
    "颗": "顆",
    "题": "題",
    "颜": "顏",
    "额": "額",
    "颠": "顛",
    "风": "風",
    "飞": "飛",
    "饭": "飯",
    "饮": "飲",
    "饰": "飾",
    "饱": "飽",
    "饶": "饒",
    "馆": "館",
    "馈": "饋",
    "馋": "饞",
    "马": "馬",
    "驭": "馭",
    "驰": "馳",
    "驱": "驅",
    "驳": "駁",
    "驻": "駐",
    "骑": "騎",
    "骗": "騙",
    "骚": "騷",
    "骤": "驟",
    "骄": "驕",
    "骆": "駱",
    "骇": "駭",
    "验": "驗",
    "骏": "駿",
    "惊": "驚",
    "骨": "骨",
    "髅": "髏",
    "髒": "髒",
    "魔": "魔",
    "鱼": "魚",
    "鲁": "魯",
    "鲨": "鯊",
    "鲜": "鮮",
    "鲤": "鯉",
    "鲸": "鯨",
    "鸟": "鳥",
    "鸡": "雞",
    "鸣": "鳴",
    "鸭": "鴨",
    "鸦": "鴉",
    "鸿": "鴻",
    "鹤": "鶴",
    "鹰": "鷹",
    "麦": "麥",
    "麻": "麻",
    "黄": "黃",
    "黑": "黑",
    "默": "默",
    "龄": "齡",
    "龙": "龍",
    "龟": "龜",
    "殭尸": "殭屍",
}


def normalize_common_title_text(title):
    if not title:
        return title

    normalized = str(title)
    for old, new in COMMON_SIMPLIFIED_TO_TRADITIONAL.items():
        normalized = normalized.replace(old, new)
    known_replacements = {
        "呪術廻戦": "咒術迴戰",
        "呪術廻戦 0": "咒術迴戰 0",
        "呪術廻戦 死滅回游 前編": "咒術迴戰 死滅迴游 前篇",
    }
    for old, new in known_replacements.items():
        normalized = normalized.replace(old, new)
    normalized = normalized.replace("潘朵拉", "潘多拉")
    normalized = normalized.replace(" -", "－").replace("- ", "－")
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip().strip(" -－—–")


def normalize_anime_cour_title(title):
    if not title:
        return title

    normalized = normalize_common_title_text(title)
    cour_patterns = [
        r"\bpart\s*2\b",
        r"\b2nd\s*cour\b",
        r"\bsecond\s*cour\b",
        r"第\s*2\s*クール",
        r"第\s*二\s*クール",
        r"第二クール",
        r"第二季度",
        r"第\s*2\s*季度",
    ]
    has_cour_marker = any(re.search(pattern, normalized, flags=re.I) for pattern in cour_patterns)
    if not has_cour_marker:
        return normalized

    normalized = re.sub(r"\bpart\s*2\b", "第二期", normalized, flags=re.I)
    normalized = re.sub(r"\b2nd\s*cour\b", "第二期", normalized, flags=re.I)
    normalized = re.sub(r"\bsecond\s*cour\b", "第二期", normalized, flags=re.I)
    normalized = re.sub(r"第\s*2\s*クール", "第二期", normalized)
    normalized = re.sub(r"第\s*二\s*クール", "第二期", normalized)
    normalized = normalized.replace("第二クール", "第二期")
    normalized = normalized.replace("第二季度", "第二期")
    normalized = re.sub(r"第\s*2\s*季度", "第二期", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def fix_mistranslated_anime_cour_title(title, option=None):
    if not title:
        return title

    normalized = normalize_common_title_text(title)
    source_texts = [normalized]

    if option:
        representative = option.get("representative") or {}
        source_texts.extend(get_item_match_texts(representative))
        for item in option.get("related_sources", []) or []:
            source_texts.extend(get_item_match_texts(item))

    source_blob = " ".join(str(value) for value in source_texts if value)
    source_norm = normalize_for_match(source_blob)
    has_cour_source = any(
        marker in source_norm
        for marker in [
            "part2",
            "2ndcour",
            "secondcour",
            "第2クール",
            "第二クール",
            "第二季度",
            "第2季度",
        ]
    )

    if has_cour_source:
        normalized = re.sub(r"第\s*二\s*季", "第二期", normalized)
        normalized = re.sub(r"第\s*2\s*季", "第二期", normalized)
        normalized = normalized.replace("第二季", "第二期")
        normalized = normalized.replace("第2季", "第二期")

    return normalize_anime_cour_title(normalized)


def is_anime_cour_or_part_title(title):
    title = title or ""
    title_norm = normalize_for_match(title)
    markers = [
        "part2",
        "2ndcour",
        "secondcour",
        "第2クール",
        "第二クール",
        "第二季度",
        "第2季度",
        "第二期",
        "第2期",
    ]
    return any(marker in title_norm for marker in markers)


def is_anime_cour_or_part_option(option):
    if not option:
        return False

    texts = [option.get("display_title", "")]
    representative = option.get("representative") or {}
    texts.extend(get_item_match_texts(representative))
    for item in option.get("related_sources", []) or []:
        texts.extend(get_item_match_texts(item))

    return any(is_anime_cour_or_part_title(text) for text in texts)


def should_collapse_cour_option_into_main(cour_option, main_option):
    """
    只有同年或資料不足的「後半 cour」才併回本篇。
    跨年發行、或已知季數指南能判成新季的作品，不應併回第一季。
    """
    if not cour_option or not main_option:
        return False

    known_season = find_known_anime_season_info(cour_option)
    if known_season and known_season.get("season_number", 1) > 1:
        return False

    cour_year = extract_year((cour_option.get("representative") or {}).get("date", ""))
    main_year = extract_year((main_option.get("representative") or {}).get("date", ""))
    if cour_year != "未知年份" and main_year != "未知年份":
        try:
            if abs(int(cour_year) - int(main_year)) > 1:
                return False
        except ValueError:
            pass

    return True


def get_cour_collapsed_title_key(title):
    title = fix_mistranslated_anime_cour_title(title or "")
    title = re.sub(r"\bpart\s*2\b", "", title, flags=re.I)
    title = re.sub(r"\b2nd\s*cour\b", "", title, flags=re.I)
    title = re.sub(r"\bsecond\s*cour\b", "", title, flags=re.I)
    title = re.sub(r"第\s*2\s*クール", "", title)
    title = re.sub(r"第\s*二\s*クール", "", title)
    title = title.replace("第二クール", "")
    title = title.replace("第二季度", "")
    title = title.replace("第二期", "")
    title = title.replace("第2期", "")
    title = title.replace("第二季", "")
    title = title.replace("第2季", "")
    key = normalize_for_match(title)

    equivalent_title_keys = {
        "86eightysix": "86不存在的戰區",
        "86エイティシックス": "86不存在的戰區",
    }
    return equivalent_title_keys.get(key, key)


def collapse_cour_options_into_main(display_options):
    """
    AniList 常把動畫後半季度拆成 Part 2，但 TMDB 可能視為同一季。
    若清單已有本篇，就把 Part 2 / 第2クール 併回本篇資料，不另列成「第二季」。
    """
    collapsed = []
    main_by_key = {}

    for option in display_options or []:
        display_title = fix_mistranslated_anime_cour_title(option.get("display_title", ""), option)
        option["display_title"] = display_title
        key = get_cour_collapsed_title_key(display_title)
        is_cour = is_anime_cour_or_part_option(option)

        if is_cour and key in main_by_key and should_collapse_cour_option_into_main(option, main_by_key[key]):
            main_option = main_by_key[key]
            main_option.setdefault("related_sources", [])
            for item in option.get("related_sources", []) or []:
                if item not in main_option["related_sources"]:
                    main_option["related_sources"].append(item)
            representative = option.get("representative")
            if representative and representative not in main_option["related_sources"]:
                main_option["related_sources"].append(representative)
            continue

        collapsed.append(option)
        if key and not is_cour:
            main_by_key[key] = option

    return collapsed


def expand_known_anime_season_options(display_options, max_options=10):
    """
    已知某些動畫用篇章名表示季數。搜尋結果缺季時，主動補出季數選項，
    讓使用者一開始就能選第幾季。
    """
    options = list(display_options or [])
    if not options:
        return options

    for guide in KNOWN_ANIME_SEASON_GUIDES:
        guide_alias_keys = [normalize_anime_guide_key(alias) for alias in guide.get("work_aliases", [])]
        matching_options = [
            option for option in options
            if any(
                alias_key and any(alias_key in normalize_anime_guide_key(text) for text in get_option_texts(option))
                for alias_key in guide_alias_keys
            )
        ]
        if not matching_options:
            continue

        base_option = matching_options[0]
        existing_seasons = {
            option.get("season_number")
            for option in matching_options
            if option.get("season_number")
        }
        existing_title_keys = {normalize_anime_guide_key(option.get("display_title", "")) for option in options}

        for season in guide.get("seasons", []):
            season_no = season.get("season_number")
            season_title = season.get("display_title") or guide.get("canonical_title")
            season_key = normalize_anime_guide_key(season_title)
            if season_no in existing_seasons or season_key in existing_title_keys:
                continue

            new_option = {
                "display_title": season_title,
                "type": base_option.get("type") or "動漫",
                "related_sources": list(base_option.get("related_sources", []) or []),
                "representative": dict(base_option.get("representative") or {}),
                "season_number": season_no,
                "known_total_seasons": guide.get("total_seasons"),
                "episode_count": season.get("episode_count"),
                "season_display_title": season_title,
                "synthetic_season_option": True,
            }
            new_option["representative"]["date"] = season.get("date") or new_option["representative"].get("date", "")
            new_option["representative"]["title"] = season_title
            new_option["representative"]["original_title"] = season_title
            new_option["representative"]["season_number"] = season_no
            new_option["representative"]["known_total_seasons"] = guide.get("total_seasons")
            new_option["representative"]["episode_count"] = season.get("episode_count")
            new_option["related_sources"] = []
            options.append(new_option)
            existing_seasons.add(season_no)
            existing_title_keys.add(season_key)

    return options[:max_options]


def get_menu_option_base_title_key(option):
    """把同作品不同季別寫法收斂成同一個選單去重 key。"""
    title = (
        (option or {}).get("display_title")
        or ((option or {}).get("representative") or {}).get("title")
        or ""
    )
    base_title = strip_season_suffix_from_title(title)
    base_title = re.sub(r"\s*第\s*[一二三四五六七八九十百0-9]+\s*[季期]\s*$", "", base_title)
    base_title = re.sub(r"\s*season\s*\d+\s*$", "", base_title, flags=re.I)
    base_title = re.sub(r"\s*S\s*\d+\s*$", "", base_title, flags=re.I)
    base_title = normalize_common_title_text(base_title).strip()
    chinese_key = "".join(re.findall(r"[\u4e00-\u9fff]+", base_title))
    if chinese_key:
        return chinese_key

    key = normalize_for_match(base_title)
    key = key.replace("spyxfamily", "spyfamily")
    return key


def get_menu_option_quality_score(option):
    title = str((option or {}).get("display_title") or "")
    representative = (option or {}).get("representative") or {}
    score = 0
    score += option.get("user_match_score") or representative.get("user_match_score") or 0
    score += option.get("match_score") or representative.get("match_score") or 0
    if has_chinese_text(title):
        score += 8
    if re.search(r"第\s*[一二三四五六七八九十百0-9]+\s*[季期]", title):
        score += 5
    if re.search(r"\bseason\s*\d+\b", title, re.I):
        score -= 3
    if "×" in title:
        score += 1
    return score


def sort_display_options_for_menu(display_options):
    display_options = infer_menu_season_metadata(display_options)
    for option in display_options or []:
        apply_known_anime_season_metadata(option)

    deduped_by_key = {}
    for option in display_options or []:
        representative = option.get("representative") or {}
        work_type = option.get("type") or representative.get("type") or "作品"
        season_number = option.get("season_number") or ""
        title_key = (
            get_menu_option_base_title_key(option)
            if season_number and work_type in {"動漫", "影集"}
            else normalize_for_match(option.get("display_title", ""))
        )
        dedupe_key = (
            work_type,
            season_number,
            title_key,
        )
        existing = deduped_by_key.get(dedupe_key)
        if existing is None or get_menu_option_quality_score(option) > get_menu_option_quality_score(existing):
            deduped_by_key[dedupe_key] = option
    display_options = list(deduped_by_key.values())

    def sort_key(option):
        representative = option.get("representative") or {}
        work_type = option.get("type") or representative.get("type") or "作品"

        if work_type == "動漫":
            type_order = 0
        elif work_type == "影集":
            type_order = 1
        elif work_type == "電影":
            type_order = 2
        else:
            type_order = 3

        season_number = option.get("season_number") or 999
        year = extract_year(representative.get("date", ""))
        year_sort = int(year) if year.isdigit() else 9999
        user_match_sort = -(option.get("user_match_score") or representative.get("user_match_score") or 0)
        match_sort = -(option.get("match_score") or representative.get("match_score") or 0)
        return (
            user_match_sort,
            match_sort,
            type_order,
            season_number,
            year_sort,
            normalize_for_match(option.get("display_title", ""))
        )

    filtered_options = [
        option for option in (display_options or [])
        if not is_tba_or_undated_option(option)
    ]
    return sorted(filtered_options, key=sort_key)


def is_traditional_chinese_alias(value):
    if not value or not has_chinese_text(value):
        return False

    text = str(value)
    if re.search(r"[\u3040-\u30ff]", text):
        return False
    if normalize_common_title_text(text) != text.strip():
        return False
    return True


def translate_title_to_traditional_chinese(title):
    title = normalize_common_title_text(title)

    if not title or is_traditional_chinese_alias(title):
        return title

    if title in TITLE_TRANSLATION_CACHE:
        return TITLE_TRANSLATION_CACHE[title]

    if genai is None or not gemini_client:
        return title

    prompt = f"""
請將下面作品標題翻成繁體中文。
只輸出翻譯後的作品標題，不要解釋，不要加書名號，不要加年份。

作品標題：{title}
"""
    try:
        response = generate_gemini_content_with_retry(
            model="gemini-2.5-flash",
            contents=prompt,
            purpose="Gemini 翻譯單一作品標題"
        )
        translated = (response.text or "").strip()
        translated = translated.strip("《》「」『』\"'")
        if translated and has_chinese_text(translated):
            TITLE_TRANSLATION_CACHE[title] = translated
            return translated
    except Exception as e:
        if DEBUG:
            print(f"翻譯作品標題失敗：{e}")

    return title


def translate_display_options_to_chinese_by_gemini(display_options):
    """
    選單顯示前批次翻譯沒有中文的作品名。
    只負責顯示名稱，不改 representative 裡的原始資料。
    """
    if not display_options:
        return display_options

    items_to_translate = []
    for index, option in enumerate(display_options):
        display_title = normalize_common_title_text(option.get("display_title", ""))
        display_title = fix_mistranslated_anime_cour_title(display_title, option)
        option["display_title"] = display_title
        if is_traditional_chinese_alias(display_title):
            continue

        representative = option.get("representative") or {}
        items_to_translate.append({
            "index": index,
            "display_title": display_title,
            "title": representative.get("title", ""),
            "original_title": representative.get("original_title", ""),
            "type": option.get("type") or representative.get("type", ""),
            "date": representative.get("date", ""),
        })

    if not items_to_translate:
        return sort_display_options_for_menu(
            expand_known_anime_season_options(
                collapse_cour_options_into_main(display_options),
                max_options=max(len(display_options), 10),
            )
        )

    if genai is None or not gemini_client:
        print("\nGemini 未啟用，無法將英文作品名翻成繁體中文。")
        return sort_display_options_for_menu(
            expand_known_anime_season_options(
                collapse_cour_options_into_main(display_options),
                max_options=max(len(display_options), 10),
            )
        )

    prompt = f"""
你是影劇作品標題翻譯助手。
請把下列作品的 display_title 翻成繁體中文常用作品名。

規則：
1. 只翻譯作品名，不要加年份、類型、說明文字。
2. 如果是續集，請保留集數或羅馬數字的意義，例如 Frozen III 翻成「冰雪奇緣3」。
3. 如果已有官方或常用繁體中文譯名，請優先使用常用繁體中文譯名。
4. 請只回傳 JSON 陣列，不要 Markdown，不要解釋。

格式：
[
  {{"index": 0, "display_title": "繁體中文作品名"}}
]

待翻譯資料：
{json.dumps(items_to_translate, ensure_ascii=False, indent=2)}
"""
    try:
        response = generate_gemini_content_with_retry(
            model="gemini-2.5-flash",
            contents=prompt,
            purpose="Gemini 翻譯選單作品名"
        )
        raw_options = extract_json_array((response.text or "").strip())
        if not isinstance(raw_options, list):
            return display_options

        for item in raw_options:
            if not isinstance(item, dict):
                continue
            try:
                index = int(item.get("index"))
            except (TypeError, ValueError):
                continue
            translated_title = normalize_common_title_text(
                str(item.get("display_title", "")).strip().strip("《》「」『』\"'")
            )
            translated_title = fix_mistranslated_anime_cour_title(
                translated_title,
                display_options[index] if 0 <= index < len(display_options) else None,
            )
            if 0 <= index < len(display_options) and has_chinese_text(translated_title):
                display_options[index]["display_title"] = translated_title

    except Exception as e:
        print(f"\nGemini 翻譯選單作品名失敗：{e}")

    return sort_display_options_for_menu(
        expand_known_anime_season_options(
            collapse_cour_options_into_main(display_options),
            max_options=max(len(display_options), 10),
        )
    )


def recommendation_text_needs_translation(text):
    if not text:
        return False
    text = str(text).strip()
    if not text:
        return False
    if not has_chinese_text(text):
        return True
    latin_chars = len(re.findall(r"[A-Za-z]", text))
    chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    return latin_chars > chinese_chars


def build_recommendation_translation_cache_key(item):
    return json.dumps(
        {
            "title": item.get("title") or item.get("display_title") or "",
            "original_title": item.get("original_title") or "",
            "type": item.get("type") or "",
            "date": item.get("date") or "",
            "overview": item.get("overview") or "",
        },
        ensure_ascii=False,
        sort_keys=True,
    )


def translate_recommendation_cards_to_chinese_by_gemini(items):
    """
    將近期熱門與隨機推薦卡片的作品名、作品介紹轉成繁體中文顯示。
    只改輸出用欄位，不改資料來源查詢與排序邏輯。
    """
    if not items:
        return items

    items_to_translate = []
    for index, item in enumerate(items):
        cache_key = build_recommendation_translation_cache_key(item)
        cached = RECOMMENDATION_TRANSLATION_CACHE.get(cache_key)
        if cached:
            item.update(cached)
            continue

        title = normalize_common_title_text(item.get("title") or item.get("display_title") or "")
        overview = item.get("overview") or ""
        if not recommendation_text_needs_translation(title) and not recommendation_text_needs_translation(overview):
            continue

        items_to_translate.append({
            "index": index,
            "title": title,
            "original_title": item.get("original_title", ""),
            "type": item.get("type", ""),
            "date": item.get("date", ""),
            "overview": overview,
            "cache_key": cache_key,
        })

    if not items_to_translate:
        return items

    if genai is None or not gemini_client:
        print("\nGemini 未啟用，無法將推薦清單翻成繁體中文。")
        return items

    prompt_items = [
        {key: value for key, value in item.items() if key != "cache_key"}
        for item in items_to_translate
    ]

    prompt = f"""
你是台灣影劇與動漫資料翻譯助手。
請將下列推薦清單的作品名稱與作品介紹翻成自然、通順的繁體中文。

規則：
1. title 請使用台灣常見或官方繁體中文譯名；若沒有常見譯名，再自行翻譯。
2. overview 請完整翻譯成繁體中文，不要保留英文句子。
3. 不要加入原資料沒有的劇情、評價、註解或來源。
4. 不要使用簡體中文。
5. 只回傳 JSON 陣列，不要 Markdown，不要解釋。

格式：
[
  {{"index": 0, "title": "繁體中文作品名稱", "overview": "繁體中文作品介紹"}}
]

待翻譯資料：
{json.dumps(prompt_items, ensure_ascii=False, indent=2)}
"""

    try:
        response = generate_gemini_content_with_retry(
            model="gemini-2.5-flash",
            contents=prompt,
            purpose="Gemini 翻譯推薦清單"
        )
        translated_items = extract_json_array((response.text or "").strip())
        if not isinstance(translated_items, list):
            return items

        cache_keys_by_index = {
            item["index"]: item["cache_key"]
            for item in items_to_translate
        }
        for translated in translated_items:
            if not isinstance(translated, dict):
                continue
            try:
                index = int(translated.get("index"))
            except (TypeError, ValueError):
                continue
            if not 0 <= index < len(items):
                continue

            translated_title = normalize_common_title_text(
                str(translated.get("title", "")).strip().strip("《》「」『』\"'")
            )
            translated_overview = str(translated.get("overview", "")).strip()
            updates = {}
            if translated_title and has_chinese_text(translated_title):
                updates["title"] = translated_title
                updates["display_title"] = translated_title
            if translated_overview and has_chinese_text(translated_overview):
                updates["overview"] = translated_overview

            if updates:
                items[index].update(updates)
                cache_key = cache_keys_by_index.get(index)
                if cache_key:
                    RECOMMENDATION_TRANSLATION_CACHE[cache_key] = updates

    except Exception as e:
        print(f"\nGemini 翻譯推薦清單失敗：{e}")

    return items


def fallback_organize_display_options(results, limit=5):
    """
    Gemini 無法整理選項時的備用版本。
    會用既有的跨來源去重複邏輯做簡單合併，但不保證英文都能變中文。
    """
    if not results:
        return []

    search_keywords = []
    for item in results:
        for value in get_item_match_texts(item):
            add_unique_text(search_keywords, value)

    grouped_results = remove_cross_source_duplicates(results, search_keywords[:5])
    options = []

    for grouped_item in grouped_results[:limit]:
        related_sources = []
        for candidate in results:
            if is_same_selected_work(candidate, grouped_item, search_keywords[:5]):
                related_sources.append(candidate)

        if not related_sources:
            related_sources = [grouped_item]

        display_title = preferred_chinese_title(related_sources, grouped_item.get("title", "未知作品"))

        options.append({
            "display_title": display_title,
            "type": get_effective_work_type(grouped_item) or "作品",
            "related_sources": related_sources,
            "representative": grouped_item
        })

    return options


def organize_display_options_by_rules(results, limit=10):
    """
    主選單用的穩定整理方式。
    不交給 Gemini 決定作品選項，避免出現「未知作品」或把不同電影亂合併。
    """
    if not results:
        return []

    sorted_results = sorted(
        results,
        key=lambda x: (
            x.get("user_match_score", 0),
            x.get("match_score", 0),
            x.get("rank_score", 0),
            x.get("popularity", 0),
        ),
        reverse=True,
    )

    options = []

    for related_sources in group_results_for_display(sorted_results):
        item = choose_group_representative(related_sources)
        title = item.get("title") or ""
        original_title = item.get("original_title") or ""
        display_title = preferred_chinese_title(
            related_sources,
            title if title and title != "未知標題" else original_title,
        )
        display_title = fix_mistranslated_anime_cour_title(
            normalize_common_title_text(display_title),
            {
                "display_title": display_title,
                "related_sources": related_sources,
                "representative": item,
            },
        )

        if (
            not display_title
            or display_title in ["未知標題", "未知作品"]
            or set(display_title.strip()) == {"?"}
        ):
            continue

        options.append({
            "display_title": display_title,
            "type": get_effective_work_type(item) or "作品",
            "related_sources": related_sources,
            "representative": item,
            "user_match_score": item.get("user_match_score", 0),
            "match_score": item.get("match_score", 0),
            "rank_score": item.get("rank_score", 0),
        })
        apply_known_anime_season_metadata(options[-1])

        if len(options) >= limit:
            break

    return options


def clean_gemini_options(raw_options, results, limit=5):
    """
    檢查 Gemini 回傳的 JSON，並把 matched_indexes 對回原始資料。
    """
    if not isinstance(raw_options, list):
        return []

    display_options = []
    used_index_sets = set()

    for option in raw_options:
        if not isinstance(option, dict):
            continue

        display_title = str(option.get("display_title", "")).strip()
        work_type = str(option.get("type", "作品")).strip() or "作品"
        matched_indexes = option.get("matched_indexes", [])

        if not display_title or not isinstance(matched_indexes, list):
            continue

        clean_indexes = []
        for idx in matched_indexes:
            try:
                idx = int(idx)
            except (TypeError, ValueError):
                continue

            if 0 <= idx < len(results) and idx not in clean_indexes:
                clean_indexes.append(idx)

        if not clean_indexes:
            continue

        index_key = tuple(sorted(clean_indexes))
        if index_key in used_index_sets:
            continue
        used_index_sets.add(index_key)

        related_sources = [results[idx] for idx in clean_indexes]
        representative = sorted(
            related_sources,
            key=lambda x: (get_source_priority(x), -x.get("rank_score", 0))
        )[0]

        display_options.append({
            "display_title": display_title,
            "type": work_type,
            "related_sources": related_sources,
            "representative": representative
        })

        if len(display_options) >= limit:
            break

    return display_options


def organize_display_options_by_gemini(results, user_keyword="", limit=5):
    """
    將原始搜尋結果交給 Gemini：
    1. 合併不同來源、不同語言但其實是同一部的作品
    2. 將顯示名稱整理成繁體中文
    3. 只留下乾淨的選項給使用者選
    """
    if not results:
        return []

    if genai is None or not gemini_client:
        return fallback_organize_display_options(results, limit=limit)

    result_summary = make_result_summary_for_ai(results)
    result_text = json.dumps(result_summary, ensure_ascii=False, indent=2)

    prompt = f"""
你是影劇資料整理助手。現在使用者輸入作品名稱後，系統從 TMDB、AniList 找到一批候選結果。

你的任務：
1. 判斷哪些候選結果其實是同一部作品。
2. 將同一部作品合併成一個選項。
3. 顯示給使用者的作品名稱必須是繁體中文。
4. 如果作品本身是第二季、第三季、OAD、劇場版、特別篇，請保留這些資訊並翻成中文，例如「第二季」「第三季」「OAD」「劇場版」。
5. 不要把不同季數、OAD、劇場版硬合併成同一個選項。
6. 最多回傳 {limit} 個選項。
7. 請只回傳 JSON 陣列，不要解釋，不要使用 Markdown。

每個選項格式如下：
{{
  "display_title": "繁體中文作品名稱",
  "type": "電影 / 影集 / 動漫",
  "matched_indexes": [0, 1]
}}

使用者原始輸入：{user_keyword}

候選結果如下：
{result_text}
"""

    try:
        response = generate_gemini_content_with_retry(
            model="gemini-2.5-flash",
            contents=prompt,
            purpose="Gemini 整理中文選項"
        )

        text = response.text.strip()
        raw_options = extract_json_array(text)
        display_options = clean_gemini_options(raw_options, results, limit=limit)

        if display_options:
            return display_options

        return fallback_organize_display_options(results, limit=limit)

    except Exception as e:
        print(f"Gemini 整理中文選項失敗：{e}")
        return fallback_organize_display_options(results, limit=limit)


COUNTRY_LABELS = {
    "KR": "韓國",
    "JP": "日本",
    "US": "美國",
    "CN": "中國",
    "TW": "台灣",
    "HK": "香港",
    "TH": "泰國",
    "GB": "英國",
}


def get_option_display_note(option):
    apply_known_anime_season_metadata(option)

    representative = option.get("representative") or {}
    work_type = option.get("type") or representative.get("type") or "作品"
    year = extract_year(representative.get("date", ""))

    country_code = ""
    origin_countries = representative.get("origin_country") or representative.get("origin_countries") or []
    if isinstance(origin_countries, list) and origin_countries:
        country_code = origin_countries[0]
    elif isinstance(origin_countries, str):
        country_code = origin_countries

    country_label = COUNTRY_LABELS.get(country_code, "")

    if work_type == "影集":
        type_label = f"{country_label}電視劇" if country_label else "電視劇"
    elif work_type == "動漫":
        type_label = "動漫"
    elif work_type == "電影":
        type_label = f"{country_label}電影" if country_label else "電影"
    else:
        type_label = work_type

    parts = [type_label]
    if year != "未知年份":
        parts.append(year)
    if option.get("season_number"):
        parts.append(f"第{int(option.get('season_number'))}季")

    return "｜".join(parts)


def show_display_options(display_options):
    if not display_options:
        print("\n找不到相關作品")
        return

    print("\n請選擇你要查詢的作品：\n")

    for i, option in enumerate(display_options, 1):
        apply_known_anime_season_metadata(option)
        note = get_option_display_note(option)
        print(f"{i}. {option.get('display_title', '未知作品')}（{note}）")


def choose_display_option(display_options):
    if not display_options:
        return None

    choice = input("請輸入你要查詢的作品編號：").strip()

    if not choice.isdigit():
        print("請輸入數字編號")
        return None

    choice = int(choice)

    if choice < 1 or choice > len(display_options):
        print("編號超出範圍，請重新輸入有效的編號")
        return None

    return display_options[choice - 1]


def build_anilist_season_intro_queries(selected_option):
    queries = []

    def add_query(value):
        if value is None:
            return
        value = str(value).strip()
        if value and value not in queries:
            queries.append(value)

    season_info = find_known_anime_season_info(selected_option)
    if season_info:
        add_query(season_info.get("season_display_title"))
        add_query(season_info.get("display_title"))
        for alias in season_info.get("aliases", []) or []:
            add_query(alias)

    add_query(selected_option.get("season_display_title"))
    add_query(selected_option.get("display_title"))
    add_query(selected_option.get("title"))
    for alias in selected_option.get("aliases", []) or []:
        add_query(alias)

    representative = selected_option.get("representative") or {}
    add_query(representative.get("title"))
    add_query(representative.get("original_title"))
    for alias in representative.get("aliases", []) or []:
        add_query(alias)

    return queries[:8]


def anilist_item_matches_selected_season(item, selected_option):
    if not item or not selected_option:
        return False

    season_number = selected_option.get("season_number") or parse_season_number_from_title(selected_option.get("display_title", ""))
    if not season_number:
        return False

    item_text = normalize_anime_guide_key(" ".join(
        str(value or "")
        for value in [
            item.get("title"),
            item.get("original_title"),
            item.get("season_display_title"),
            " ".join(item.get("aliases", []) or []),
        ]
    ))

    season_info = find_known_anime_season_info(selected_option)
    if season_info:
        alias_keys = [normalize_anime_guide_key(alias) for alias in season_info.get("aliases", []) or []]
        if any(alias_key and alias_key in item_text for alias_key in alias_keys):
            return True

    season_markers = {
        1: ["season1", "firstseason", "第一季", "第1季"],
        2: ["season2", "secondseason", "セカンドシーズン", "第二季", "第2季"],
        3: ["season3", "thirdseason", "shiratorizawa", "白鳥澤", "白鳥沢", "第三季", "第3季"],
        4: ["season4", "fourthseason", "tothetop", "第四季", "第4季"],
    }
    markers = season_markers.get(int(season_number), [])
    if any(normalize_anime_guide_key(marker) in item_text for marker in markers):
        return True

    selected_title = normalize_anime_guide_key(selected_option.get("display_title", ""))
    return bool(selected_title and selected_title in item_text)


def get_anilist_season_intro_for_option(selected_option):
    work_type = selected_option.get("type") or (selected_option.get("representative") or {}).get("type")
    if work_type != "動漫":
        return None

    season_number = selected_option.get("season_number") or parse_season_number_from_title(selected_option.get("display_title", ""))
    if not season_number:
        return None

    for query in build_anilist_season_intro_queries(selected_option):
        results = search_anime_anilist(query)
        for item in results:
            overview = item.get("overview") or ""
            if is_usable_basic_intro_overview(overview) and anilist_item_matches_selected_season(item, selected_option):
                item = dict(item)
                item["match_score"] = max(item.get("match_score", 0), 99)
                item["intro_match_score"] = max(item.get("intro_match_score", 0), 99)
                return item

    return None


def is_generic_season_placeholder_overview(overview):
    text = clean_text(overview or "")
    if not text:
        return False

    normalized = text.lower().strip()
    compact = normalize_for_match(text)
    char_count = count_story_chars(text)
    if char_count > 180:
        return False

    english_patterns = [
        r"^the\s+(?:second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+season\s+of\b",
        r"^the\s+\d+(?:st|nd|rd|th)\s+season\s+of\b",
        r"^season\s+\d+\s+of\b",
        r"^(?:second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+season\s+of\b",
    ]
    if any(re.search(pattern, normalized) for pattern in english_patterns):
        return True

    generic_markers = [
        "第二季", "第2季", "第二期", "第2期",
        "第三季", "第3季", "第三期", "第3期",
        "第四季", "第4季", "第四期", "第4期",
        "續篇", "续篇", "續作", "续作",
    ]
    continuation_markers = ["這是", "这是", "本作是", "本季是", "the", "season"]
    has_generic_marker = any(normalize_for_match(marker) in compact for marker in generic_markers)
    has_continuation_marker = any(normalize_for_match(marker) in compact for marker in continuation_markers)
    return has_generic_marker and has_continuation_marker and char_count <= 80


def is_usable_basic_intro_overview(overview):
    if not overview or overview == "目前沒有簡介":
        return False
    return not is_generic_season_placeholder_overview(overview)


def build_basic_intro_package_from_option(selected_option):
    """
    第一則介紹改用單一來源優先序：
    1. AniList
    2. Wikipedia
    3. TMDB
    避免多來源混合造成劇場版、漫畫後續或不同季數內容混在一起。
    """
    related_sources = selected_option.get("related_sources", []) or []
    representative = selected_option.get("representative") or (related_sources[0] if related_sources else {})

    source_pool = []
    for item in related_sources:
        if item:
            source_pool.append(item)

    if representative:
        source_pool.append(representative)

    season_anilist_item = get_anilist_season_intro_for_option(selected_option)
    if season_anilist_item:
        source_pool.insert(0, season_anilist_item)

    title = representative.get("title", selected_option.get("display_title", "")) if representative else selected_option.get("display_title", "")
    original_title = representative.get("original_title", "") if representative else ""
    work_type = get_effective_work_type(representative) or selected_option.get("type") or ""
    date = representative.get("date", "") if representative else ""
    score = representative.get("score", 0) if representative else 0
    source = representative.get("source", "") if representative else ""

    package = {
        "selected_work": {
            "display_title": selected_option.get("display_title", ""),
            "title": title,
            "original_title": original_title,
            "type": work_type,
            "date": date,
            "score": score,
            "source": source,
            "season_number": selected_option.get("season_number"),
            "known_total_seasons": selected_option.get("known_total_seasons"),
            "episode_count": selected_option.get("episode_count"),
        },
        "intro_source": None,
        "sources": []
    }

    def make_source_payload(item):
            return {
                "source": item.get("source", ""),
                "title": item.get("title", ""),
                "original_title": item.get("original_title", ""),
                "type": get_effective_work_type(item),
                "date": item.get("date", ""),
            "score": item.get("score", 0),
            "overview": item.get("overview", ""),
            "match_score": item.get("intro_match_score", item.get("match_score", 0))
        }

    for item in source_pool:
        package["sources"].append(make_source_payload(item))

    anilist_items = [
        item for item in source_pool
        if item.get("source") == "AniList" and is_usable_basic_intro_overview(item.get("overview"))
    ]
    if anilist_items:
        best_anilist = sorted(
            anilist_items,
            key=lambda x: (x.get("match_score", 0), x.get("rank_score", 0), x.get("popularity", 0)),
            reverse=True,
        )[0]
        package["intro_source"] = make_source_payload(best_anilist)
        package["intro_source"]["source_priority"] = "AniList"
        if DEBUG and selected_option.get("season_number"):
            print("第一則 intro_source：", package["intro_source"].get("source"))
            print("第一則 intro_source title：", package["intro_source"].get("title"))
            print("第一則 intro_source original_title：", package["intro_source"].get("original_title"))
            print("第一則 intro_source overview 前100字：", (package["intro_source"].get("overview", "") or "")[:100])
        return package

    wiki_package = build_wikipedia_intro_package(package)
    if wiki_package.get("wikipedia_text"):
        package["intro_source"] = {
            "source": "Wikipedia",
            "source_priority": "Wikipedia",
            "title": wiki_package.get("wikipedia_title") or package["selected_work"].get("display_title"),
            "overview": wiki_package.get("wikipedia_text", ""),
            "source_mode": wiki_package.get("source_mode", ""),
            "selected_season_number": wiki_package.get("selected_season_number"),
        }
        return package

    tmdb_items = [
        item for item in source_pool
        if item.get("source") in ["TMDB TV", "TMDB Movie"] and is_usable_basic_intro_overview(item.get("overview"))
    ]
    if tmdb_items:
        best_tmdb = sorted(
            tmdb_items,
            key=lambda x: (x.get("match_score", 0), x.get("rank_score", 0), x.get("popularity", 0)),
            reverse=True,
        )[0]
        package["intro_source"] = make_source_payload(best_tmdb)
        package["intro_source"]["source_priority"] = "TMDB"

    return package


# =========================
# 13. 最近熱門清單
# =========================

RECOMMENDATION_CATEGORIES = {
    "1": {"key": "anime", "label": "動漫"},
    "2": {"key": "tv", "label": "劇"},
    "3": {"key": "movie", "label": "電影"},
}


def choose_recommendation_category():
    print("\n請選擇類別：")
    print("1. 動漫")
    print("2. 劇")
    print("3. 電影")

    choice = input("請輸入類別編號：").strip()
    category = RECOMMENDATION_CATEGORIES.get(choice)
    if not category:
        print("請輸入有效類別")
        return None
    return category["key"]


def get_recommendation_category_label(category):
    for info in RECOMMENDATION_CATEGORIES.values():
        if info["key"] == category:
            return info["label"]
    return "作品"


def get_anilist_trending_anime(limit=5, sort="TRENDING_DESC"):
    query = """
    query ($limit: Int, $sort: [MediaSort]) {
      Page(page: 1, perPage: $limit) {
        media(type: ANIME, sort: $sort) {
          id
          idMal
          title {
            romaji
            english
            native
          }
          synonyms
          format
          description(asHtml: false)
          startDate {
            year
          }
          episodes
          season
          seasonYear
          averageScore
          popularity
          siteUrl
        }
      }
    }
    """

    try:
        response = requests.post(
            ANILIST_URL,
            json={
                "query": query,
                "variables": {
                    "limit": limit,
                    "sort": [sort],
                },
            },
            headers=HEADERS,
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()

        if "errors" in data:
            print("AniList 熱門動漫發生錯誤：", data["errors"])
            return []

        anime_items = data.get("data", {}).get("Page", {}).get("media", [])
        results = []
        for item in anime_items:
            if item.get("format") in {"SPECIAL", "OVA", "ONA"}:
                continue
            results.append(normalize_anilist_anime(item))

        return remove_duplicate_results(results)[:limit]

    except requests.exceptions.RequestException as e:
        print(f"取得 AniList 熱門動漫時發生連線錯誤：{e}")
        return []
    except ValueError:
        print("取得 AniList 熱門動漫時回傳資料不是有效 JSON")
        return []
    except Exception as e:
        print(f"取得 AniList 熱門動漫時發生未知錯誤：{e}")
        return []


def get_trending_list(category, limit=5):
    if category == "anime":
        return get_anilist_trending_anime(limit=limit, sort="TRENDING_DESC")

    if not check_tmdb_api_key():
        print("尚未設定 TMDB_API_KEY，無法取得近期熱門清單")
        return []

    if category == "movie":
        url = f"{TMDB_BASE_URL}/trending/movie/week"
    elif category == "tv":
        url = f"{TMDB_BASE_URL}/trending/tv/week"
    else:
        print("請輸入有效類別")
        return []

    params = {
        "api_key": TMDB_API_KEY,
        "language": "zh-TW"
    }

    try:
        response = requests.get(url, params=params, headers=TMDB_HEADERS, timeout=10)

        if DEBUG:
            print("TMDB Trending 狀態碼：", response.status_code)
            print("TMDB Trending 回傳前 200 字：", response.text[:200])

        response.raise_for_status()
        data = response.json()

        results = []

        for item in data.get("results", []):
            media_type = item.get("media_type") or category

            if media_type == "movie" or category == "movie":
                results.append(normalize_movie(item))
            elif media_type == "tv" or category == "tv":
                results.append(normalize_tv(item))

        results = sorted(
            results,
            key=lambda x: x.get("popularity", 0),
            reverse=True
        )

        results = remove_duplicate_results(results)

        return results[:limit]

    except Exception as e:
        print(f"取得最近熱門清單時發生錯誤：{e}")
        return []


def format_work_intro_card(item, overview_limit=None):
    title = normalize_common_title_text(item.get("title") or item.get("display_title") or "未知作品")
    work_type = item.get("type") or "作品"
    date = item.get("date") or "未知日期"
    score = item.get("score") or "暫無評分"
    overview = item.get("overview") or "目前沒有找到可用的作品簡介。"

    if overview_limit and len(overview) > overview_limit:
        overview = overview[:overview_limit].rstrip()
        overview = re.sub(r"[，、；：,.!?！？。]*$", "", overview)
        overview += "..."

    return (
        f"作品名稱:{title}\n"
        f"類型：{work_type}\n"
        f"日期：{date}\n"
        f"評分：{score}\n\n"
        f"作品介紹：\n{overview}"
    )


def show_trending_list(category):
    results = get_trending_list(category)

    if not results:
        print("目前無法取得最近熱門清單")
        return

    results = translate_recommendation_cards_to_chinese_by_gemini(results)

    category_label = get_recommendation_category_label(category)
    print(f"\n近期熱門{category_label}清單：\n")

    for i, item in enumerate(results, 1):
        print(f"{i}.")
        print(format_work_intro_card(item, overview_limit=80))
        print("-" * 40)


# =========================
# 14. 隨機推薦
# =========================

def get_random_pool_from_now_trending(category, limit_per_category=10):
    """
    給「隨機推薦」使用的資料池。
    不影響「近期熱門清單」。

    資料來源參考 TMDB 時下流行的四個分類：
    1. 串流
    2. 電視播出
    3. 可供租借
    4. 劇院上映
    """
    if category == "anime":
        return get_anilist_trending_anime(limit=limit_per_category * 2, sort="POPULARITY_DESC")

    if not check_tmdb_api_key():
        print("尚未設定 TMDB_API_KEY，無法取得隨機推薦資料池")
        return []

    random_pool = []

    endpoints = [
        {
            "category": "串流",
            "url": f"{TMDB_BASE_URL}/discover/movie",
            "type": "movie",
            "params": {
                "api_key": TMDB_API_KEY,
                "language": "zh-TW",
                "watch_region": "TW",
                "with_watch_monetization_types": "flatrate",
                "sort_by": "popularity.desc"
            }
        },
        {
            "category": "電視播出",
            "url": f"{TMDB_BASE_URL}/tv/on_the_air",
            "type": "tv",
            "params": {
                "api_key": TMDB_API_KEY,
                "language": "zh-TW",
                "watch_region": "TW",
                "sort_by": "popularity.desc"
            }
        },
        {
            "category": "可供租借",
            "url": f"{TMDB_BASE_URL}/discover/movie",
            "type": "movie",
            "params": {
                "api_key": TMDB_API_KEY,
                "language": "zh-TW",
                "watch_region": "TW",
                "with_watch_monetization_types": "rent",
                "sort_by": "popularity.desc"
            }
        },
        {
            "category": "劇院上映",
            "url": f"{TMDB_BASE_URL}/movie/now_playing",
            "type": "movie",
            "params": {
                "api_key": TMDB_API_KEY,
                "language": "zh-TW",
                "region": "TW"
            }
        }
    ]

    if category == "movie":
        endpoints = [endpoint for endpoint in endpoints if endpoint["type"] == "movie"]
    elif category == "tv":
        endpoints = [endpoint for endpoint in endpoints if endpoint["type"] == "tv"]
    else:
        print("請輸入有效類別")
        return []

    for endpoint in endpoints:
        try:
            response = requests.get(
                endpoint["url"],
                params=endpoint["params"],
                headers=TMDB_HEADERS,
                timeout=10
            )

            if DEBUG:
                print(f"TMDB 隨機推薦資料池 {endpoint['category']} 狀態碼：", response.status_code)
                print(f"TMDB 隨機推薦資料池 {endpoint['category']} 回傳前 200 字：", response.text[:200])

            response.raise_for_status()
            data = response.json()

            for item in data.get("results", [])[:limit_per_category]:
                if endpoint["type"] == "movie":
                    normalized = normalize_movie(item)
                else:
                    normalized = normalize_tv(item)

                normalized["category"] = endpoint["category"]
                random_pool.append(normalized)

        except Exception as e:
            print(f"取得「{endpoint['category']}」隨機推薦資料時發生錯誤：{e}")

    random_pool = remove_duplicate_results(random_pool)

    return random_pool


last_random_title = None


def random_recommendation(category):
    global last_random_title

    results = get_random_pool_from_now_trending(category, limit_per_category=10)

    if not results:
        print("目前無法取得隨機推薦")
        return None

    if len(results) > 1 and last_random_title:
        candidates = [
            item for item in results
            if item.get("title") != last_random_title
        ]
    else:
        candidates = results

    selected = random.choice(candidates)
    selected_original_title = selected.get("title")
    selected = translate_recommendation_cards_to_chinese_by_gemini([selected])[0]
    last_random_title = selected_original_title

    category_label = get_recommendation_category_label(category)
    print(f"\n隨機推薦{category_label}：\n")
    print(format_work_intro_card(selected))

    return selected


# =========================
# 15. 第二則訊息：YouTube 解說影片 → Gemini 完整劇情精華
# =========================


MAX_YOUTUBE_VIDEO_SECONDS = 75 * 60
MIN_YOUTUBE_VIDEO_SECONDS = 3 * 60


def parse_duration_to_seconds(duration_text):
    """
    將 YouTube 影片長度文字轉成秒數。
    支援：42:52、1:12:30、12 minutes, 3 seconds 等簡單格式。
    """
    if not duration_text:
        return None

    text = str(duration_text).strip()

    # 42:52 / 1:12:30
    if re.fullmatch(r"\d{1,2}:\d{2}(?::\d{2})?", text):
        parts = [int(p) for p in text.split(":")]
        if len(parts) == 2:
            minutes, seconds = parts
            return minutes * 60 + seconds
        if len(parts) == 3:
            hours, minutes, seconds = parts
            return hours * 3600 + minutes * 60 + seconds

    # 1 hour, 12 minutes, 30 seconds / 42 minutes, 52 seconds
    hours = minutes = seconds = 0
    hour_match = re.search(r"(\d+)\s*(?:hour|hours|小時)", text, re.I)
    minute_match = re.search(r"(\d+)\s*(?:minute|minutes|分鐘)", text, re.I)
    second_match = re.search(r"(\d+)\s*(?:second|seconds|秒)", text, re.I)

    if hour_match:
        hours = int(hour_match.group(1))
    if minute_match:
        minutes = int(minute_match.group(1))
    if second_match:
        seconds = int(second_match.group(1))

    total = hours * 3600 + minutes * 60 + seconds
    return total if total > 0 else None


def format_seconds_to_duration(seconds):
    if seconds is None:
        return "未知長度"

    seconds = int(seconds)
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60

    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def build_summary_time_distribution_instruction(duration_seconds=None, paragraph_count=7):
    ranges = []
    for index in range(paragraph_count):
        start_percent = round(100 * index / paragraph_count)
        end_percent = round(100 * (index + 1) / paragraph_count)
        ranges.append(f"第 {index + 1} 段：約整理影片進度 {start_percent}% 到 {end_percent}% 的內容")

    duration_text = ""
    if duration_seconds:
        duration_text = f"本影片長度約 {format_seconds_to_duration(duration_seconds)}。"

    return (
        f"段落分配要求：{duration_text}"
        f"請先在心中把影片按進度百分比平均切成 {paragraph_count} 段，再依序整理；"
        "每個自然段落只能整理對應時間區間附近的劇情重點，"
        "不要把前 15 分鐘的設定寫掉大部分篇幅，也不要把後半段劇情壓縮成最後一段。\n"
        + "\n".join(ranges)
    )


def build_story_summary_style_instruction(work_title):
    """
    使用者偏好的劇情精華風格：重點密度高、術語沿用影片、每段都有事件推進。
    """
    base_instruction = """
整理風格要求：
1. 請寫成「高密度劇情精華」，每段都要有明確事件推進，不要只重複世界觀設定或角色心境。
2. 每段至少整理 2 到 4 個具體事件，例如戰鬥、犧牲、揭露真相、違抗命令、角色告別、旅程推進。
3. 不要把背景設定反覆展開；第一段交代完世界觀後，後面要以劇情事件為主。
4. 請保留影片講者使用的專有名詞與稱呼，不要自行改成其他翻譯版本。
5. 如果影片使用某個稱呼，後文要一致使用同一稱呼，不要同一群人混用多種譯名。
6. 段落寫法請接近使用者喜歡的版本：先講清楚事件發生，接著補角色選擇與後果，而不是只寫抽象感想。
7. 不要寫「充滿希望」「見證殘酷」「踏上旅程」這類空泛句，除非同一句有具體事件支撐。
"""

    if "86" in normalize_for_match(work_title or "") or "不存在的戰區" in str(work_title or ""):
        base_instruction += """
本作品術語要求：
1. 影片若稱白髮統治族群為「白系種」，請使用「白系種」，不要改寫成「阿爾巴人」或「阿爾巴族」。
2. 保留影片常用詞：86區、豬玀、管制指揮官、先鋒戰隊、送葬者、知覺同步、破壞神、軍團、黑羊、牧羊人、特別偵查任務、迎擊砲。
3. 如果影片稱帝國為「吉亞德帝國」或「齊亞德帝國」，請選用影片中的稱呼並保持一致。
4. 不要把「處理終端」或其他設定誤寫成族群名稱；86區戰士就是被共和國迫害並送上前線的人。
"""

    return base_instruction.strip()


def extract_youtube_duration_from_window(window):
    """
    從 YouTube 搜尋頁的局部 HTML/JSON 片段中嘗試抓影片長度。
    YouTube 前端格式常變，所以抓不到時會回傳 None。
    """
    if not window:
        return None, None

    patterns = [
        r'"lengthText"\s*:\s*\{[^{}]*"simpleText"\s*:\s*"([^"]+)"',
        r'"lengthText"[\s\S]{0,300}?"simpleText"\s*:\s*"([^"]+)"',
        r'"lengthText"[\s\S]{0,500}?"label"\s*:\s*"([^"]+)"',
    ]

    for pattern in patterns:
        match = re.search(pattern, window)
        if match:
            duration_text = clean_youtube_title(match.group(1))
            duration_seconds = parse_duration_to_seconds(duration_text)
            return duration_text, duration_seconds

    return None, None


def parse_season_number_from_title(title):
    """
    只在標題「明確寫出季數」時回傳季數。
    找不到季數時回傳 None。

    重要：
    以前這裡預設回傳 1，會把只有一季的作品硬當成「第一季」，
    導致 YouTube 標題沒有寫「第一季」時被誤判成不完整。
    """
    if not title:
        return None

    raw = str(title)
    text = raw.lower()

    chinese_map = {
        "第一季": 1, "第1季": 1, "第一期": 1, "第1期": 1,
        "第二季": 2, "第2季": 2, "第二期": 2, "第2期": 2,
        "第三季": 3, "第3季": 3, "第三期": 3, "第3期": 3,
        "第四季": 4, "第4季": 4, "第四期": 4, "第4期": 4,
        "第五季": 5, "第5季": 5, "第五期": 5, "第5期": 5,
        "第六季": 6, "第6季": 6, "第六期": 6, "第6期": 6,
        "第七季": 7, "第7季": 7, "第七期": 7, "第7期": 7,
        "第八季": 8, "第8季": 8, "第八期": 8, "第8期": 8,
        "第九季": 9, "第9季": 9, "第九期": 9, "第9期": 9,
        "第十季": 10, "第10季": 10, "第十期": 10, "第10期": 10,
    }

    for key, value in chinese_map.items():
        if key in raw:
            return value

    match = re.search(r"season\s*(\d+)", text)
    if match:
        return int(match.group(1))

    match = re.search(r"\bs\s*(\d+)\b", text)
    if match:
        return int(match.group(1))

    return None


def parse_wikipedia_anime_season_metadata(text):
    if not text:
        return {}

    normalized = normalize_common_title_text(html.unescape(str(text)))
    seasons = set()
    episodes_by_season = {}

    season_pattern = re.compile(
        r"第\s*([一二三四五六七八九十百0-9]+)\s*季(?:前半部|後半部|上半部|下半部|襲擊篇|反擊篇|喪失篇|奪還篇)?\s*[：:]?"
    )
    for match in season_pattern.finditer(normalized):
        season_number = parse_chinese_number_to_int(match.group(1))
        if season_number:
            seasons.add(season_number)

    episode_pattern = re.compile(
        r"第\s*([一二三四五六七八九十百0-9]+)\s*季\s*[：:]\s*(?:全)?\s*(\d+)\s*話"
    )
    for match in episode_pattern.finditer(normalized):
        season_number = parse_chinese_number_to_int(match.group(1))
        episode_count = int(match.group(2))
        if season_number:
            seasons.add(season_number)
            episodes_by_season[season_number] = episode_count

    if not seasons:
        return {}

    return {
        "total_seasons": max(seasons),
        "episodes_by_season": episodes_by_season,
    }


def fetch_wikipedia_season_metadata_for_option(selected_option):
    if not selected_option:
        return {}

    representative = selected_option.get("representative") or {}
    work_type = get_effective_work_type(representative) or selected_option.get("type") or representative.get("type") or ""
    if work_type != "動漫":
        return {}

    title = selected_option.get("display_title") or (selected_option.get("representative") or {}).get("title") or ""
    base_title = strip_season_suffix_from_title(title)
    if not base_title:
        return {}

    cache_key = normalize_for_match(base_title)
    if cache_key in WIKIPEDIA_SEASON_METADATA_CACHE:
        return WIKIPEDIA_SEASON_METADATA_CACHE[cache_key]

    candidate_titles = []
    for candidate in [
        f"{base_title} (動畫)",
        f"{base_title}（動畫）",
        f"{base_title}劇集列表",
        base_title,
    ]:
        if candidate and candidate not in candidate_titles:
            candidate_titles.append(candidate)

    searched_title = search_wikipedia_page(f"{base_title} 動畫")
    if searched_title and searched_title not in candidate_titles:
        candidate_titles.insert(0, searched_title)

    for page_title in candidate_titles:
        wiki_text = fetch_wikipedia_extract(page_title)
        metadata = parse_wikipedia_anime_season_metadata(wiki_text)
        if metadata:
            metadata["wikipedia_title"] = page_title
            WIKIPEDIA_SEASON_METADATA_CACHE[cache_key] = metadata
            return metadata

    WIKIPEDIA_SEASON_METADATA_CACHE[cache_key] = {}
    return {}


def get_anilist_items_from_option(selected_option):
    if not selected_option:
        return []

    items = []
    for item in [(selected_option.get("representative") or {})] + list(selected_option.get("related_sources", []) or []):
        if item and item.get("source") == "AniList":
            items.append(item)
    return items


def get_anilist_season_metadata_from_option(selected_option):
    representative = (selected_option or {}).get("representative") or {}
    work_type = get_effective_work_type(representative) or (selected_option or {}).get("type") or representative.get("type") or ""
    if work_type != "動漫":
        return {}

    items = get_anilist_items_from_option(selected_option)
    if not items:
        return {}

    selected_title = selected_option.get("display_title", "")
    selected_season = selected_option.get("season_number") or parse_season_number_from_title(selected_title)
    episodes_by_season = {}
    seasons = set()

    for item in items:
        title_texts = get_item_match_texts(item)
        item_season = item.get("season_number")
        if not item_season:
            for title in title_texts:
                item_season = parse_season_number_from_title(title)
                if item_season:
                    break
        if not item_season and selected_season:
            item_season = selected_season
        if not item_season and len(items) == 1:
            item_season = 1

        try:
            episode_count = int(item.get("episode_count") or 0)
        except (TypeError, ValueError):
            episode_count = 0

        if item_season:
            seasons.add(int(item_season))
            if episode_count:
                episodes_by_season[int(item_season)] = episode_count

    metadata = {}
    if seasons:
        metadata["total_seasons"] = max(seasons)
    if episodes_by_season:
        metadata["episodes_by_season"] = episodes_by_season
    return metadata


def fetch_anilist_season_metadata_for_option(selected_option):
    if not selected_option:
        return {}

    representative = selected_option.get("representative") or {}
    work_type = get_effective_work_type(representative) or selected_option.get("type") or representative.get("type") or ""
    if work_type != "動漫":
        return {}

    selected_title = selected_option.get("display_title") or (selected_option.get("representative") or {}).get("title") or ""
    base_title = strip_season_suffix_from_title(selected_title)
    search_titles = []
    for title in [selected_title, base_title]:
        title = clean_wikipedia_alias_title(title)
        if title and title not in search_titles:
            search_titles.append(title)

    selected_season = selected_option.get("season_number") or parse_season_number_from_title(selected_title)
    episodes_by_season = {}
    seasons = set()

    for title in search_titles:
        for item in search_anime_anilist(title):
            item_season = item.get("season_number")
            if not item_season:
                for text in get_item_match_texts(item):
                    item_season = parse_season_number_from_title(text)
                    if item_season:
                        break
            if not item_season and selected_season:
                item_season = selected_season
            if not item_season:
                item_season = 1

            try:
                episode_count = int(item.get("episode_count") or 0)
            except (TypeError, ValueError):
                episode_count = 0

            if item_season:
                seasons.add(int(item_season))
                if episode_count:
                    episodes_by_season[int(item_season)] = episode_count

        if selected_season and episodes_by_season.get(int(selected_season)):
            break

    metadata = {}
    if seasons:
        metadata["total_seasons"] = max(seasons)
    if episodes_by_season:
        metadata["episodes_by_season"] = episodes_by_season
    return metadata


def get_anilist_episode_count_from_option(selected_option, season_number=None):
    if not selected_option:
        return None

    season_number = season_number or selected_option.get("season_number") or parse_season_number_from_title(selected_option.get("display_title", ""))

    for metadata in [
        get_anilist_season_metadata_from_option(selected_option),
        fetch_anilist_season_metadata_for_option(selected_option),
    ]:
        episodes = (metadata or {}).get("episodes_by_season") or {}
        if season_number and episodes.get(int(season_number)):
            return int(episodes.get(int(season_number)))
        if not season_number and len(episodes) == 1:
            return int(next(iter(episodes.values())))

    return None


def get_declared_total_seasons_from_option(selected_option):
    if not selected_option:
        return None

    for value in [
        selected_option.get("known_total_seasons"),
        (selected_option.get("representative") or {}).get("known_total_seasons"),
    ]:
        try:
            if value and int(value) > 0:
                return int(value)
        except (TypeError, ValueError):
            pass

    for item in selected_option.get("related_sources", []) or []:
        try:
            value = item.get("known_total_seasons")
            if value and int(value) > 0:
                return int(value)
        except (TypeError, ValueError):
            pass

    return None

def get_tmdb_episode_count_from_option(selected_option):
    """
    從選定作品背後的 TMDB TV 資料抓集數。
    - 如果使用者選的是明確季數，就抓該季集數。
    - 如果作品只有一季，就直接抓唯一正式季的集數。
    - 如果多季但沒有指定季數，回傳 None，避免誤抓第一季。
    """
    if not selected_option:
        return None

    explicit_season = selected_option.get("season_number")
    parsed_season = parse_season_number_from_title(selected_option.get("display_title", ""))
    season_number = explicit_season or parsed_season

    candidate_items = []
    representative = selected_option.get("representative")
    if representative:
        candidate_items.append(representative)

    for item in selected_option.get("related_sources", []) or []:
        if item:
            candidate_items.append(item)

    tmdb_tv_item = None
    for item in candidate_items:
        if item.get("source") == "TMDB TV" and item.get("tmdb_id"):
            tmdb_tv_item = item
            break

    if not tmdb_tv_item:
        return None

    tmdb_id = tmdb_tv_item.get("tmdb_id")
    declared_total_seasons = get_declared_total_seasons_from_option(selected_option)

    try:
        url = f"{TMDB_BASE_URL}/tv/{tmdb_id}"
        params = {
            "api_key": TMDB_API_KEY,
            "language": "zh-TW"
        }
        response = requests.get(url, params=params, headers=TMDB_HEADERS, timeout=10)
        response.raise_for_status()
        data = response.json()

        seasons = data.get("seasons", []) or []
        official_seasons = [
            s for s in seasons
            if s.get("season_number", 0) > 0 and s.get("episode_count")
        ]

        if declared_total_seasons and declared_total_seasons > len(official_seasons):
            return None

        if season_number:
            for season in official_seasons:
                if season.get("season_number") == season_number:
                    return int(season.get("episode_count"))

        if len(official_seasons) == 1:
            return int(official_seasons[0].get("episode_count"))

    except Exception as e:
        if DEBUG:
            print(f"取得 TMDB 集數失敗：{e}")

    return None


def get_episode_count_from_option(selected_option):
    if not selected_option:
        return None

    representative = selected_option.get("representative") or {}
    work_type = selected_option.get("type") or representative.get("type") or ""
    season_number = selected_option.get("season_number") or parse_season_number_from_title(selected_option.get("display_title", ""))

    if work_type == "電影":
        return None

    if work_type == "動漫":
        anilist_episode_count = get_anilist_episode_count_from_option(selected_option, season_number=season_number)
        if anilist_episode_count:
            return anilist_episode_count

        known_season = find_known_anime_season_info(selected_option)
        if known_season and known_season.get("episode_count"):
            return known_season.get("episode_count")

        wiki_metadata = fetch_wikipedia_season_metadata_for_option(selected_option)
        wiki_episodes = (wiki_metadata or {}).get("episodes_by_season") or {}
        if season_number and wiki_episodes.get(int(season_number)):
            return int(wiki_episodes.get(int(season_number)))

    try:
        if selected_option.get("episode_count") and work_type != "動漫":
            return int(selected_option.get("episode_count"))
    except (TypeError, ValueError):
        pass

    return get_tmdb_episode_count_from_option(selected_option)

def extract_episode_range_from_title(title):
    """
    從影片標題抓「集數 / 話數」範圍，例如 1-8集、1～12話、EP1-EP12。
    注意：1-4季 是季數範圍，不可誤判成集數範圍。
    回傳 (start, end)，抓不到則回傳 None。
    """
    if not title:
        return None

    text = str(title)

    # 先排除明確的季數範圍，避免「1-4季」被誤判成集數。
    if re.search(r"\d{1,2}\s*(?:-|~|～|－|—|至|到)\s*\d{1,2}\s*季", text):
        return None

    patterns = [
        # 第 1-12 集 / 第1～12話
        r"第\s*(\d{1,3})\s*(?:-|~|～|－|—|至|到)\s*(\d{1,3})\s*(?:集|話|话)",
        # 1-12集 / 1～12話
        r"(\d{1,3})\s*(?:-|~|～|－|—|至|到)\s*(\d{1,3})\s*(?:集|話|话)",
        # EP1-EP12 / ep 1 to ep 12
        r"(?:ep\.?|episode\s*)\s*(\d{1,3})\s*(?:-|~|～|－|—|至|到)\s*(?:ep\.?|episode\s*)?\s*(\d{1,3})",
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            start = int(match.group(1))
            end = int(match.group(2))
            if end >= start:
                return start, end

    return None


def extract_single_episode_number_from_title(title):
    """
    從影片標題抓單一集數標記，例如 EP3、第 14 集、episode 2。
    有集數範圍時交給 extract_episode_range_from_title() 判斷。
    """
    if not title or extract_episode_range_from_title(title):
        return None

    text = str(title)
    patterns = [
        r"\b(?:ep\.?|episode)\s*(\d{1,3})\b",
        r"第\s*(\d{1,3})\s*(?:集|話|话)\b",
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            return int(match.group(1))

    return None


def normalize_youtube_match_text(text):
    """
    YouTube 標題比對用：
    - 簡繁常見字做粗略統一
    - 移除標點與空白
    目的不是翻譯，而是避免「與/与、惡/恶、劇/剧」造成比對失敗。
    """
    if not text:
        return ""

    text = str(text).lower()
    variant_map = str.maketrans({
        "与": "與", "恶": "惡", "约": "約", "回": "迴", "廻": "迴", "遊": "游", "剧": "劇", "爱": "愛",
        "会": "會", "恋": "戀", "财": "財", "产": "產", "权": "權",
        "灭": "滅", "门": "門", "进": "進", "来": "來", "现": "現",
        "帅": "帥", "气": "氣", "夺": "奪", "亿": "億", "约": "約",
        "韩": "韓", "国": "國", "结": "結", "费": "費", "总": "總",
        "话": "話", "间": "間", "导": "導", "区": "區", "战": "戰",
        "个": "個", "这": "這", "为": "為", "长": "長", "对": "對",
        "时": "時", "觉": "覺", "称": "稱", "实": "實", "线": "線",
        "觉": "覺", "节": "節", "义": "義", "恶": "惡", "诈": "詐",
        "达": "達",
    })
    text = text.translate(variant_map)
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]+", "", text)
    return text


def has_chinese_text(text):
    """YouTube 搜尋只使用中文片名，不用英文原文名。"""
    return bool(text and re.search(r"[\u4e00-\u9fff]", str(text)))


def generate_youtube_chinese_aliases_by_gemini(selected_option, base_aliases, max_aliases=6):
    """
    選定作品後，請 Gemini 補出 YouTube 常見中文譯名。
    只回台灣繁中名、大陸簡中名或常見華語圈譯名；不拿英文、韓文、日文去搜尋 YouTube。
    """
    if genai is None or not gemini_client:
        return []

    selected_option = selected_option or {}
    representative = selected_option.get("representative") or {}
    related_sources = selected_option.get("related_sources", []) or []

    context_values = []

    def add_context(value):
        if not value:
            return
        value = str(value).strip()
        if value and value not in context_values:
            context_values.append(value)

    add_context(selected_option.get("display_title"))
    add_context(representative.get("title"))
    add_context(representative.get("original_title"))
    for alias in representative.get("aliases", []) or []:
        add_context(alias)
    for item in related_sources:
        add_context(item.get("title"))
        add_context(item.get("original_title"))
        for alias in item.get("aliases", []) or []:
            add_context(alias)
    for alias in base_aliases or []:
        add_context(alias)

    cache_key = normalize_for_match(" ".join(context_values[:12]))
    if not cache_key:
        return []
    if cache_key in YOUTUBE_ALIAS_RESOLVE_CACHE:
        return YOUTUBE_ALIAS_RESOLVE_CACHE[cache_key][:max_aliases]

    year = extract_year(representative.get("date", ""))
    prompt = f"""
你是台灣使用者的 YouTube 中文影劇解說搜尋別名助手。
請根據下列已確認的同一部作品資訊，列出 YouTube 中文標題可能使用的作品譯名。

作品資訊：
{json.dumps({
    "display_title": selected_option.get("display_title", ""),
    "representative_title": representative.get("title", ""),
    "representative_original_title": representative.get("original_title", ""),
    "year": year,
    "known_titles": context_values[:12],
}, ensure_ascii=False, indent=2)}

規則：
1. 只輸出 JSON 陣列，不要解釋。
2. 只輸出台灣繁體中文片名、中國大陸簡體片名、或常見華語圈中文譯名。
3. 不要輸出英文、韓文、日文、羅馬拼音或沒有中文的名稱。
4. 不要輸出劇情句、人物描述、類型詞或搜尋詞，例如「解說」「一口氣看完」。
5. 優先輸出 YouTube 中文解說標題最可能使用的名稱。
6. 最多輸出 {max_aliases} 個。

範例：
輸入作品：有利的詐欺 / 이로운 사기 / Delightfully Deceitful
輸出：["有利的詐欺", "有益的欺诈", "有益的詐欺", "有益的欺詐"]
"""

    try:
        response = generate_gemini_content_with_retry(
            model="gemini-2.5-flash",
            contents=prompt,
            purpose="Gemini 補 YouTube 中文譯名",
            max_retries=1,
        )
        raw_aliases = extract_json_array(response.text or "") or []
    except Exception as e:
        if DEBUG:
            print(f"Gemini 補 YouTube 中文譯名失敗：{e}")
        return []

    aliases = []
    for value in raw_aliases:
        if not isinstance(value, str):
            continue
        value = clean_wikipedia_alias_title(value)
        if not value or not has_chinese_text(value):
            continue
        if re.search(r"[\u3040-\u30ff\uac00-\ud7af]", value):
            continue
        if len(value) > 30:
            continue
        if any(bad in value for bad in ["解說", "解说", "一口氣", "一口气", "看完", "劇情", "剧情"]):
            continue
        if value not in aliases:
            aliases.append(value)

    YOUTUBE_ALIAS_RESOLVE_CACHE[cache_key] = aliases
    return aliases[:max_aliases]


def build_youtube_work_aliases(selected_option, work_title=""):
    """
    建立 YouTube 相關性判斷用的作品別名。
    來源包含：顯示名稱、代表資料、related_sources 的 title / original_title。
    """
    aliases = []

    def add(value):
        if not value:
            return
        value = str(value).strip()
        if not has_chinese_text(value):
            return
        if not value or value in aliases:
            return
        aliases.append(value)

    add(work_title)

    if selected_option:
        add(selected_option.get("display_title"))
        representative = selected_option.get("representative") or {}
        add(representative.get("title"))
        add(representative.get("original_title"))
        for alias in representative.get("aliases", []) or []:
            add(alias)

        for item in selected_option.get("related_sources", []) or []:
            add(item.get("title"))
            add(item.get("original_title"))
            for alias in item.get("aliases", []) or []:
                add(alias)

    for canonical_title, alias_values in YOUTUBE_CHINESE_TITLE_ALIASES.items():
        all_values = [canonical_title] + alias_values
        all_norms = {normalize_youtube_match_text(value) for value in all_values}
        current_norms = {normalize_youtube_match_text(alias) for alias in aliases}
        if current_norms & all_norms:
            for value in alias_values:
                add(value)

    if selected_option:
        for value in generate_youtube_chinese_aliases_by_gemini(selected_option, aliases):
            add(value)

    # 避免只有超短關鍵字造成誤判，例如單獨的「86」太寬。
    cleaned = []
    for alias in aliases:
        norm = normalize_youtube_match_text(alias)
        if len(norm) < 2:
            continue
        if norm.isdigit() and len(norm) <= 2:
            continue
        if alias not in cleaned:
            cleaned.append(alias)

    return cleaned


def youtube_query_term_matches_selected_season(term, selected_option):
    if not selected_option:
        return True

    season_number = selected_option.get("season_number") or parse_season_number_from_title(selected_option.get("display_title", ""))
    if not season_number or int(season_number) <= 1:
        return True

    term_norm = normalize_youtube_match_text(term)
    season_markers = {
        2: ["第二季", "第2季", "第二期", "第2期", "二季"],
        3: ["第三季", "第3季", "第三期", "第3期", "三季", "白鳥澤", "白鳥沢", "烏野高校vs白鳥澤學園高校", "烏野高校vs白鳥沢学園高校"],
        4: ["第四季", "第4季", "第四期", "第4期", "四季", "tothetop"],
    }
    markers = season_markers.get(int(season_number), [])
    return any(normalize_youtube_match_text(marker) in term_norm for marker in markers)


def extract_quoted_titles_from_youtube_title(video_title):
    if not video_title:
        return []
    titles = []
    for pattern in [r"《([^》]+)》", r"「([^」]+)」", r"『([^』]+)』"]:
        for match in re.finditer(pattern, video_title):
            title = match.group(1).strip()
            if title and title not in titles:
                titles.append(title)
    return titles


def build_youtube_required_title_terms(work_aliases):
    """
    續集或副標作品的 YouTube 標題必須命中較精準的核心詞。
    例如《阿凡達：水之道》不能只靠「阿凡達」通過，應命中「水之道」或「阿凡達2」。
    """
    aliases = [str(alias).strip() for alias in work_aliases or [] if alias]
    required = []

    def add(value):
        value = normalize_youtube_match_text(value)
        if len(value) >= 2 and value not in required:
            required.append(value)

    for alias in aliases:
        if re.search(r"[：:]", alias):
            tail = re.split(r"[：:]", alias, maxsplit=1)[1].strip()
            add(tail)

        match = re.search(r"(.+?)(?:\s*)(\d+|[ⅡⅢⅣⅤ]|第二部|第三部|第四部|第五部)$", alias)
        if match:
            base = match.group(1).strip()
            marker = match.group(2)
            marker_map = {
                "Ⅱ": "2", "Ⅲ": "3", "Ⅳ": "4", "Ⅴ": "5",
                "第二部": "2", "第三部": "3", "第四部": "4", "第五部": "5",
            }
            number = marker_map.get(marker, marker)
            add(f"{base}{number}")
            add(f"{base} {number}")

    return required


def youtube_title_matches_required_terms(video_title, required_terms):
    if not required_terms:
        return True
    title_norm = normalize_youtube_match_text(video_title)
    return any(term in title_norm for term in required_terms)


def is_youtube_quoted_title_match(quoted_title, work_aliases):
    quoted_norm = normalize_youtube_match_text(quoted_title)
    if not quoted_norm:
        return False

    required_terms = build_youtube_required_title_terms(work_aliases)
    if required_terms and not any(term in quoted_norm for term in required_terms):
        return False

    for alias in work_aliases or []:
        alias_norm = normalize_youtube_match_text(alias)
        if not alias_norm:
            continue

        if quoted_norm == alias_norm:
            return True

        if len(alias_norm) <= 4:
            continue

        if len(alias_norm) >= 5 and (quoted_norm in alias_norm or alias_norm in quoted_norm):
            return True

        if similarity(quoted_norm, alias_norm) >= 0.72:
            return True

    return False


def is_short_alias_embedded_in_other_title(title_norm, alias_norm):
    if len(alias_norm) > 4 or alias_norm not in title_norm:
        return False

    index = title_norm.find(alias_norm)
    before = title_norm[:index]
    after = title_norm[index + len(alias_norm):]

    # 短片名很容易撞到其他作品名，例如「你的名字」會撞到「當惡魔呼喊你的名字」。
    # 若前後還緊接中文，就比較像被包在另一個片名中。
    before_is_cjk = bool(before and re.search(r"[\u4e00-\u9fff]$", before))
    after_is_cjk = bool(after and re.search(r"^[\u4e00-\u9fff]", after))
    return before_is_cjk or after_is_cjk


def is_youtube_video_related_to_work(video_title, work_aliases):
    """
    避免搜尋結果混入其他劇，例如搜尋《與惡魔有約》卻抓到《某天，滅亡從我家玄關進來了》。
    原則：影片標題必須包含作品名或其別名；若標題內有《作品名》，也會做相似度判斷。
    """
    if not video_title:
        return False

    if not work_aliases:
        return True

    title_norm = normalize_youtube_match_text(video_title)
    quoted_titles = extract_quoted_titles_from_youtube_title(video_title)

    # 標題明確標出《某作品》時，以括號中的作品名為準。
    # 這可以擋掉「當惡魔呼喊你的名字」被誤認成「你的名字」。
    if quoted_titles:
        return any(is_youtube_quoted_title_match(quoted, work_aliases) for quoted in quoted_titles)

    required_terms = build_youtube_required_title_terms(work_aliases)
    if required_terms and not youtube_title_matches_required_terms(video_title, required_terms):
        return False

    for alias in work_aliases:
        alias_norm = normalize_youtube_match_text(alias)
        if not alias_norm:
            continue

        if len(alias_norm) >= 3 and alias_norm in title_norm:
            if is_short_alias_embedded_in_other_title(title_norm, alias_norm):
                continue
            return True

        # 英文別名允許用空白前的完整片語比對
        if re.search(r"[a-z]", alias_norm) and alias_norm in title_norm:
            return True

    return False


def detect_part_label(video_title):
    """
    偵測 YouTube 標題是否為分段影片。
    支援：上/中/下、上集/下集、前篇/後篇、Part 1/2/3、P1/P2/P3。
    回傳 dict 或 None。
    """
    if not video_title:
        return None

    title = str(video_title)
    lower = title.lower()

    # 《作品名》上！ / 《作品名》中！ / 《作品名》下！
    match = re.search(r"《[^》]+》\s*(上|中|下)\s*[！!。．\.\s]*", title)
    if match:
        label = match.group(1)
        mapping = {"上": "upper", "中": "middle", "下": "lower"}
        return {"type": mapping[label], "label": label, "reason": f"標題顯示為「{label}」分段影片"}

    patterns = [
        (r"(?:上半|前半|前篇|上篇|上集|上部|前編)", "upper", "上半 / 前篇 / 上集"),
        (r"(?:中篇|中集|中部)", "middle", "中篇 / 中集"),
        (r"(?:下半|後半|后半|後篇|后篇|下篇|下集|下部|後編)", "lower", "下半 / 後篇 / 下集"),
    ]
    for pattern, kind, label in patterns:
        if re.search(pattern, title, re.I):
            return {"type": kind, "label": label, "reason": f"標題顯示為「{label}」分段影片"}

    # Part / P 系列：回傳數字，後面用整組影片判斷是否連續。
    match = re.search(r"\bpart\s*([0-9]{1,2})\b", lower, re.I)
    if match:
        number = int(match.group(1))
        return {"type": "part", "number": number, "label": f"Part {number}", "reason": f"標題顯示為 Part {number} 分段影片"}

    match = re.search(r"\bp\s*([0-9]{1,2})\b", lower, re.I)
    if match:
        number = int(match.group(1))
        return {"type": "part", "number": number, "label": f"P{number}", "reason": f"標題顯示為 P{number} 分段影片"}

    return None


def find_complete_part_group(analyzed_videos):
    """
    判斷是否找到看起來完整的分段影片組。
    支援：上+下、上+中+下、前+後、Part 1+2、Part 1+2+3...。
    目前只負責辨識，不直接合併生成。
    """
    part_videos = [v for v in analyzed_videos if v.get("part_info")]
    if not part_videos:
        return []

    # 上/中/下 或 前/後 類型
    type_map = {}
    for v in part_videos:
        kind = v.get("part_info", {}).get("type")
        if kind and kind not in type_map:
            type_map[kind] = v

    if "upper" in type_map and "lower" in type_map:
        group = [type_map["upper"]]
        if "middle" in type_map:
            group.append(type_map["middle"])
        group.append(type_map["lower"])
        return group

    # Part 數字類型：只要有 1 且從 1 連續到最大，且至少兩支，就視為完整分段組候選。
    numbered = []
    seen_numbers = set()
    for v in part_videos:
        info = v.get("part_info", {})
        if info.get("type") == "part" and info.get("number"):
            number = info.get("number")
            if number not in seen_numbers:
                numbered.append(v)
                seen_numbers.add(number)

    if numbered:
        numbers = sorted(seen_numbers)
        if numbers[0] == 1 and len(numbers) >= 2 and numbers == list(range(1, max(numbers) + 1)):
            return sorted(numbered, key=lambda x: x.get("part_info", {}).get("number", 999))

    return []


def get_total_season_count_from_option(selected_option):
    """
    取得一部 TMDB TV 作品的主要季數。用來判斷「最終季」等於第幾季。
    抓不到時回傳 None。
    """
    if not selected_option:
        return None

    known_season = find_known_anime_season_info(selected_option)
    if known_season and known_season.get("total_seasons"):
        return known_season.get("total_seasons")

    anilist_metadata = get_anilist_season_metadata_from_option(selected_option)
    if anilist_metadata.get("total_seasons") and anilist_metadata.get("total_seasons") > 1:
        return anilist_metadata.get("total_seasons")

    wiki_metadata = fetch_wikipedia_season_metadata_for_option(selected_option)
    if wiki_metadata.get("total_seasons"):
        return wiki_metadata.get("total_seasons")

    declared_total_seasons = get_declared_total_seasons_from_option(selected_option)
    explicit_selected_season = selected_option.get("season_number") or (selected_option.get("representative") or {}).get("season_number")
    if declared_total_seasons and explicit_selected_season:
        return declared_total_seasons

    candidate_items = []
    representative = selected_option.get("representative")
    if representative:
        candidate_items.append(representative)
    for item in selected_option.get("related_sources", []) or []:
        if item:
            candidate_items.append(item)

    tmdb_tv_item = None
    for item in candidate_items:
        if item.get("source") == "TMDB TV" and item.get("tmdb_id"):
            tmdb_tv_item = item
            break

    if not tmdb_tv_item:
        return declared_total_seasons

    seasons = get_tmdb_tv_seasons(tmdb_tv_item.get("tmdb_id"))
    if seasons:
        return len(seasons)

    return declared_total_seasons


def parse_video_season_info(title, total_seasons=None):
    """
    解析 YouTube 標題描述的是哪一季或哪幾季。
    回傳：
    - {"type":"single", "season":1}
    - {"type":"range", "start":1, "end":4}
    - {"type":"unknown"}

    會把「最終季 / 最终季 / final season」轉換成 total_seasons。
    """
    if not title:
        return {"type": "unknown"}

    raw = str(title)
    text = raw.lower()
    norm = normalize_youtube_match_text(raw)

    # 最終季：要依作品總季數轉換，例如怪奇物語總共 5 季，最終季 = 第五季。
    final_keywords = ["最終季", "最终季", "最終章", "最终章", "finalseason", "lastseason"]
    if any(k in raw or k in norm for k in final_keywords):
        if total_seasons:
            return {"type": "single", "season": int(total_seasons), "label": f"最終季=第{total_seasons}季"}
        return {"type": "final", "season": None, "label": "最終季，但目前不知道總季數"}

    # 1-4季 / 1～4季 / 第1到第4季
    season_range_patterns = [
        r"第?\s*(\d{1,2})\s*(?:-|~|～|－|—|至|到)\s*第?\s*(\d{1,2})\s*季",
        r"s\s*(\d{1,2})\s*(?:-|~|～|－|—|to)\s*s?\s*(\d{1,2})",
        r"season\s*(\d{1,2})\s*(?:-|~|～|－|—|to)\s*(\d{1,2})",
    ]
    for pattern in season_range_patterns:
        match = re.search(pattern, text, re.I)
        if match:
            start = int(match.group(1))
            end = int(match.group(2))
            if end >= start:
                return {"type": "range", "start": start, "end": end, "label": f"第{start}-{end}季"}

    chinese_seasons = {
        "第一季": 1, "第1季": 1, "一季": 1,
        "第二季": 2, "第2季": 2, "二季": 2,
        "第三季": 3, "第3季": 3, "三季": 3,
        "第四季": 4, "第4季": 4, "四季": 4,
        "第五季": 5, "第5季": 5, "五季": 5,
        "第六季": 6, "第6季": 6, "六季": 6,
        "第七季": 7, "第7季": 7, "七季": 7,
        "第八季": 8, "第8季": 8, "八季": 8,
        "第九季": 9, "第9季": 9, "九季": 9,
        "第十季": 10, "第10季": 10, "十季": 10,
    }
    for key, value in chinese_seasons.items():
        if key in raw:
            return {"type": "single", "season": value, "label": key}

    # season 1 / s1
    match = re.search(r"season\s*(\d{1,2})", text, re.I)
    if match:
        return {"type": "single", "season": int(match.group(1)), "label": f"Season {match.group(1)}"}

    match = re.search(r"\bs\s*(\d{1,2})\b", text, re.I)
    if match:
        return {"type": "single", "season": int(match.group(1)), "label": f"S{match.group(1)}"}

    return {"type": "unknown"}


def is_video_season_compatible(selected_season, video_season_info):
    """
    判斷 YouTube 影片季數是否和使用者選定季數相符。
    不相符就不能當該季的完整劇情來源。
    """
    if not selected_season:
        return True, "使用者未指定季數"

    info_type = video_season_info.get("type")

    if info_type == "unknown":
        # 不確定時先保留，但不會加分成 complete。
        return True, "標題沒有明確標示季數"

    if info_type == "single":
        video_season = video_season_info.get("season")
        if video_season == selected_season:
            return True, f"影片標題季數符合第{selected_season}季"
        return False, f"影片標題是第{video_season}季，但使用者選的是第{selected_season}季"

    if info_type == "range":
        start = video_season_info.get("start")
        end = video_season_info.get("end")
        if start == selected_season and end == selected_season:
            return True, f"影片標題季數符合第{selected_season}季"
        # 例如使用者選第一季，但影片是 1-4 季回顧：包含第一季但不等同第一季，不能當第一季完整劇情。
        if start <= selected_season <= end:
            return False, f"影片標題涵蓋第{start}-{end}季，不等同於使用者選的第{selected_season}季"
        return False, f"影片標題涵蓋第{start}-{end}季，但使用者選的是第{selected_season}季"

    if info_type == "final":
        return True, "標題是最終季但目前無法判斷總季數，先保守保留"

    return True, "無法判斷季數，先保守保留"


def classify_youtube_completeness(video_title, total_episodes=None, selected_season=None, total_seasons=None, duration_seconds=None):
    """
    判斷 YouTube 解說影片是否像選定作品 / 選定季數的完整解說。
    回傳：complete / partial / uncertain / mismatch。

    判斷重點：
    1. 如果是只有一季的作品，外層會把 selected_season 設為 None，
       這樣標題不用寫「第一季」也能被當成整部作品完整解說。
    2. 先判斷「全集、完整版、一口氣看完、1~12集」等完整訊號，
       再判斷「前篇、後篇、上集、下集」等分段訊號。
       這樣可避免把作品正式副標題的「前篇」誤判成影片分段。
    """
    title = video_title or ""
    title_lower = title.lower()
    title_norm = normalize_youtube_match_text(title)

    video_season_info = parse_video_season_info(title, total_seasons=total_seasons)
    season_ok, season_reason = is_video_season_compatible(selected_season, video_season_info)
    if not season_ok:
        return "mismatch", season_reason

    non_selected_season_markers = [
        "劇場版", "剧场版", "劇場", "剧场", "電影版", "电影版",
        "ova", "oad", "番外篇", "番外", "特別篇", "特别篇",
        "所有劇場版", "所有剧场版"
    ]
    if selected_season and any(normalize_youtube_match_text(marker) in title_norm for marker in non_selected_season_markers):
        return "mismatch", f"影片標題是劇場版、OVA 或番外內容，不符合使用者選的第{selected_season}季"

    complete_keywords = [
        "全集", "完整", "完整版", "完整劇情", "完整剧情", "全季", "全篇", "一口氣看完", "一口气看完",
        "一口氣", "一口气", "看完", "分鐘看完", "分钟看完", "分看完", "快速看完",
        "完結", "完结", "結局", "结局", "全解析", "大合集", "合集"
    ]

    has_complete_keyword = (
        any(k in title_lower for k in complete_keywords)
        or any(normalize_youtube_match_text(k) in title_norm for k in complete_keywords)
    )

    early_part_info = detect_part_label(title)
    true_complete_markers = ["全集", "完整", "完整版", "完整劇情", "完整剧情", "合集", "大合集", "全劇", "全剧", "全季"]
    has_true_complete_marker = (
        any(k in title for k in true_complete_markers)
        or any(normalize_youtube_match_text(k) in title_norm for k in true_complete_markers)
    )
    if early_part_info and not has_true_complete_marker:
        return "partial", early_part_info.get("reason", "標題顯示為分段影片")

    single_episode_number = extract_single_episode_number_from_title(title)
    if single_episode_number and total_episodes and total_episodes > 1:
        return "partial", f"標題只標示第 {single_episode_number} 集，未完整涵蓋共 {total_episodes} 集"

    # === 通用型篇章與片長智慧防禦（全作品適用） ===
    # 如果 TMDB 顯示這季總集數很多（例如大於等於 20 集）
    if total_episodes and total_episodes >= 20:
        if duration_seconds and duration_seconds < 2400:  # 影片短於 40 分鐘

            # 1. 智慧檢查：標題有沒有寫明集數範圍，且範圍不夠完整
            check_range = extract_episode_range_from_title(title)
            if check_range:
                start_ep, end_ep = check_range
                # 如果標題的集數範圍根本沒涵蓋到這季的最後一集（例如 23 集只解說到第 12 集）
                if end_ep < total_episodes:
                    return "partial", f"該季總共 {total_episodes} 集，此影片（僅解說至第 {end_ep} 集）未完整涵蓋"

            # 2. 篇章字眼智慧嗅探：只要長度過短，且標題含有割裂字眼，同時「沒有」真正全季關鍵字
            has_split_marker = any(marker in title.lower() for marker in ["篇", "編", "時期", "part", "分段", "分期"])
            has_complete_marker = any(k in title for k in ["全集", "完整", "合集", "全劇", "全剧", "全季"])
            has_quick_complete_marker = any(k in title for k in ["一口氣", "一口气", "看完", "分鐘看完", "分钟看完", "分看完"])

            if has_split_marker and not has_complete_marker:
                return "partial", f"大季度作品（共 {total_episodes} 集）且影片短於40分鐘，標題帶有「篇章/Part」等局部割裂字眼，判定為不完整"

            if has_quick_complete_marker and not has_complete_marker:
                return "partial", f"大季度作品（共 {total_episodes} 集）且影片短於40分鐘，標題只有「一口氣/看完」等壓縮字眼，缺少全季完整訊號，判定為不完整"

    # 集數範圍：只判斷集/話/EP，不把 1-4季 當成集數。
    episode_range = extract_episode_range_from_title(title)
    if episode_range:
        start, end = episode_range
        if total_episodes:
            if start <= 1 and end >= total_episodes:
                return "complete", f"標題集數範圍 {start}-{end} 涵蓋 TMDB 顯示的 {total_episodes} 集"
            return "partial", f"標題集數範圍 {start}-{end} 未完整涵蓋 TMDB 顯示的 {total_episodes} 集"
        elif has_complete_keyword:
            return "complete", "標題看起來是完整解說"
        else:
            return "uncertain", f"標題有集數範圍 {start}-{end}，但目前抓不到作品總集數，無法確認是否完整"

    if has_complete_keyword:
        if selected_season and video_season_info.get("type") == "unknown":
            return "uncertain", "標題看起來是解說影片，但沒有明確標示是否為所選季數"
        if selected_season and video_season_info.get("type") == "single":
            return "complete", f"標題看起來是第{selected_season}季完整解說"
        return "complete", "標題看起來是完整解說"

    # 沒有完整訊號時，才檢查分段訊號。
    part_info = detect_part_label(title)
    if part_info:
        return "partial", part_info.get("reason", "標題顯示為分段影片")

    # 如果標題明確是所選季數，但沒有完整關鍵字，仍保留為 uncertain。
    if selected_season and video_season_info.get("type") == "single" and video_season_info.get("season") == selected_season:
        return "uncertain", f"標題符合第{selected_season}季，但沒有明確標示完整解說"

    return "uncertain", "標題沒有明確標示完整或部分"

def analyze_youtube_candidates(videos, total_episodes=None, selected_season=None, total_seasons=None):
    analyzed = []

    for video in videos:
        part_info = detect_part_label(video.get("title", ""))
        video_season_info = parse_video_season_info(video.get("title", ""), total_seasons=total_seasons)
        duration_seconds = video.get("duration_seconds")
        status, reason = classify_youtube_completeness(
            video.get("title", ""),
            total_episodes=total_episodes,
            selected_season=selected_season,
            total_seasons=total_seasons,
            duration_seconds=duration_seconds
        )

        if duration_seconds is None:
            duration_status = "unknown"
            duration_reason = "抓不到影片長度"
        elif duration_seconds < MIN_YOUTUBE_VIDEO_SECONDS:
            duration_status = "too_short"
            duration_reason = "影片過短，可能不是完整解說"
        elif duration_seconds > MAX_YOUTUBE_VIDEO_SECONDS:
            duration_status = "ok"
            duration_reason = "超完整長影片，將自動啟動智慧分段生成機制"
        else:
            duration_status = "ok"
            duration_reason = "影片長度可處理"

        item = dict(video)
        item["part_info"] = part_info
        item["video_season_info"] = video_season_info
        item["completeness_status"] = status
        item["completeness_reason"] = reason
        item["duration_status"] = duration_status
        item["duration_reason"] = duration_reason
        analyzed.append(item)

    return analyzed


def score_youtube_candidate(video, work_aliases=None):
    """
    YouTube 候選影片評分。
    目標：不要只拿第一個看起來完整的影片，而是優先選真正像「完整劇情解說」的影片。
    """
    title = video.get("title", "") or ""
    title_norm = normalize_youtube_match_text(title)
    duration = video.get("duration_seconds") or 0
    score = 0

    strong_complete_keywords = [
        "一口氣看完", "一口气看完", "全集", "全劇", "全剧",
        "完整版", "完整劇情", "完整剧情", "全季", "全篇",
        "看完", "分鐘看完", "分钟看完", "分看完", "快速看完"
    ]
    explanation_keywords = [
        "劇情解說", "剧情解说", "電影解說", "电影解说", "韓劇解說", "韩剧解说",
        "恐怖片解說", "恐怖片解说", "解說", "解说", "recap", "explained", "summary"
    ]
    weak_intro_keywords = [
        "開播", "开播", "奪冠", "夺冠", "榜首", "影評", "影评",
        "推薦", "推荐", "彩蛋", "解析", "reaction", "trailer", "預告", "预告",
        "看前須知", "看前须知", "進場前必看", "进场前必看", "看前回顧", "看前回顾",
        "回顧", "回顾", "幕後", "幕后", "秘密", "票房", "排行榜", "top10",
        "劇場版", "剧场版", "ova", "oad", "番外篇", "番外", "特別篇", "特别篇",
        "全國五大王牌", "全国五大王牌", "所有對戰", "所有对战"
    ]
    collection_keywords = [
        "兩部合集", "两部合集", "2部", "兩部", "两部", "前兩部", "前两部",
        "合集", "編年史", "编年史", "電影漫畫遊戲", "电影漫画游戏"
    ]
    non_story_keywords = [
        "沒有暴雷", "无暴雷", "不暴雷", "看前須知", "看前须知",
        "進場前必看", "进场前必看", "看前回顧", "看前回顾",
        "幕後秘密", "幕后秘密", "票房", "最高票房", "最終戰", "最终战",
        "全解析", "細節", "细节", "彩蛋"
    ]
    single_episode_keywords = ["第1集", "第 1 集", "第一集", "ep1", "episode1"]

    required_terms = build_youtube_required_title_terms(work_aliases or [])
    if required_terms:
        if youtube_title_matches_required_terms(title, required_terms):
            score += 80
        else:
            score -= 80

    if any(normalize_youtube_match_text(k) in title_norm for k in strong_complete_keywords):
        score += 55

    if any(normalize_youtube_match_text(k) in title_norm for k in explanation_keywords):
        score += 25

    if "《" in title and "》" in title:
        score += 8

    # 完整劇情解說通常會有一定長度，短片比較像介紹、影評或單集片段。
    if 40 * 60 <= duration <= 75 * 60:
        score += 35
    elif 25 * 60 <= duration < 40 * 60:
        score += 22
    elif 15 * 60 <= duration < 25 * 60:
        score += 8
    elif duration and duration < 15 * 60:
        score -= 30

    # 開播推薦、榜單、影評、彩蛋解析比較不像完整劇情精華。
    for keyword in weak_intro_keywords:
        if normalize_youtube_match_text(keyword) in title_norm:
            score -= 18

    for keyword in collection_keywords:
        if normalize_youtube_match_text(keyword) in title_norm:
            score -= 55

    for keyword in non_story_keywords:
        if normalize_youtube_match_text(keyword) in title_norm:
            score -= 70

    has_strong_complete = any(normalize_youtube_match_text(k) in title_norm for k in strong_complete_keywords)
    for keyword in single_episode_keywords:
        if normalize_youtube_match_text(keyword) in title_norm:
            score -= 8 if has_strong_complete else 35

    status = video.get("completeness_status")
    duration_status = video.get("duration_status")

    if status == "complete":
        score += 45
    elif status == "uncertain":
        score += 5
    elif status == "partial":
        score -= 45
    elif status == "mismatch":
        score -= 999

    if duration_status != "ok":
        score -= 999

    video["candidate_score"] = score
    return score


def choose_best_youtube_candidate(analyzed_videos):
    """
    從所有可用 YouTube 候選中選分數最高者。
    不再採用「第一個 complete 就用」的舊邏輯，避免選到短的開播介紹或影評。
    """
    usable_videos = [
        video for video in analyzed_videos
        if video.get("duration_status") == "ok"
        and video.get("completeness_status") not in ["mismatch", "partial"]
    ]

    if not usable_videos:
        return None

    for video in usable_videos:
        score_youtube_candidate(video)

    usable_videos.sort(key=lambda video: video.get("candidate_score", -999), reverse=True)
    best_video = usable_videos[0]

    if best_video.get("candidate_score", 0) >= MIN_YOUTUBE_CANDIDATE_SCORE:
        return best_video

    return None


def get_ranked_usable_youtube_candidates(analyzed_videos, work_aliases=None):
    """
    依分數排序所有可嘗試的 YouTube 候選，供生成失敗時自動換下一支。
    """
    usable_videos = [
        video for video in analyzed_videos
        if video.get("duration_status") == "ok"
        and video.get("completeness_status") not in ["mismatch", "partial"]
    ]

    for video in usable_videos:
        score_youtube_candidate(video, work_aliases=work_aliases)

    ranked = sorted(
        usable_videos,
        key=lambda video: video.get("candidate_score", -999),
        reverse=True,
    )

    candidates = []
    for video in ranked:
        score = video.get("candidate_score", 0)
        if score >= MIN_YOUTUBE_CANDIDATE_SCORE:
            candidates.append(video)

    return candidates


def build_youtube_unavailable_message(work_title, analyzed_videos):
    if not analyzed_videos:
        return fallback_story_summary_message(work_title)

    complete_long = [
        v for v in analyzed_videos
        if v.get("completeness_status") == "complete" and v.get("duration_status") == "too_long"
    ]

    partial_videos = [
        v for v in analyzed_videos
        if v.get("completeness_status") == "partial"
    ]

    uncertain_videos = [
        v for v in analyzed_videos
        if v.get("completeness_status") == "uncertain"
    ]

    complete_part_group = find_complete_part_group(analyzed_videos)

    lines = ["參考資料來源："]
    for i, video in enumerate(analyzed_videos, 1):
        lines.append(f"{i}. YouTube 解說影片：{video.get('title', '未知影片')}")
        lines.append(f"   連結：{video.get('url', '')}")
        lines.append(f"   長度：{video.get('duration_text') or format_seconds_to_duration(video.get('duration_seconds'))}")
        lines.append(f"   判斷：{video.get('completeness_reason')}；{video.get('duration_reason')}")

    lines.append("\n完整劇情精華：")

    if complete_part_group:
        bad_parts = [v for v in complete_part_group if v.get("duration_status") != "ok"]
        if bad_parts:
            lines.append("有找到同一部作品的分段解說影片組，但其中有影片長度過長或無法確認長度，因此暫時無法自動合併成完整劇情精華。")
        else:
            lines.append("有找到同一部作品的分段解說影片組，但本次未能成功合併成完整劇情精華。")
        lines.append("\n偵測到的分段影片組：")
        for video in complete_part_group:
            lines.append(f"- {video.get('title', '未知影片')}")
            lines.append(f"  連結：{video.get('url', '')}")
            lines.append(f"  長度：{video.get('duration_text') or format_seconds_to_duration(video.get('duration_seconds'))}")
    elif complete_long:
        lines.append("有找到超完整的 YouTube 解說長影片，但本次自動分段生成機制未能成功合併，建議稍後再試或檢查網路連線。")
    elif partial_videos:
        lines.append("目前找到的 YouTube 解說影片看起來只涵蓋部分劇情，因此不適合直接產生完整劇情精華。")
    elif uncertain_videos:
        lines.append("目前找到的 YouTube 解說影片無法確認是否涵蓋完整劇情，因此暫時不直接產生完整劇情精華。")
    else:
        lines.append("目前沒有找到可用且長度適合的完整解說影片，因此無法產生完整劇情精華。")

    return "\n".join(lines)


def clean_youtube_title(title):
    if not title:
        return "未知影片"

    title = html.unescape(title)
    title = title.replace("\\u0026", "&")
    title = re.sub(r"\\+", "", title)
    title = re.sub(r"\s+", " ", title)
    return title.strip()


def search_youtube_explanation_videos(work_title, limit=20, work_aliases=None, selected_option=None):
    """
    搜尋 YouTube 上可能的劇情解說影片。
    這裡只抓公開搜尋結果的影片標題、連結與可解析到的影片長度，不下載影片、不抓字幕。

    搜尋策略：
    - 優先搜尋「一口氣看完、全集、完整版、完整劇情」這類完整解說詞。
    - 不再主打「懶人包」，因為它常抓到介紹、影評或短片。
    - 搜尋完先保留較多候選，後面再用 score_youtube_candidate() 評分挑最佳影片。
    """
    if not work_title:
        return []

    query_terms = []

    def add_query_term(value):
        if not value:
            return
        value = str(value).strip()
        if not value:
            return
        if not has_chinese_text(value):
            return
        # 避免太長的完整季名讓搜尋變窄，保留原字串，同時也保留作品主標題。
        if value not in query_terms:
            query_terms.append(value)

    add_query_term(work_title)

    for alias in work_aliases or []:
        add_query_term(alias)

    season_number = (selected_option or {}).get("season_number") or parse_season_number_from_title(work_title)
    if not season_number or int(season_number) <= 1:
        # 只有未指定季數或第一季才切主標題；續季必須保留季別訊號，避免搜尋到第一季或整系列。
        base_title = re.split(r"[：:（(]", work_title)[0].strip()
        add_query_term(base_title)

    # YouTube 常使用不同華語圈譯名，保留多一點中文別名避免漏掉陸譯標題。
    if selected_option:
        query_terms = [
            term for term in query_terms
            if youtube_query_term_matches_selected_season(term, selected_option)
        ]
    query_terms = query_terms[:8]

    if not query_terms:
        return []

    query_suffixes = [
        "一口氣看完",
        "一口气看完",
        "全集 解說",
        "全集 解说",
        "完整版 解說",
        "完整版 解说",
        "完整劇情",
        "完整剧情",
        "劇情解說",
        "剧情解说",
        "解說",
        "解说"
    ]

    queries = []
    for term in query_terms:
        for suffix in query_suffixes:
            query = f"{term} {suffix}".strip()
            if query not in queries:
                queries.append(query)

    videos = []
    seen_video_ids = set()
    max_candidates = max(limit * 2, 40)
    raw_video_count = 0
    unrelated_count = 0
    not_explanation_count = 0

    for query_index, query in enumerate(queries, 1):
        try:
            url = "https://www.youtube.com/results"
            params = {
                "search_query": query
            }

            headers = {
                "User-Agent": "Mozilla/5.0",
                "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8"
            }

            response = requests.get(url, params=params, headers=headers, timeout=10)
            response.raise_for_status()
            page_text = response.text

            for match in re.finditer(r'"videoId":"([a-zA-Z0-9_-]{11})"', page_text):
                video_id = match.group(1)

                if video_id in seen_video_ids:
                    continue
                raw_video_count += 1

                start = max(0, match.start() - 1200)
                end = min(len(page_text), match.end() + 2000)
                window = page_text[start:end]

                title_match = re.search(r'"title":\{"runs":\[\{"text":"(.*?)"\}\]', window)
                if not title_match:
                    title_match = re.search(r'"title":\{"simpleText":"(.*?)"\}', window)

                video_title = clean_youtube_title(title_match.group(1)) if title_match else "未知影片"

                if work_aliases and not is_youtube_video_related_to_work(video_title, work_aliases):
                    unrelated_count += 1
                    continue

                duration_text, duration_seconds = extract_youtube_duration_from_window(window)

                title_norm = normalize_youtube_match_text(video_title)
                useful_keywords = [
                    "解說", "解说", "劇情", "剧情", "一口氣", "一口气", "看完",
                    "完整", "完整版", "全集", "完結", "完结", "高分劇集", "高分剧集",
                    "爽劇", "爽剧", "恐怖", "懸疑", "悬疑", "驚悚", "惊悚",
                    "summary", "explained", "recap", "story"
                ]

                # 標題沒有明顯解說詞，但影片夠長且包含作品名時，也保留給後續評分。
                has_useful_keyword = any(normalize_youtube_match_text(k) in title_norm for k in useful_keywords)
                is_long_enough_to_consider = bool(duration_seconds and duration_seconds >= 20 * 60)
                if not has_useful_keyword and not is_long_enough_to_consider:
                    not_explanation_count += 1
                    continue

                youtube_url = f"https://www.youtube.com/watch?v={video_id}"

                seen_video_ids.add(video_id)
                videos.append({
                    "title": video_title,
                    "url": youtube_url,
                    "query": query,
                    "duration_text": duration_text,
                    "duration_seconds": duration_seconds
                })

                if len(videos) >= max_candidates:
                    return videos[:limit]

        except Exception as e:
            if DEBUG:
                print(f"搜尋 YouTube 解說影片失敗：{e}")
            continue

    return videos[:limit]

STORY_SUMMARY_TIMEOUT_SECONDS = 300
STORY_SUMMARY_UNAVAILABLE_MESSAGE = "目前沒有找到這部作品足夠完整的劇情資料，因此暫時無法生成完整劇情精華。"


def fallback_story_summary_message(work_title=None):
    return STORY_SUMMARY_UNAVAILABLE_MESSAGE


def no_complete_story_info_message():
    return STORY_SUMMARY_UNAVAILABLE_MESSAGE


def is_no_complete_story_info(text):
    value = text or ""
    old_markers = [
        "目前沒有找到符合條件的完整劇情資訊",
        "目前沒有找到可用的解說影片",
        "無法產生完整劇情精華",
        "分段影片摘要產生失敗",
        "暫時無法合併成完整劇情精華",
    ]
    return STORY_SUMMARY_UNAVAILABLE_MESSAGE in value or any(marker in value for marker in old_markers)


def get_work_title_from_option(selected_option):
    selected_option = selected_option or {}
    representative = selected_option.get("representative") or {}
    return (
        selected_option.get("display_title")
        or selected_option.get("title")
        or representative.get("display_title")
        or representative.get("title")
        or "這部作品"
    )


@contextmanager
def timed_story_source_step(name, count_label="集"):
    start = time.perf_counter()
    result = {"count": None}
    try:
        yield result
    finally:
        elapsed = time.perf_counter() - start
        count_text = ""
        if result["count"] is not None:
            count_text = f"，找到 {result['count']} {count_label}"


def is_story_summary_deadline_exceeded(deadline):
    return deadline is not None and time.monotonic() >= deadline


def generate_story_summary_from_database_sources(selected_option, analyzed_videos=None, deadline=None):
    if is_story_summary_deadline_exceeded(deadline):
        return fallback_story_summary_message()

    with timed_story_source_step("第二順位：官方網站單集簡介") as step:
        official_package = build_official_episode_story_package(selected_option)
        if official_package:
            step["count"] = len(official_package.get("episodes") or [])
    if is_story_summary_deadline_exceeded(deadline):
        return fallback_story_summary_message()
    if is_complete_episode_package(official_package):
        with timed_story_source_step("依官方網站單集簡介產生完整劇情精華", count_label="段") as step:
            story_summary = generate_story_summary_from_episode_package(official_package, analyzed_videos)
            step["count"] = len(split_story_paragraphs(extract_story_body(story_summary)))
        if story_summary and not is_fallback_story_summary(story_summary, official_package.get("work_title", "")):
            return story_summary
        return format_episode_story_fallback(official_package)

    if is_story_summary_deadline_exceeded(deadline):
        return fallback_story_summary_message()
    with timed_story_source_step("第三順位：Wikipedia episode list") as step:
        wikipedia_package = build_wikipedia_episode_story_package(selected_option)
        if wikipedia_package:
            step["count"] = len(wikipedia_package.get("episodes") or [])
    if is_story_summary_deadline_exceeded(deadline):
        return fallback_story_summary_message()
    if is_complete_episode_package(wikipedia_package):
        with timed_story_source_step("依 Wikipedia 單集資料產生完整劇情精華", count_label="段") as step:
            story_summary = generate_story_summary_from_episode_package(wikipedia_package, analyzed_videos)
            step["count"] = len(split_story_paragraphs(extract_story_body(story_summary)))
        if story_summary and not is_fallback_story_summary(story_summary, wikipedia_package.get("work_title", "")):
            return story_summary
        return format_episode_story_fallback(wikipedia_package)

    if is_story_summary_deadline_exceeded(deadline):
        return fallback_story_summary_message()
    with timed_story_source_step("第四順位：Fandom episode guide") as step:
        fandom_package = build_fandom_episode_story_package(selected_option)
        if fandom_package:
            step["count"] = len(fandom_package.get("episodes") or [])
    if is_story_summary_deadline_exceeded(deadline):
        return fallback_story_summary_message()
    if is_complete_episode_package(fandom_package):
        with timed_story_source_step("依 Fandom 單集資料產生完整劇情精華", count_label="段") as step:
            story_summary = generate_story_summary_from_episode_package(fandom_package, analyzed_videos)
            step["count"] = len(split_story_paragraphs(extract_story_body(story_summary)))
        if story_summary and not is_fallback_story_summary(story_summary, fandom_package.get("work_title", "")):
            return story_summary
        return format_episode_story_fallback(fandom_package)

    return no_complete_story_info_message()


def find_known_fandom_anime_page(selected_option):
    texts = get_option_texts(selected_option)
    text_keys = [normalize_for_match(text) for text in texts if text]

    for page in KNOWN_FANDOM_ANIME_PAGES:
        for alias in page.get("aliases", []):
            alias_key = normalize_for_match(alias)
            if alias_key and any(alias_key in text_key or text_key in alias_key for text_key in text_keys):
                return page.get("url")
    return ""


def fetch_soup(url, timeout=15):
    response = requests.get(url, headers=HEADERS, timeout=timeout)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def clean_fandom_text(text):
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"\[\s*\d+\s*\]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_fandom_section_text(soup, section_names):
    if not soup:
        return ""

    section_keys = {normalize_for_match(name) for name in section_names}
    content = soup.select_one(".mw-parser-output") or soup
    headings = content.find_all(["h2", "h3"])

    for heading in headings:
        heading_text = clean_fandom_text(heading.get_text(" ", strip=True)).replace("[]", "")
        if normalize_for_match(heading_text) not in section_keys:
            continue

        parts = []
        for sibling in heading.find_next_siblings():
            if sibling.name in ["h2", "h3"]:
                break
            if sibling.name in ["p", "ul", "ol"]:
                text = clean_fandom_text(sibling.get_text(" ", strip=True))
                if text:
                    parts.append(text)

        return "\n".join(parts).strip()

    return ""


def extract_fandom_episode_links(anime_page_url, soup, max_episodes=30):
    content = soup.select_one(".mw-parser-output") or soup
    links = []
    seen = set()
    in_episode_list = False

    for node in content.find_all(["h2", "table", "ul", "ol", "p"]):
        if node.name == "h2":
            heading = clean_fandom_text(node.get_text(" ", strip=True)).replace("[]", "")
            heading_key = normalize_for_match(heading)
            if heading_key == normalize_for_match("Episode List"):
                in_episode_list = True
                continue
            if in_episode_list:
                break

        if not in_episode_list:
            continue

        for link in node.find_all("a", href=True):
            href = link.get("href", "")
            text = clean_fandom_text(link.get_text(" ", strip=True))
            if not href.startswith("/wiki/"):
                continue
            if ":" in href:
                continue
            if re.search(r"/wiki/Episode[_%20-]*\d+", href, re.I) or text:
                url = urljoin(anime_page_url, href)
                if url not in seen and text and not text.lower().startswith("cour"):
                    links.append({"title": text, "url": url})
                    seen.add(url)
            if len(links) >= max_episodes:
                return links

    return links[:max_episodes]


def fetch_fandom_episode_details(episode_links, max_episodes=25):
    episodes = []
    for index, episode in enumerate(episode_links[:max_episodes], 1):
        try:
            soup = fetch_soup(episode.get("url"))
            title = clean_fandom_text(soup.select_one("#firstHeading").get_text(" ", strip=True)) if soup.select_one("#firstHeading") else episode.get("title", f"第 {index} 集")
            synopsis = extract_fandom_section_text(soup, ["Synopsis"])
            plot = extract_fandom_section_text(soup, ["Plot"])
            story_text = plot or synopsis
            if story_text:
                episodes.append({
                    "episode_number": index,
                    "title": title or episode.get("title", f"第 {index} 集"),
                    "url": episode.get("url"),
                    "synopsis": synopsis,
                    "plot": plot,
                    "story_text": story_text,
                })
        except Exception as e:
            if DEBUG:
                print(f"抓取 Fandom 單集頁失敗：{episode.get('url')}，{e}")
            continue
    return episodes


def build_episode_search_titles(selected_option):
    titles = []

    def add_title(value):
        if value is None:
            return
        value = str(value).strip()
        if value and value not in titles:
            titles.append(value)

    add_title(selected_option.get("display_title"))
    add_title(selected_option.get("title"))
    add_title(selected_option.get("original_title"))

    for alias in selected_option.get("aliases", []) or []:
        add_title(alias)

    representative = selected_option.get("representative") or {}
    add_title(representative.get("title"))
    add_title(representative.get("original_title"))
    for alias in representative.get("aliases", []) or []:
        add_title(alias)

    for source in selected_option.get("related_sources", []) or []:
        add_title(source.get("title"))
        add_title(source.get("original_title"))
        for alias in source.get("aliases", []) or []:
            add_title(alias)

    return titles


def get_minimum_episode_count(expected_count):
    if not expected_count:
        return 3
    return max(3, math.ceil(int(expected_count) * 0.8))


def is_complete_episode_package(package):
    if not package:
        return False
    episodes = package.get("episodes") or []
    expected_count = package.get("expected_episode_count") or package.get("episode_count")
    if not expected_count:
        return len(episodes) >= 3
    return len(episodes) >= get_minimum_episode_count(expected_count)


def get_episode_package_threshold(selected_option):
    expected_count = get_episode_count_from_option(selected_option) or 0
    return expected_count, get_minimum_episode_count(expected_count)


def is_episode_count_complete_for_option(selected_option, episodes, source_label="單集資料"):
    found_count = len(episodes or [])
    expected_count, minimum_count = get_episode_package_threshold(selected_option)
    if found_count < minimum_count:
        return False
    return True


def normalize_episode_finder_package(selected_option, finder_result, source_name):
    if not finder_result:
        return None

    title = get_work_title_from_option(selected_option)
    season_number = selected_option.get("season_number")
    expected_count = get_episode_count_from_option(selected_option) or None

    try:
        import episode_summary_finder
        clean_episode_text = episode_summary_finder.clean_text
    except Exception:
        clean_episode_text = clean_text

    episodes = []
    for episode in finder_result.get("episodes") or []:
        story_text = clean_episode_text(episode.get("summary") or episode.get("story_text") or "")
        if not story_text:
            continue
        episodes.append({
            "episode_number": episode.get("episode_number"),
            "absolute_episode_number": episode.get("absolute_episode_number"),
            "title": episode.get("title", ""),
            "url": episode.get("url", ""),
            "synopsis": story_text if episode.get("section") == "Synopsis" else "",
            "plot": story_text if episode.get("section") != "Synopsis" else "",
            "story_text": story_text,
        })

    return {
        "source_name": source_name,
        "work_title": title,
        "source_url": finder_result.get("source_page", ""),
        "episode_count": finder_result.get("episode_count") or len(episodes),
        "expected_episode_count": expected_count,
        "episodes_found": len(episodes),
        "total_episode_links": finder_result.get("total_episode_links"),
        "season_number": season_number,
        "episodes": episodes,
    }


def build_official_episode_story_package(selected_option):
    try:
        import official_episode_finder
    except Exception as e:
        if DEBUG:
            print(f"官方網站單集資料 provider 不可用：{e}")
        return None

    expected_count = get_episode_count_from_option(selected_option) or None
    try:
        package = official_episode_finder.find_official_episode_summaries(
            build_episode_search_titles(selected_option),
            season=selected_option.get("season_number"),
            expected_episode_count=expected_count,
        )
    except Exception as e:
        if DEBUG:
            print(f"抓取官方網站單集資料失敗：{e}")
        return None

    if not package:
        return None

    package.setdefault("source_name", "官方網站單集簡介")
    package.setdefault("work_title", get_work_title_from_option(selected_option))
    package.setdefault("expected_episode_count", expected_count)
    package["episodes_found"] = len(package.get("episodes") or [])
    if not is_complete_episode_package(package):
        return None
    return package


def build_wikipedia_episode_story_package(selected_option):
    try:
        import episode_summary_finder
    except Exception as e:
        if DEBUG:
            print(f"使用 Episode Finder 抓取 Wikipedia 單集資料失敗：{e}")
        return None

    attempted_titles = []
    finder_diagnostics = []
    for candidate_title in build_episode_search_titles(selected_option):
        attempted_titles.append(candidate_title)
        current_result = episode_summary_finder.find_episode_summaries(
            candidate_title,
            max_episodes=None,
            season=selected_option.get("season_number"),
            source_filter="wikipedia",
        )
        diagnostics = getattr(episode_summary_finder, "LAST_FIND_EPISODE_SUMMARY_DIAGNOSTICS", []) or []
        if diagnostics:
            finder_diagnostics.append(f"標題「{candidate_title}」：")
            finder_diagnostics.extend(diagnostics[:8])
        package = normalize_episode_finder_package(selected_option, current_result, "Wikipedia Episode List")
        if is_complete_episode_package(package):
            return package
    return None


def build_fandom_episode_story_package(selected_option):
    title = get_work_title_from_option(selected_option)
    season_number = selected_option.get("season_number")

    try:
        import episode_summary_finder

        finder_result = None
        attempted_titles = []
        finder_diagnostics = []
        for candidate_title in build_episode_search_titles(selected_option):
            attempted_titles.append(candidate_title)
            current_result = episode_summary_finder.find_episode_summaries(
                candidate_title,
                max_episodes=None,
                season=season_number,
                source_filter="fandom",
            )
            diagnostics = getattr(episode_summary_finder, "LAST_FIND_EPISODE_SUMMARY_DIAGNOSTICS", []) or []
            if diagnostics:
                finder_diagnostics.append(f"標題「{candidate_title}」：")
                finder_diagnostics.extend(diagnostics[:8])
            if current_result and is_episode_count_complete_for_option(
                selected_option,
                current_result.get("episodes") or [],
                "Episode Finder / Fandom",
            ):
                finder_result = current_result
                break

        if finder_result:
            package = normalize_episode_finder_package(selected_option, finder_result, "Fandom Episode Guide")
            if is_complete_episode_package(package):
                return package
    except Exception as e:
        if DEBUG:
            print(f"使用 Episode Finder 抓取 Fandom 單集資料失敗：{e}")

    fandom_url = find_known_fandom_anime_page(selected_option)
    if not fandom_url:
        return None

    try:
        soup = fetch_soup(fandom_url)
        episode_links = extract_fandom_episode_links(fandom_url, soup)
        episodes = fetch_fandom_episode_details(episode_links)
    except Exception as e:
        if DEBUG:
            print(f"抓取 Fandom Episode List 失敗：{e}")
        return None

    if not is_episode_count_complete_for_option(selected_option, episodes, "Fandom"):
        return None

    expected_count = get_episode_count_from_option(selected_option) or None
    return {
        "source_name": "Fandom Episode Guide",
        "work_title": title,
        "source_url": fandom_url,
        "expected_episode_count": expected_count,
        "episodes_found": len(episodes),
        "season_number": season_number,
        "episodes": episodes,
    }


def generate_story_summary_from_episode_package(package, analyzed_videos=None):
    work_title = package.get("work_title") or "這部作品"
    source_name = package.get("source_name") or "單集劇情資料"
    episodes = package.get("episodes") or []
    source_url = package.get("source_url", "")
    if not episodes:
        return fallback_story_summary_message(work_title)

    per_episode_limit = max(600, min(1200, 30000 // max(len(episodes), 1)))
    episode_text = "\n\n".join(
        f"第 {episode.get('episode_number')} 集：{episode.get('title')}\n"
        f"來源：{episode.get('url')}\n"
        f"劇情資料：{clean_story_summary_text(episode.get('story_text', ''))[:per_episode_limit]}"
        for episode in episodes
    )

    if genai is None or not gemini_client:
        return clean_story_summary_text(
            "參考資料來源：\n"
            f"1. {source_name}：{source_url}\n\n"
            "完整劇情精華：\n"
            "目前沒有可用的 YouTube 完整解說影片，因此以下改用單集劇情資料整理。\n\n"
            + "\n\n".join(
                f"第 {episode.get('episode_number')} 集：{episode.get('story_text')}"
                for episode in episodes
            )
        )

    prompt = f"""
你是繁體中文動畫劇情整理助手。

下面是從 {source_name} 抓取到的作品該季單集簡介資料。請幫我整理成第二則訊息：「完整劇情精華」。

重要規則：
1. 只根據下方單集簡介整理，不要加入資料中沒有的人物、事件、背景、動機或結局。
2. 使用台灣繁體中文。
3. 不要寫成單集流水帳。
4. 請把所有單集簡介整合成該季完整劇情精華。
5. 每段要有因果推進。
6. 主線詳寫，支線一句話帶過。
7. 人名、地名、組織名、角色稱謂前後一致。
8. 不要加入播出日期、製作公司、串流平台等非劇情資訊。
9. 「完整劇情精華」正文必須剛好 6 個自然段落，每段用一個空白行分隔；不要輸出 5 段、7 段或更多段。
10. 第六段只集中處理最核心的決戰、敗北、終局轉折與情感收束；前哨戰請放在第五段，不要讓第五段和第六段都像最終決戰。
11. 不要加小標題、段落編號、項目符號、Markdown 表格或粗體。

如果作品是《排球少年！！》第一季，請特別遵守：
- 第五段整理 IH 預賽開始、常波戰、伊達工戰與突破鐵壁。
- 第六段整理青葉城西決戰、影山的成長、烏野敗北與春高伏筆。
- 使用「IH 預賽」或「全國高中綜合體育大會預賽」，不要寫成「全國高中聯賽」。
- 月島螢和山口忠是一年級，不要把包含他們的隊伍稱為三年級生隊伍。

如果作品是《排球少年！！》第二季，請特別遵守：
- 開頭請寫「在 IH 預賽敗給青葉城西後」或「在全國高中綜合體育大會預賽敗給青葉城西後」，不要寫成「預賽預賽」。
- 東京篇請寫「前往東京參加由音駒等隊伍共同參與的合宿」，不要只寫成音駒訓練營。
- 東京合宿後，烏野是回到宮城繼續練習，不是回到關東。
- 條善寺是打法自由奔放的對手，不要寫成約戰已久的宿敵。
- 黃金川貫至是伊達工業的新舉球員，不是青葉城西球員；青葉城西靠整體實力與岩泉等攻擊取勝。
- 第五段整理春高預賽前半、條善寺戰、和久谷南戰、大地受傷與緣下接替、青葉城西對伊達工業。
- 第六段整理烏野再戰青葉城西、京谷登場、山口跳飄球、烏野勝出、白鳥澤與牛島決賽伏筆。

請使用格式：

參考資料來源：
1. {source_name}：{source_url}

完整劇情精華：
第一段。

第二段。

第三段。

第四段。

第五段。

第六段。

作品名稱：{work_title}

單集劇情資料：
{episode_text}
"""

    try:
        response = generate_gemini_content_with_retry(
            model="gemini-2.5-flash",
            contents=prompt,
            purpose="Gemini 依單集劇情資料產生備援劇情精華",
        )
        text = (response.text or "").strip()
        if text:
            cleaned = clean_story_summary_text(text)
            cleaned = normalize_story_summary_terms(cleaned, work_title)
            validation = validate_episode_story_output(cleaned)
            if validation["ok"]:
                return cleaned

            revision_prompt = build_episode_story_revision_prompt(prompt, cleaned, validation, work_title=work_title)
            revision_response = generate_gemini_content_with_retry(
                model="gemini-2.5-flash",
                contents=revision_prompt,
                purpose="Gemini 重寫單集資料劇情精華以符合 6 段格式",
            )
            revised = clean_story_summary_text((revision_response.text or "").strip())
            revised = normalize_story_summary_terms(revised, work_title)
            revised_validation = validate_episode_story_output(revised)
            if revised_validation["ok"]:
                return revised
            return revised or cleaned
    except Exception as e:
        print(f"Gemini 依單集劇情資料產生備援劇情精華失敗：{e}")

    return format_episode_story_fallback(package)


def generate_story_summary_from_fandom_episodes(fandom_package, analyzed_videos=None):
    fandom_package = dict(fandom_package or {})
    fandom_package.setdefault("source_name", "Fandom Episode Guide")
    return generate_story_summary_from_episode_package(fandom_package, analyzed_videos)


def format_episode_story_fallback(package, max_episodes=12):
    work_title = package.get("work_title") or "這部作品"
    source_name = package.get("source_name") or "單集劇情資料"
    source_url = package.get("source_url", "")
    episodes = package.get("episodes") or []
    if not episodes:
        return fallback_story_summary_message(work_title)

    lines = [
        "參考資料來源：",
        f"1. {source_name}：{source_url}",
        "",
        "完整劇情精華：",
        "目前沒有可用的 YouTube 完整解說影片，因此以下改用單集劇情資料整理。",
        "",
    ]
    for episode in episodes[:max_episodes]:
        story_text = clean_story_summary_text(episode.get("story_text", ""))
        if not story_text:
            continue
        episode_number = episode.get("episode_number") or "?"
        title = episode.get("title") or ""
        heading = f"第 {episode_number} 集"
        if title:
            heading += f"：{title}"
        lines.append(f"{heading}\n{story_text}")
        lines.append("")

    remaining = len(episodes) - max_episodes
    if remaining > 0:
        lines.append(f"其餘還有 {remaining} 集單集資料，已先略過以避免輸出過長。")

    return clean_story_summary_text("\n".join(lines).strip())


def format_fandom_episode_story_fallback(fandom_package, max_episodes=12):
    fandom_package = dict(fandom_package or {})
    fandom_package.setdefault("source_name", "Fandom Episode Guide")
    return format_episode_story_fallback(fandom_package, max_episodes=max_episodes)


def is_fallback_story_summary(text, work_title=""):
    return bool(text and text.strip() == fallback_story_summary_message(work_title).strip())


def contains_incomplete_chapter_warning(text):
    if not text:
        return False
    normalized = normalize_youtube_match_text(text)
    warning_patterns = [
        "系統警示影片內容章節不完整",
        "影片內容章節不完整",
    ]
    return any(normalize_youtube_match_text(pattern) in normalized for pattern in warning_patterns)


def clean_story_summary_text(text):
    if not text:
        return text

    text = text.strip()
    text = re.sub(r"```[a-zA-Z]*", "", text)
    text = text.replace("```", "")
    first_source_index = text.find("參考資料來源：")
    second_source_index = text.find("參考資料來源：", first_source_index + 1)
    if first_source_index >= 0 and second_source_index >= 0:
        text = text[:second_source_index].strip()
    return reduce_unnecessary_quote_marks(text.strip())


def normalize_story_summary_terms(text, work_title=""):
    if not text:
        return text

    work_key = normalize_for_match(work_title or "")
    normalized = text

    if "排球少年" in str(work_title or "") or "haikyu" in work_key:
        haikyuu_replacements = {
            "全國高中綜合體育大會預賽預賽": "全國高中綜合體育大會預賽",
            "IH 預賽預賽": "IH 預賽",
            "全國高中聯賽": "IH 預賽",
            "全國高中排球聯賽": "IH 預賽",
            "三年級生隊伍": "對手隊伍",
            "包含大地、月島螢和山口忠的三年級生隊伍": "由大地、月島螢和山口忠組成的對手隊伍",
            "包含大地、月島螢與山口忠的三年級生隊伍": "由大地、月島螢與山口忠組成的對手隊伍",
            "前往東京參加音駒訓練營": "前往東京參加由音駒等隊伍共同參與的合宿",
            "烏野回到關東進行新技能的強化練習": "烏野回到宮城後繼續強化新技能",
            "烏野在預賽中迎戰約戰已久的條善寺高中": "烏野在預賽中迎戰打法自由奔放的條善寺高中",
            "在預賽中迎戰約戰已久的條善寺高中": "在預賽中迎戰打法自由奔放的條善寺高中",
            "青葉城西雖有身高出眾的新舉球員黃金川，但其缺乏經驗，最終青葉城西靠著王牌的強勁扣球獲勝": "伊達工業雖有身高出眾的新舉球員黃金川，但他經驗不足，最終仍由青葉城西憑藉整體實力與王牌岩泉的攻擊取勝",
        }
        for old, new in haikyuu_replacements.items():
            normalized = normalized.replace(old, new)

    if "86" not in work_key and "不存在的戰區" not in str(work_title or ""):
        return normalized

    replacements = {
        "阿爾巴人": "白系種",
        "阿爾巴族": "白系種",
        "阿爾巴": "白系種",
        "白髮貴族": "白系種",
        "高貴人種": "白系種",
        "豬羅": "豬玀",
        "先鋒部隊": "先鋒戰隊",
    }
    for old, new in replacements.items():
        normalized = normalized.replace(old, new)
    return normalized


def is_low_quality_story_summary(text):
    """
    擋掉看起來像影片開場梗、影評、推測或硬湊出的劇情精華。
    這不是取代 Gemini 判斷，而是避免把明顯不適合的文字送給使用者。
    """
    if not text:
        return True

    normalized = normalize_youtube_match_text(text)

    def contains_ordered(parts):
        position = 0
        for part in parts:
            part_norm = normalize_youtube_match_text(part)
            if not part_norm:
                return False
            found_at = normalized.find(part_norm, position)
            if found_at < 0:
                return False
            position = found_at + len(part_norm)
        return True

    bad_sequences = [
        ["據傳", "喜歡", "還沒看過"],
        ["世上的人可分為兩種"],
        ["如果你", "喜歡", "訂閱"],
        ["記得", "按讚"],
        ["歡迎", "留言"],
        ["這部作品", "值得", "推薦"],
        ["以下", "將", "介紹"],
    ]
    for sequence in bad_sequences:
        if contains_ordered(sequence):
            return True

    bad_keywords = [
        "按讚", "訂閱", "小鈴鐺", "留言區", "粉絲團",
        "影片開頭", "up主", "youtuber", "觀看這部影片",
    ]
    if any(
        normalize_youtube_match_text(keyword)
        and normalize_youtube_match_text(keyword) in normalized
        for keyword in bad_keywords
    ):
        return True

    if "完整劇情精華" in text and len(text.split("完整劇情精華", 1)[-1].strip()) < 220:
        return True

    return False


def generate_story_summary_from_part_group(work_title, part_group):
    """
    使用完整的分段影片組產生完整劇情精華。
    例如：上+下、上+中+下、前篇+後篇、Part 1+Part 2。
    """
    if not part_group:
        return fallback_story_summary_message(work_title)

    part_results = []

    for i, video in enumerate(part_group, 1):
        part_info = video.get("part_info") or {}
        label = part_info.get("label") or f"第 {i} 段"

        summary = generate_part_summary_from_youtube_by_gemini(
            work_title=work_title,
            youtube_url=video.get("url", ""),
            video_title=video.get("title", ""),
            part_label=label
        )

        if not summary:
            return fallback_story_summary_message(work_title)

        part_results.append({
            "video": video,
            "label": label,
            "summary": summary
        })

    return merge_part_summaries_by_gemini(work_title, part_results)


def generate_second_message_story(selected_option, first_intro):
    """
    第二則訊息：
    1. 先確認使用者選的是整部作品還是特定季數。
    2. 如果作品只有一季，就不要硬設定成第1季，避免 YouTube 搜尋與判斷過度嚴格。
    3. 搜尋 YouTube 候選影片。
    4. 優先選「完整、且長度可處理」的影片。
    5. 如果有完整分段影片組，會分段整理後合併。
    """
    deadline = time.monotonic() + STORY_SUMMARY_TIMEOUT_SECONDS
    work_title = selected_option.get("display_title", "這部作品")
    representative = selected_option.get("representative") or {}
    work_type = get_effective_work_type(representative) or selected_option.get("type") or ""
    is_movie = work_type == "電影" or representative.get("source") == "TMDB Movie"
    cache_payload = {
        "work_title": work_title,
        "work_type": work_type,
        "season_number": selected_option.get("season_number"),
        "known_total_seasons": selected_option.get("known_total_seasons"),
        "episode_count": selected_option.get("episode_count"),
        "representative": {
            "source": representative.get("source"),
            "title": representative.get("title"),
            "original_title": representative.get("original_title"),
            "type": representative.get("type"),
            "date": representative.get("date"),
            "tmdb_id": representative.get("tmdb_id"),
            "anilist_id": representative.get("anilist_id"),
            "mal_id": representative.get("mal_id"),
        },
        "related_sources": [
            {
                "source": item.get("source"),
                "title": item.get("title"),
                "original_title": item.get("original_title"),
                "type": item.get("type"),
                "date": item.get("date"),
                "tmdb_id": item.get("tmdb_id"),
                "anilist_id": item.get("anilist_id"),
                "mal_id": item.get("mal_id"),
            }
            for item in (selected_option.get("related_sources") or [])
        ],
        "first_intro": first_intro,
    }
    manual_season = get_manual_cache_season(selected_option)
    manual_story = answer_cache.get_manual_answer("story_summary", work_title, season_number=manual_season)
    if manual_story:
        print("已從本機資料庫讀取手動輸入的第二則劇情精華。")
        return manual_story

    cached_story = answer_cache.get_cached_answer("story_summary", cache_payload)
    if cached_story:
        if is_no_complete_story_info(cached_story):
            return fallback_story_summary_message(work_title)
        print("已從本機資料庫讀取第二則劇情精華。")
        return cached_story

    def remember_story_and_return(story_text):
        remember_cache_candidate("story_summary", cache_payload, story_text)
        return story_text

    def timeout_fallback():
        return remember_story_and_return(fallback_story_summary_message(work_title))

    if is_movie:
        total_seasons = None
        total_episodes = None
    else:
        total_seasons = get_total_season_count_from_option(selected_option)
        total_episodes = get_episode_count_from_option(selected_option)

    explicit_selected_season = selected_option.get("season_number")
    parsed_season = parse_season_number_from_title(work_title)

    # 只有一季的作品，不能硬判成「第1季」；
    # 否則 YouTube 上沒有寫「第一季」的完整解說會被誤判成 uncertain。
    if total_seasons == 1:
        selected_season = None
    elif explicit_selected_season:
        selected_season = explicit_selected_season
    elif parsed_season:
        selected_season = parsed_season
    else:
        selected_season = None

    work_aliases = build_youtube_work_aliases(selected_option, work_title)
    if is_story_summary_deadline_exceeded(deadline):
        return timeout_fallback()
    videos = search_youtube_explanation_videos(
        work_title,
        limit=20,
        work_aliases=work_aliases,
        selected_option=selected_option,
    )

    if not videos:
        return remember_story_and_return(generate_story_summary_from_database_sources(selected_option, [], deadline=deadline))

    if is_story_summary_deadline_exceeded(deadline):
        return timeout_fallback()
    analyzed_videos = analyze_youtube_candidates(
        videos,
        total_episodes=total_episodes,
        selected_season=selected_season,
        total_seasons=total_seasons
    )

    for video in analyzed_videos:
        score_youtube_candidate(video, work_aliases=work_aliases)

    analyzed_videos = sorted(
        analyzed_videos,
        key=lambda video: video.get("candidate_score", -999),
        reverse=True
    )

    candidate_videos = get_ranked_usable_youtube_candidates(analyzed_videos, work_aliases=work_aliases)
    selected_video = candidate_videos[0] if candidate_videos else None

    if not selected_video:
        return remember_story_and_return(generate_story_summary_from_database_sources(selected_option, analyzed_videos, deadline=deadline))

    generation_candidates = []
    if candidate_videos:
        generation_candidates.append(candidate_videos[0])
        first_url = candidate_videos[0].get("url")
        shorter_candidates = [
            video for video in candidate_videos[1:]
            if video.get("url") != first_url and 35 * 60 <= (video.get("duration_seconds") or 0) < 60 * 60
        ]
        other_candidates = [
            video for video in candidate_videos[1:]
            if video.get("url") != first_url and video not in shorter_candidates
        ]
        generation_candidates.extend(shorter_candidates)
        generation_candidates.extend(other_candidates)

    max_generation_attempts = min(3, len(generation_candidates))
    for attempt_index, selected_video in enumerate(generation_candidates[:max_generation_attempts], 1):
        if is_story_summary_deadline_exceeded(deadline):
            return timeout_fallback()
        story_summary = generate_story_summary_from_youtube_by_gemini(
            work_title=work_title,
            youtube_url=selected_video.get("url", ""),
            video_title=selected_video.get("title", ""),
            first_intro=first_intro,
            duration_seconds=selected_video.get("duration_seconds"),
        )

        if story_summary and not is_fallback_story_summary(story_summary, work_title):
            return remember_story_and_return(story_summary)

    if is_story_summary_deadline_exceeded(deadline):
        return timeout_fallback()
    return remember_story_and_return(generate_story_summary_from_database_sources(selected_option, analyzed_videos, deadline=deadline))

def chinese_number(n):
    mapping = {
        1: "一", 2: "二", 3: "三", 4: "四", 5: "五",
        6: "六", 7: "七", 8: "八", 9: "九", 10: "十",
    }
    if n in mapping:
        return mapping[n]
    if 11 <= n <= 19:
        return "十" + mapping.get(n - 10, "")
    if 20 <= n <= 99:
        tens = n // 10
        ones = n % 10
        return mapping.get(tens, str(tens)) + "十" + (mapping.get(ones, "") if ones else "")
    return str(n)


def get_tmdb_tv_seasons(tmdb_id):
    if not tmdb_id:
        return []
    try:
        url = f"{TMDB_BASE_URL}/tv/{tmdb_id}"
        params = {"api_key": TMDB_API_KEY, "language": "zh-TW"}
        response = requests.get(url, params=params, headers=TMDB_HEADERS, timeout=10)
        response.raise_for_status()
        data = response.json()
        seasons = []
        for season in data.get("seasons", []) or []:
            season_number = season.get("season_number")
            episode_count = season.get("episode_count")
            # season 0 通常是 Specials，先不當主要季數列出。
            if not season_number or season_number <= 0:
                continue
            if not episode_count:
                continue
            seasons.append({
                "season_number": int(season_number),
                "episode_count": int(episode_count),
                "air_date": season.get("air_date") or "未知日期",
                "name": season.get("name") or f"第{chinese_number(int(season_number))}季",
                "overview": clean_text(season.get("overview") or ""),
            })
        return sorted(seasons, key=lambda x: x["season_number"])
    except Exception as e:
        if DEBUG:
            print(f"取得 TMDB 分季資料失敗：{e}")
        return []


def expand_tv_option_to_seasons(option):
    representative = option.get("representative") or {}
    related_sources = option.get("related_sources", []) or []
    candidates = [representative] + related_sources
    tmdb_tv_item = None
    for item in candidates:
        if item and item.get("source") == "TMDB TV" and item.get("tmdb_id"):
            tmdb_tv_item = item
            break
    if not tmdb_tv_item:
        return []

    seasons = get_tmdb_tv_seasons(tmdb_tv_item.get("tmdb_id"))
    if len(seasons) <= 1:
        return []

    base_title = option.get("display_title") or tmdb_tv_item.get("title") or "未知作品"
    expanded = []
    for season in seasons:
        season_no = season["season_number"]
        rep = dict(tmdb_tv_item)
        rep["season_number"] = season_no
        rep["episode_count"] = season.get("episode_count")
        rep["date"] = season.get("air_date") or tmdb_tv_item.get("date")
        # 第一則之後會以 Wikipedia 為主，這裡 overview 只作備援。
        if season.get("overview") and season.get("overview") != "目前沒有簡介":
            rep["overview"] = season.get("overview")
        related = []
        for item in related_sources:
            item_copy = dict(item)
            item_copy["season_number"] = season_no
            item_copy["episode_count"] = season.get("episode_count")
            related.append(item_copy)
        expanded.append({
            "display_title": f"{base_title} 第{chinese_number(season_no)}季",
            "type": option.get("type") or "影集",
            "related_sources": related or [rep],
            "representative": rep,
            "season_number": season_no,
            "episode_count": season.get("episode_count"),
        })
    return expanded


def get_tmdb_movie_collection_parts(tmdb_id):
    if not tmdb_id:
        return []
    try:
        detail_url = f"{TMDB_BASE_URL}/movie/{tmdb_id}"
        params = {"api_key": TMDB_API_KEY, "language": "zh-TW"}
        response = requests.get(detail_url, params=params, headers=TMDB_HEADERS, timeout=10)
        response.raise_for_status()
        detail = response.json()
        collection = detail.get("belongs_to_collection") or {}
        collection_id = collection.get("id")
        if not collection_id:
            return []

        collection_url = f"{TMDB_BASE_URL}/collection/{collection_id}"
        response = requests.get(collection_url, params=params, headers=TMDB_HEADERS, timeout=10)
        response.raise_for_status()
        data = response.json()
        parts = data.get("parts", []) or []
        parts = sorted(parts, key=lambda x: x.get("release_date") or "9999-99-99")
        normalized = []
        for part in parts:
            if is_stage_or_live_movie_item(part):
                continue
            item = normalize_movie(part)
            if is_future_release_item(item) or is_tba_or_undated_item(item):
                continue
            if item.get("title") and item.get("title") != "未知標題":
                normalized.append(item)
        return normalized
    except Exception as e:
        if DEBUG:
            print(f"取得 TMDB 電影系列資料失敗：{e}")
        return []


def expand_movie_option_to_collection(option):
    representative = option.get("representative") or {}
    related_sources = option.get("related_sources", []) or []
    candidates = [representative] + related_sources
    tmdb_movie_item = None
    for item in candidates:
        if item and item.get("source") == "TMDB Movie" and item.get("tmdb_id"):
            tmdb_movie_item = item
            break
    if not tmdb_movie_item:
        return []

    parts = get_tmdb_movie_collection_parts(tmdb_movie_item.get("tmdb_id"))
    if len(parts) <= 1:
        return []

    expanded = []
    for part in parts:
        display_title = part.get("title") or part.get("original_title") or "未知作品"
        expanded.append({
            "display_title": translate_title_to_traditional_chinese(display_title),
            "type": "電影",
            "related_sources": [part],
            "representative": part,
        })
    return expanded


def is_movie_collection_entry(option):
    representative = option.get("representative") or {}
    if representative.get("type") != "電影" and option.get("type") != "電影":
        return False

    titles = [option.get("display_title", "")]
    titles.extend(get_item_match_texts(representative))
    for item in option.get("related_sources", []) or []:
        titles.extend(get_item_match_texts(item))

    collection_markers = ["系列", "collection", "movie collection"]
    for title in titles:
        title_norm = normalize_for_match(title)
        if any(normalize_for_match(marker) in title_norm for marker in collection_markers):
            return True

    return False


def expand_display_options_with_seasons_and_collections(display_options, max_options=10):
    """
    一開始選作品時就拆開：
    - 影集 / 多季動漫：拆成第一季、第二季……
    - 電影系列：補充拆成第 1 部、第 2 部……（以 TMDB collection 為準）
    如果選項本身是「系列」入口，改列系列中的單部電影，不再讓使用者選系列入口。
    """
    expanded_options = []

    for option in display_options or []:
        tv_seasons = expand_tv_option_to_seasons(option)
        if tv_seasons:
            expanded_options.extend(tv_seasons)
        else:
            movie_parts = expand_movie_option_to_collection(option)
            if movie_parts and is_movie_collection_entry(option):
                expanded_options.extend(movie_parts)
            elif is_movie_collection_entry(option):
                continue
            else:
                expanded_options.append(option)
                if movie_parts:
                    expanded_options.extend(movie_parts)

    # 避免同名重複
    final_options = []
    seen = set()
    for option in expanded_options:
        if is_tba_or_undated_option(option):
            continue
        key = normalize_for_match(option.get("display_title", ""))
        if not key or key in seen:
            continue
        seen.add(key)
        final_options.append(option)
        if len(final_options) >= max_options:
            break

    return final_options


def get_menu_season_base_key(title):
    title = normalize_common_title_text(title or "")
    title = re.sub(r"\s*[（(](?:上半|下半|後半|前半|part\s*\d+|第\s*\d+\s*[季期]|第[一二三四五六七八九十]+\s*[季期])[^）)]*[）)]", "", title, flags=re.I)
    title = re.sub(r"\s*(?:第\s*\d+\s*[季期]|第[一二三四五六七八九十]+\s*[季期]|第一季|第二季|第三季|第四季|第五季|第六季|第七季|第八季|第九季|第十季|第一期|第二期|第三期|第四期|第五期|第六期|第七期|第八期|第九期|第十期)\s*", " ", title)
    title = re.sub(r"\s*(?:上半|下半|後半|前半|part\s*\d+|cour\s*\d+)\s*", " ", title, flags=re.I)
    title = re.sub(r"\s+", " ", title)
    return normalize_for_match(title)


def infer_menu_season_metadata(display_options):
    """
    選單已經看得到同作品多季時，把總季數和第一季資訊寫回選項。
    這能避免後續 YouTube 搜尋只相信某個 TMDB 合併條目而誤判成單季作品。
    """
    if not display_options:
        return display_options

    groups = {}
    for option in display_options:
        representative = option.get("representative") or {}
        work_type = option.get("type") or representative.get("type") or ""
        if work_type != "動漫":
            continue

        title = option.get("display_title", "")
        season_number = option.get("season_number") or parse_season_number_from_title(title)
        base_key = get_menu_season_base_key(title)
        if not base_key:
            continue

        groups.setdefault(base_key, []).append((option, season_number))

    for entries in groups.values():
        season_numbers = [season for _, season in entries if season]
        if not season_numbers or max(season_numbers) <= 1:
            continue

        total_seasons = max(season_numbers)
        for option, season_number in entries:
            option["known_total_seasons"] = total_seasons
            if not season_number:
                season_number = 1
                option["season_number"] = season_number
            else:
                option["season_number"] = season_number

            representative = option.get("representative") or {}
            if representative:
                representative["known_total_seasons"] = total_seasons
                representative["season_number"] = season_number
            for item in option.get("related_sources", []) or []:
                item["known_total_seasons"] = total_seasons
                item["season_number"] = season_number

    return display_options


def search_wikipedia_page(title):
    """搜尋中文維基百科條目，回傳最可能的條目標題。"""
    if not title:
        return None
    try:
        url = "https://zh.wikipedia.org/w/api.php"
        params = {
            "action": "query",
            "format": "json",
            "list": "search",
            "srsearch": title,
            "srlimit": 5,
            "utf8": 1,
        }
        response = requests.get(url, params=params, headers=HEADERS, timeout=10)
        response.raise_for_status()
        data = response.json()
        results = data.get("query", {}).get("search", []) or []
        if not results:
            return None

        title_norm = normalize_for_match(title)
        best = None
        best_score = -1
        for item in results:
            wiki_title = item.get("title", "")
            wiki_norm = normalize_for_match(wiki_title)
            score = similarity(title, wiki_title)
            if title_norm and title_norm in wiki_norm:
                score += 0.4
            if wiki_norm and wiki_norm in title_norm:
                score += 0.2
            if score > best_score:
                best_score = score
                best = wiki_title
        return best or results[0].get("title")
    except Exception as e:
        if DEBUG:
            print(f"搜尋 Wikipedia 失敗：{e}")
        return None


def fetch_wikipedia_extract(page_title):
    """抓中文維基百科條目純文字。"""
    if not page_title:
        return ""
    try:
        url = "https://zh.wikipedia.org/w/api.php"
        params = {
            "action": "query",
            "format": "json",
            "prop": "extracts",
            "explaintext": 1,
            "redirects": 1,
            "titles": page_title,
            "utf8": 1,
        }
        response = requests.get(url, params=params, headers=HEADERS, timeout=15)
        response.raise_for_status()
        data = response.json()
        pages = data.get("query", {}).get("pages", {}) or {}
        for page in pages.values():
            extract = page.get("extract") or ""
            if extract:
                return extract
        return ""
    except Exception as e:
        if DEBUG:
            print(f"抓取 Wikipedia 內容失敗：{e}")
        return ""



def clean_wikipedia_alias_title(title):
    """
    清理從 Wikipedia 條目標題或第一段外文名抓到的作品名稱。
    這裡只處理「明確是片名」的文字，不再抓跨語言頁面或內文連結。
    """
    if not title:
        return ""

    title = html.unescape(str(title)).strip()
    title = re.sub(r"\[[^\]]+\]", "", title)
    title = re.sub(r"\s+", " ", title)
    title = title.strip(' "\'“”‘’《》「」『』')

    # 移除常見消歧義括號，例如 If Wishes Could Kill (TV series) -> If Wishes Could Kill。
    title = re.sub(
        r"\s*[（(](?:電視劇|电视剧|電影|电影|動畫|动画|漫畫|漫画|影集|劇集|劇|TV series|film|anime|manga|web series|drama)[）)]\s*$",
        "",
        title,
        flags=re.I,
    ).strip()

    return title


def add_keyword_once(keywords, value):
    """依 normalize 結果去重複，避免同一個片名因空白或標點重複出現。"""
    value = clean_wikipedia_alias_title(value)
    if not value:
        return

    # 太長的句子通常不是片名，避免把劇情句子或宣傳句拿去搜尋。
    if len(value) > 60:
        return

    # 明顯不是片名的片段不要加入。
    bad_fragments = ["http", "www.", "官方", "Facebook", "Instagram", "Discord"]
    if any(fragment.lower() in value.lower() for fragment in bad_fragments):
        return

    key = normalize_for_match(value)
    if not key:
        return

    existing_keys = {normalize_for_match(k) for k in keywords}
    if key not in existing_keys:
        keywords.append(value)


def resolve_user_input_by_gemini(user_input, max_keywords=6):
    """
    用 Gemini 把使用者的短稱、口語名稱或錯字轉成可搜尋的作品名稱。
    失敗時回傳空清單，讓流程自動回到規則搜尋。
    """
    if not user_input:
        return []

    cache_key = normalize_for_match(user_input)
    if cache_key in GEMINI_INPUT_RESOLVE_CACHE:
        return GEMINI_INPUT_RESOLVE_CACHE[cache_key][:max_keywords]

    if genai is None or not gemini_client:
        return []

    prompt = f"""
你是台灣使用者的影劇、動畫、漫畫作品搜尋意圖解析器。
請判斷使用者輸入最可能指的是哪一部作品，並輸出可拿去搜尋資料庫的作品名稱。

使用者輸入：{user_input}

規則：
1. 只輸出 JSON 陣列，不要解釋。
2. 陣列內容是字串，依搜尋優先順序排列。
3. 優先放台灣常用繁體中文作品名，其次放英文名、羅馬字、日文原名或常見別名。
4. 如果輸入像「咒術」這種簡稱，請補成完整作品名。
5. 如果輸入像「86」這種極短名稱，請判斷它最可能指的作品，不要輸出無關作品。
6. 如果不確定，至少保留使用者原始輸入。

範例：
輸入：咒術
輸出：["咒術迴戰", "Jujutsu Kaisen", "呪術廻戦"]

輸入：86
輸出：["86－不存在的戰區", "86 Eighty-Six", "86－エイティシックス－"]
"""

    try:
        response = generate_gemini_content_with_retry(
            model="gemini-2.5-flash",
            contents=prompt,
            purpose="Gemini 判斷使用者輸入作品",
            max_retries=1,
        )
        resolved = extract_json_array(response.text or "") or []
    except Exception as e:
        if DEBUG:
            print(f"Gemini 判斷使用者輸入失敗：{e}")
        return []

    keywords = []
    for value in resolved:
        if isinstance(value, str):
            add_keyword_once(keywords, value)

    GEMINI_INPUT_RESOLVE_CACHE[cache_key] = keywords
    return keywords[:max_keywords]


def get_first_wikipedia_paragraph(wiki_text):
    """只取 Wikipedia 條目第一段，避免抓到導演作品、演員作品、參考資料或其他內文連結。"""
    if not wiki_text:
        return ""

    text = wiki_text.strip()
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs:
        return ""

    return paragraphs[0]


def extract_aliases_from_wikipedia_first_paragraph(page_title, first_paragraph):
    """
    從中文維基百科第一段抓片名別名。

    只允許兩種來源：
    1. 條目開頭的《作品名稱》
    2. 第一段括號內明確標示的 韓語 / 英語 / 日語 / 原文名 / 原題

    不再抓整頁連結，也不再抓跨語言標題，避免把 Moving、食人魔、陽光等無關作品拿去搜尋。
    """
    aliases = []
    add_keyword_once(aliases, page_title)

    if not first_paragraph:
        return aliases

    head_text = first_paragraph[:800]

    # 只抓第一段開頭的《作品名》，不要抓第一段後面提到的其他作品。
    opening_title = re.match(r"\s*《([^》]{1,80})》", head_text)
    if opening_title:
        add_keyword_once(aliases, opening_title.group(1))

    # 只抓明確語言標籤後面的名稱。
    label_patterns = [
        r"(?:韓語|韩语)\s*[：:]\s*([^，,；;、）)\n]{1,80})",
        r"(?:英語|英语|英文)\s*[：:]\s*([^，,；;、）)\n]{1,80})",
        r"(?:日語|日语|日文)\s*[：:]\s*([^，,；;、）)\n]{1,80})",
        r"(?:原文名|原名|原題|原题)\s*[：:]\s*([^，,；;、）)\n]{1,80})",
        r"(?:正式譯名|正式译名|常用譯名|常用译名|中國大陸|中国大陆|大陆译名|大陸譯名)\s*[：:]\s*([^，,；;、）)\n]{1,80})",
    ]

    for pattern in label_patterns:
        for match in re.finditer(pattern, head_text):
            add_keyword_once(aliases, match.group(1))

    return aliases


def generate_search_keywords_by_wikipedia(user_input, max_keywords=8, use_gemini=True):
    """
    搜尋作品時專用：優先用中文維基百科確認作品條目，
    只從條目標題與第一段括號內的正式外文名補充關鍵字。
    Gemini 只在 Wikipedia 找不到可用條目時作為備援，避免把泛稱擴成無關作品。
    """
    keywords = []
    add_keyword_once(keywords, user_input)

    alias_key = normalize_for_match(user_input)
    for short_name, aliases in POPULAR_CHINESE_TITLE_ALIASES.items():
        if alias_key == normalize_for_match(short_name):
            for alias in aliases:
                add_keyword_once(keywords, alias)

    wiki_title = search_wikipedia_page(user_input)
    if wiki_title:
        add_keyword_once(keywords, wiki_title)

        wiki_text = fetch_wikipedia_extract(wiki_title)
        first_paragraph = get_first_wikipedia_paragraph(wiki_text)

        for alias in extract_aliases_from_wikipedia_first_paragraph(wiki_title, first_paragraph):
            add_keyword_once(keywords, alias)

        if len(keywords) > 1:
            return keywords[:max_keywords]

    if use_gemini:
        for keyword in resolve_user_input_by_gemini(user_input, max_keywords=6):
            add_keyword_once(keywords, keyword)

    return keywords[:max_keywords]


def is_command_available(command_name):
    return bool(shutil.which(command_name))


def run_quiet_command(command, timeout=600):
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def format_file_size_mb(size_bytes):
    return round((size_bytes or 0) / (1024 * 1024), 1)


def find_downloaded_audio_file(output_dir):
    supported_exts = {".m4a", ".mp3", ".webm", ".mp4", ".mpeg", ".mpga", ".wav"}
    candidates = [
        path for path in Path(output_dir).iterdir()
        if path.is_file() and path.suffix.lower() in supported_exts
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda path: path.stat().st_size)


def download_youtube_audio_file(youtube_url, output_dir):
    global LAST_TRANSCRIPT_FAILURE_REASON
    LAST_TRANSCRIPT_FAILURE_REASON = ""

    if not is_command_available("yt-dlp"):
        return None

    output_template = str(Path(output_dir) / "youtube_audio.%(ext)s")
    small_audio_format = (
        "bestaudio[ext=m4a][filesize<24M]/"
        "bestaudio[ext=webm][filesize<24M]/"
        "bestaudio[filesize<24M]/"
        "bestaudio[ext=m4a][filesize_approx<24M]/"
        "bestaudio[ext=webm][filesize_approx<24M]/"
        "bestaudio[filesize_approx<24M]/"
        "bestaudio[abr<=48]/"
        "bestaudio[abr<=64]/"
        "bestaudio[abr<=96]/"
        "worstaudio"
    )
    command = [
        "yt-dlp",
        "--no-playlist",
        "--quiet",
        "--no-warnings",
        "-f",
        small_audio_format,
        "-o",
        output_template,
        youtube_url,
    ]
    result = run_quiet_command(command, timeout=900)
    if result.returncode != 0:
        message = (result.stderr or result.stdout or "").strip()
        return None

    audio_file = find_downloaded_audio_file(output_dir)
    if not audio_file:
        return None

    audio_size = audio_file.stat().st_size
    if audio_size > MAX_GEMINI_AUDIO_FILE_BYTES:
        LAST_TRANSCRIPT_FAILURE_REASON = "audio_too_large"
        return None

    return audio_file


def build_transcript_name_hint_instruction():
    if not TRANSCRIPT_NAME_HINTS:
        return ""
    hints = "、".join(TRANSCRIPT_NAME_HINTS)
    return (
        f"本次作品可能出現的英文角色名或專有名詞提示：{hints}。\n"
        "如果音訊中出現與上述提示相近的發音，請優先使用提示中的英文拼法，"
        "不要改寫成中文近音字。"
    )


def build_homophone_term_hint_text():
    if not HOMOPHONE_TERM_HINTS:
        return "無"
    return "\n".join(f"- {hint}" for hint in HOMOPHONE_TERM_HINTS)


def build_name_correction_rule_text():
    if not TRANSCRIPT_NAME_HINTS:
        return "本次沒有額外英文人名提示；不要把中文角色名硬改成英文名。"

    hints = "、".join(TRANSCRIPT_NAME_HINTS)
    lines = [
        f"本次英文角色名或專有名詞提示：{hints}。",
        "只有在語境明確是上述英文名時，才可修正近音中文字；不要把其他作品的人名硬改成提示名。",
    ]
    if "JAY" in TRANSCRIPT_NAME_HINTS:
        lines.append("若看到「追」「這」「傑」等字在語境中其實是英文名 JAY，才可改成 JAY。")
    return "\n".join(lines)


def build_genre_focus_instruction(work_title):
    title_norm = normalize_youtube_match_text(work_title or "")
    if "86" in str(work_title or "") or "不存在的戰區" in str(work_title or "") or "不存在的战区" in str(work_title or ""):
        return """
本作品類型提示：
這部作品不是詐局或鬥智片，請不要套用 Con/Heist 口吻。請以「戰爭制度、身份壓迫、戰場犧牲、亡靈真相、指揮官與前線士兵的距離」作為主軸。重點不是浪漫，也不是單純事件羅列，而是共和國謊言如何造成86的犧牲、蕾娜如何被現實擊碎又重新選擇、辛耶如何背負亡者名字走向終點。
"""
    if any(keyword in title_norm for keyword in ["詐欺", "詐騙", "欺詐", "骗局", "騙局"]):
        return """
本作品類型提示：
這部作品偏詐局與鬥智，請強化計謀設計、心理操控、技術配合、反派破綻與最後反殺的邏輯鏈。
"""
    return """
本作品類型提示：
請先依逐字稿判斷作品核心類型，再選擇合適的說書重心。戰爭悲劇要強化制度壓迫與犧牲；懸疑復仇要強化真相揭露與反轉；詐局鬥智要強化計謀與局中局；愛情劇才強化關係轉變。
"""


def parse_homophone_term_hints():
    pairs = []
    for item in HOMOPHONE_TERM_HINTS:
        if "=>" not in item:
            continue
        wrong, correct = item.split("=>", 1)
        wrong = wrong.strip()
        correct = correct.strip()
        if wrong and correct:
            pairs.append((wrong, correct))
    return pairs


def detect_homophone_term_issues(text):
    if not text:
        return []

    issues = []
    for wrong, correct in parse_homophone_term_hints():
        if wrong in text:
            issues.append(f"疑似同音錯詞「{wrong}」，若語境合理請改為「{correct}」")

    if "JAY" in TRANSCRIPT_NAME_HINTS:
        for wrong in ["追", "這", "傑"]:
            if wrong in text:
                issues.append(f"疑似英文名 JAY 被誤寫成「{wrong}」，若語境是角色名請改為 JAY")

    seen = set()
    unique_issues = []
    for issue in issues:
        if issue not in seen:
            seen.add(issue)
            unique_issues.append(issue)
    return unique_issues


def get_gemini_file_state_name(file_obj):
    state = getattr(file_obj, "state", None)
    if state is None:
        return ""
    return str(getattr(state, "name", state) or "").upper()


def wait_for_gemini_file_active(uploaded_file, max_wait_seconds=120, poll_seconds=3):
    if uploaded_file is None or not getattr(uploaded_file, "name", None):
        return uploaded_file

    waited = 0
    current_file = uploaded_file
    state_name = get_gemini_file_state_name(current_file)

    if state_name == "ACTIVE" or not state_name:
        return current_file

    while waited < max_wait_seconds:
        if state_name == "ACTIVE":
            return current_file
        if state_name in {"FAILED", "ERROR"}:
            raise RuntimeError(f"Gemini 音訊檔處理失敗，檔案狀態：{state_name}")

        time.sleep(poll_seconds)
        waited += poll_seconds
        current_file = gemini_client.files.get(name=current_file.name)
        state_name = get_gemini_file_state_name(current_file)

    raise TimeoutError(f"Gemini 音訊檔處理超過 {max_wait_seconds} 秒仍未完成，檔案狀態：{state_name or '未知'}")


def transcribe_audio_file_with_gemini(audio_path, duration_seconds=None):
    if genai is None or not gemini_client:
        return ""

    name_hint_text = build_transcript_name_hint_instruction()
    prompt = f"""
請處理這個 YouTube 解說影片的純音訊，產生完整逐字稿。

影片長度：約 {format_seconds_to_duration(duration_seconds)}

{name_hint_text}

轉錄規則：
1. 請盡量忠實保留所有講話內容與講述順序。
2. 請輸出為台灣繁體中文；如果原音是外語，請逐句翻譯成自然的台灣繁體中文。
3. 人名、角色名、組織名、公司名、地名、片名、專有名詞如果在音訊中是英文，請保留英文原名，不要翻成中文、不要音譯成中文，也不要把英文名字聽寫成近音中文字。
4. 如果不確定某個名字的拼法，請優先保留你聽到的英文形式，或用最可能的英文拼法；不要硬改成中文名字。只有在上方「英文角色名或專有名詞提示」明確列出某個英文名時，才可依提示修正近音中文字；不要把其他作品的中文角色名誤改成英文名。
5. 不要摘要、不要改寫成文章、不要加入音訊裡沒有說的內容。
6. 請移除訂閱、按讚、留言、頻道宣傳等和劇情無關的固定口播。
7. 可用短段落分隔，方便後續分流；不需要 Markdown 表格。
"""
    uploaded_file = None
    try:
        uploaded_file = gemini_client.files.upload(file=str(audio_path))
        uploaded_file = wait_for_gemini_file_active(uploaded_file)
        response = generate_gemini_content_with_retry(
            model="gemini-2.5-flash",
            contents=[uploaded_file, prompt],
            purpose="Gemini 轉錄 YouTube 純音訊",
            max_retries=2,
        )
        return (response.text or "").strip()
    except Exception as e:
        print(f"Gemini 音訊轉錄失敗，將改試下一支候選影片：{e}")
        return ""
    finally:
        if uploaded_file is not None and getattr(uploaded_file, "name", None):
            try:
                gemini_client.files.delete(name=uploaded_file.name)
            except Exception:
                pass


def transcribe_youtube_audio_with_gemini(youtube_url, duration_seconds=None):
    if not USE_YOUTUBE_AUDIO_TRANSCRIPT:
        return ""

    with tempfile.TemporaryDirectory(prefix="youtube_audio_") as tmpdir:
        audio_file = download_youtube_audio_file(youtube_url, tmpdir)
        if not audio_file:
            return ""

        return transcribe_audio_file_with_gemini(audio_file, duration_seconds=duration_seconds)


def split_text_evenly(text, chunk_count):
    text = (text or "").strip()
    if chunk_count <= 1 or len(text) <= chunk_count:
        return [text] if text else []

    chunk_size = math.ceil(len(text) / chunk_count)
    chunks = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        if end < len(text):
            newline_pos = text.rfind("\n", start, end)
            punctuation_pos = max(
                text.rfind("。", start, end),
                text.rfind("！", start, end),
                text.rfind("？", start, end),
            )
            split_at = max(newline_pos, punctuation_pos)
            if split_at > start + chunk_size * 0.55:
                end = split_at + 1
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start = end

    if len(chunks) <= chunk_count:
        return chunks
    head = chunks[:chunk_count - 1]
    tail = "\n".join(chunks[chunk_count - 1:]).strip()
    if tail:
        head.append(tail)
    return head


def build_transcript_story_prompt(work_title, youtube_url, video_title, transcript, duration_seconds=None):
    transcript_chunks = split_text_evenly(transcript, 3)
    chunk_blocks = "\n\n".join(
        f"【逐字稿分流 {index}/3】\n{chunk}"
        for index, chunk in enumerate(transcript_chunks, 1)
    )
    style_instruction = build_story_summary_style_instruction(work_title)
    name_hint_text = build_transcript_name_hint_instruction()
    genre_focus_instruction = build_genre_focus_instruction(work_title)

    return f"""
你現在是一位頂級的「電影解說頻道主編」與「影視劇評家」。

下面是 YouTube 解說影片的完整文字檔（逐字稿），已依文字長度等比例分成最多 3 份。請幫我將這些龐雜的文本，重新淬鍊成一份結構清晰、充滿張力、畫面感十足且直擊靈魂的第二則訊息：「劇情精華解析」。

作品名稱：{work_title}
YouTube 影片標題：{video_title}
YouTube 影片連結：{youtube_url}
影片長度：{format_seconds_to_duration(duration_seconds)}

{name_hint_text}

逐字稿：
{chunk_blocks}

{genre_focus_instruction}

第一次生成就必須遵守的寫作品質硬規則：
1. 不准流水帳。不要把逐字稿照順序壓縮成「先發生 A、接著發生 B、然後發生 C」。每一段都必須改寫成因果推進：上一個事件造成什麼選擇、代價、誤解、犧牲或反轉，下一個事件又如何被迫發生。
2. 第六段不准變成劇情垃圾桶。第六段只能集中處理最核心的決戰、最大真相、終極反轉與情感收束；後日談、旅行插曲、支線片段、新遭遇、彩蛋與補充設定，如果不是主線收束必要資訊，只能一句話帶過或省略。
3. 不准寫成資料整理報告。語氣要像影劇說書，有畫面、有張力、有鉤子，但所有畫面感都必須服務劇情因果，不准寫空泛感想。
4. 不准平均塞資料。請先判斷主線、支線和雜訊：主線詳寫，支線一句話，雜訊刪掉。
5. 不准套錯作品類型。請依作品類型決定重心：戰爭悲劇寫制度壓迫、戰場犧牲與真相；詐局鬥智寫設局、破綻與反殺；懸疑復仇寫線索、真兇與代價；愛情劇才把關係變化放到最前面。
6. 請站在「第一次了解這部作品、但很感興趣」的讀者角度寫。第一段必須自然交代主角、主要親屬/搭檔、案件起點與核心懸念，讓讀者不看人物表也能跟上。
7. 身世、真兇、養父子、親兄弟、舊案關係等反轉出現時，必須用清楚白話的句子說明「誰其實是誰、誰和誰有血緣或養育關係、誰在利用誰」，不要只堆疊名字與情緒詞。
8. 地名、人名、集團名與角色稱謂必須前後一致；如果逐字稿中疑似出現同音或近音誤聽，請依上下文選擇最合理且一致的寫法。
9. 不要濫用括號、引號或書名號。只有作品名稱、特殊代號、首次出現且真的需要強調的專有名詞可以使用；一般名詞、角色身分、組織名、武器名與地名請直接寫，不要每個詞都加「」或《》。

在重新撰寫時，請將影片的所有雜訊、核心看點、主支線邏輯全部揉合在一起，並嚴格執行以下最終輸出格式要求：

1. 嚴格的篇幅與無標題結構（黃金段落字數比例限制）：
最終輸出的「完整劇情精華」必須嚴格拆分為六個大段落，每個段落請用純文字和空行區隔。全文總字數必須控制在 2360 字到 2630 字之間。字數以中文字、英文字母、數字計算；空格、換行、標點不計入。請依照 17%、16%、16%、16%、16%、19% 的比例分配六段篇幅，讓前中後段資訊更平均、結尾仍保有收束重量：
* 第一段：約佔全文 17%，必須維持在 400 至 450 字之間。
* 第二段：約佔全文 16%，必須維持在 375 至 425 字之間。
* 第三段：約佔全文 16%，必須維持在 375 至 425 字之間。
* 第四段：約佔全文 16%，必須維持在 375 至 425 字之間。
* 第五段：約佔全文 16%，必須維持在 375 至 425 字之間。
* 第六段（大結局與終極反轉）：約佔全文 19%，必須維持在 445 至 500 字之間。請將大魔王的揭曉、劇情的終極反轉、角色的內心掙扎與情感救贖細緻鋪陳，給予故事有力但不過度膨脹的收尾。
如果劇情素材不足，請只延展逐字稿已明確提到的情緒、關係壓力、眼神對峙與環境氛圍，不得新增人物、事件、設定、動機或結局。

2. 絕對不要出現任何標題與粗體字：
請注意，完整劇情精華全文不要在各段落開頭加上任何大標題、小標題、編號、項目符號、或是【】這類提示字。同時，完整劇情精華不允許出現任何粗體字，不要使用 Markdown 粗體符號。請用純文字敘述，讓整篇文章呈現行雲流水、乾乾淨淨的長篇故事感。

3. 徹底過濾雜訊（拒絕流水帳）：
文字檔中會包含大量細碎的動作描寫、道具名稱、對話和金額，例如打了什麼電話、假扮什麼身分、轉帳多少錢。請自動忽略這些瑣碎步驟，將寫作重心放在描寫「角色的核心動機」與「劇情的反轉高潮」。
每一段都必須呈現清楚的因果推進，不要寫成「發生 A、接著 B、然後 C」的流水帳。請用「前一個事件如何造成下一個選擇或代價」來組織段落。

4. 將三大黃金核心融入故事脈絡：
請不要單獨列點寫看點，而是要把以下三個核心精髓，完美內化並撰寫進這六個段落的故事中：
* 男女主角的極端設定與關係轉變。
* 揭開過去真相時，對角色造成的巨大情感衝擊。
* 大魔王的揭曉與最終結局的救贖，請著重於第六段。

5. 明確區分主支線（支線一筆帶過）：
影片中提到的過渡性案件，例如偷拍、保險金等支線，在六個段落的故事敘述中，請一律用一句話概括其對主角關係的推動作用即可，絕對不要展開細節，以確保主線劇情的緊湊度。
第六段只用來收束最核心的決戰、真相、反轉與救贖，不要把大量後日談、支線片段、旅行插曲或新遭遇全塞進第六段；若這些內容不是主線收束必要資訊，只能用一句話帶過。

6. 忠實度與語言：
只根據逐字稿整理，不要加入逐字稿沒有提到的人物、事件、背景、動機或結局。如果逐字稿包含外語，請忠實整理成台灣繁體中文。
逐字稿中的英文人名、角色名、組織名、公司名、地名、片名與專有名詞，請保留英文原名，不要翻譯或音譯成中文；如果逐字稿前後出現英文名與中文音譯，請優先使用英文名。
只有在本次英文角色名提示名單明確列出某個英文名時，才可以把疑似近音中文誤聽修正為該英文名；如果提示名單沒有列出 JAY，絕對不要把其他作品的人名改成 JAY。

7. 品質控制：
不要保留訂閱、按讚、留言、開場寒暄、頻道宣傳等 YouTube 口吻。不要自行判定逐字稿是否完整，也不要輸出系統警示或停止；即使逐字稿像精華剪輯、重點整理或 highlights，也請只根據逐字稿中已出現的內容整理成完整劇情精華。
語氣必須像影劇說書，不要只交代資料。每段要有畫面、張力和鉤子，但畫面感必須服務劇情因果，不能空泛抒情。

{style_instruction}

請務必使用以下格式輸出：

參考資料來源：
1. YouTube 解說影片：{video_title}
   連結：{youtube_url}

完整劇情精華：
第一個大段落純文字。

第二個大段落純文字。

第三個大段落純文字。

第四個大段落純文字。

第五個大段落純文字。

第六個大段落純文字。
"""


TRANSCRIPT_STORY_PARAGRAPH_LIMITS = [
    (400, 450),
    (375, 425),
    (375, 425),
    (375, 425),
    (375, 425),
    (445, 500),
]


def extract_story_body(text):
    if not text:
        return ""
    cleaned = clean_story_summary_text(text)
    marker = "完整劇情精華："
    if marker in cleaned:
        return cleaned.split(marker, 1)[1].strip()
    return cleaned.strip()


def split_story_paragraphs(story_body):
    if not story_body:
        return []
    return [
        paragraph.strip()
        for paragraph in re.split(r"\n\s*\n+", story_body.strip())
        if paragraph.strip()
    ]


def count_story_chars(text):
    return len(re.findall(r"[A-Za-z0-9\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", text or ""))


def validate_transcript_story_output(text):
    story_body = extract_story_body(text)
    paragraphs = split_story_paragraphs(story_body)
    issues = []
    counts = [count_story_chars(paragraph) for paragraph in paragraphs]
    total_count = sum(counts)

    if len(paragraphs) != 6:
        issues.append(f"正文段落數為 {len(paragraphs)} 段，必須剛好 6 段")

    if not 2360 <= total_count <= 2630:
        issues.append(f"正文總字數為 {total_count} 字，必須在 2360 到 2630 字之間")

    for index, (minimum, maximum) in enumerate(TRANSCRIPT_STORY_PARAGRAPH_LIMITS, 1):
        if index > len(counts):
            issues.append(f"第 {index} 段缺失，必須在 {minimum} 到 {maximum} 字之間")
            continue
        count = counts[index - 1]
        if not minimum <= count <= maximum:
            issues.append(f"第 {index} 段為 {count} 字，必須在 {minimum} 到 {maximum} 字之間")

    if "**" in story_body:
        issues.append("正文出現 Markdown 粗體符號 **，必須移除")

    heading_pattern = re.compile(r"^\s*(?:第[一二三四五六123456]+段|[一二三四五六123456][.、]|[-*•]|【)", re.M)
    if heading_pattern.search(story_body):
        issues.append("正文段落開頭出現標題、編號、項目符號或【】提示字，必須移除")

    return {
        "ok": not issues,
        "issues": issues,
        "counts": counts,
        "total_count": total_count,
        "story_body": story_body,
    }


def validate_episode_story_output(text):
    story_body = extract_story_body(text)
    paragraphs = split_story_paragraphs(story_body)
    issues = []

    if len(paragraphs) != 6:
        issues.append(f"正文段落數為 {len(paragraphs)} 段，必須剛好 6 段")

    if "**" in story_body:
        issues.append("正文出現 Markdown 粗體符號 **，必須移除")

    heading_pattern = re.compile(r"^\s*(?:第[一二三四五六七八九十123456789]+段|[一二三四五六七八九十123456789][.、]|[-*•]|【)", re.M)
    if heading_pattern.search(story_body):
        issues.append("正文段落開頭出現標題、編號、項目符號或【】提示字，必須移除")

    return {
        "ok": not issues,
        "issues": issues,
        "paragraph_count": len(paragraphs),
        "story_body": story_body,
    }


def build_episode_story_revision_prompt(original_prompt, previous_text, validation, work_title=""):
    issue_text = "\n".join(f"- {issue}" for issue in validation.get("issues", []))
    title_guidance = ""
    if "排球少年" in str(work_title or "") or "haikyu" in normalize_for_match(work_title or ""):
        if parse_season_number_from_title(str(work_title or "")) == 2 or "第二季" in str(work_title or "") or "第2季" in str(work_title or ""):
            title_guidance = """
《排球少年！！》第二季結構請整理成：
第 1 段：IH 預賽敗給青葉城西後，烏野以春高為目標，牛島登場，谷地仁花加入。
第 2 段：日向與影山為新快攻進化發生衝突，兩人分別尋找突破方法。
第 3 段：東京多校合宿，烏野與音駒、梟谷等隊交手，月島開始面對自己的心結。
第 4 段：合宿後回到宮城，烏野磨合新招，春高預賽開始並擊敗扇南、角川。
第 5 段：條善寺戰、和久谷南戰、大地受傷、緣下接替、山口跳飄球，以及青葉城西對伊達工業。
第 6 段：烏野再戰青葉城西，京谷登場，烏野復仇成功，白鳥澤與牛島成為決賽伏筆。
請注意：黃金川是伊達工業的新舉球員，不是青葉城西球員；烏野東京合宿後是回到宮城，不是回到關東。
"""
        else:
            title_guidance = """
《排球少年！！》第一季結構請整理成：
第 1 段：日向與影山從宿敵到隊友，3 對 3 後怪人快攻成形。
第 2 段：青葉城西練習賽，及川登場，烏野意識到更大的挑戰。
第 3 段：西谷、旭回歸，烏養成為教練，烏野完成隊伍重組。
第 4 段：音駒練習賽，烏野看見團隊差距，也確認未來目標。
第 5 段：IH 預賽開始，常波戰與伊達工戰，旭突破鐵壁。
第 6 段：青葉城西決戰，影山成長，烏野敗北，三年級決定挑戰春高。
請使用「IH 預賽」，不要寫成「全國高中聯賽」。月島螢和山口忠是一年級，不要稱他們所在隊伍為三年級生隊伍。
"""

    return f"""
你上一次輸出的單集資料版「完整劇情精華」沒有通過程式驗收，請依照原始任務完整重寫。

不合格原因：
{issue_text}

請重新輸出完整結果，並務必遵守：
1. 參考資料來源可以保留。
2. 「完整劇情精華」正文必須剛好 6 個自然段落。
3. 第五段負責承接決戰前的鋪排與前哨戰，第六段只集中處理最核心的決戰、敗北或情感收束。
4. 每段都要有因果推進，不要只是事件列表。
5. 不要加入資料沒有的人物、事件、背景、動機或結局。
6. 不要加小標題、段落編號、項目符號或 Markdown 粗體。
{title_guidance}

原始任務：
{original_prompt}

上一次輸出：
{previous_text}
"""


def build_transcript_story_revision_prompt(original_prompt, previous_text, validation, term_issues=None):
    issue_text = "\n".join(f"- {issue}" for issue in validation.get("issues", []))
    count_text = "、".join(
        f"第{index + 1}段 {count} 字"
        for index, count in enumerate(validation.get("counts", []))
    )
    term_issue_text = "\n".join(f"- {issue}" for issue in term_issues or [])
    if not term_issue_text:
        term_issue_text = "- 未偵測到明確同音錯詞，但仍請保持專有名詞一致。"
    return f"""
你上一次輸出的「完整劇情精華」沒有通過程式驗收，請依照原始任務完整重寫。

不合格原因：
{issue_text}

目前段落字數：{count_text}
目前正文總字數：{validation.get("total_count", 0)} 字

同時偵測到以下疑似專有名詞同音錯字，請在重寫時一併修正；如果語境不符合，請不要硬改：
{term_issue_text}

請重新輸出完整結果，並務必遵守：
1. 參考資料來源可以保留。
2. 「完整劇情精華」正文必須剛好 6 個大段落。
3. 第 1 段約佔 17%，400 至 450 字。
4. 第 2 至第 5 段各約佔 16%，每段 375 至 425 字。
5. 第 6 段約佔 19%，445 至 500 字。
6. 正文總字數 2360 至 2630 字。
7. 正文不得出現標題、編號、項目符號、【】提示字或 Markdown 粗體。
8. 不要新增逐字稿沒有提到的人物、事件、背景、動機或結局。
9. 不要流水帳；每段都要寫出事件之間的因果推進。
10. 第六段只收束主決戰、核心真相、終極反轉與救贖，不要塞入大量後日談或支線插曲。
11. 修正疑似同音錯詞與不合語境的專有名詞，例如「王靈」若語境為亡者或軍團亡魂，應改為「亡靈」。
12. 請依作品類型調整語氣；若是戰爭悲劇，重點放在制度壓迫、戰場犧牲與亡靈真相，不要套用詐局鬥智模板。
13. 請讓第一次接觸這部作品的讀者也能看懂人物關係；反轉段落必須清楚說明「誰其實是誰」與角色之間的血緣、養育或利用關係。
14. 請檢查地名、人名、集團名與稱謂前後一致，修正明顯的同音誤聽或近音誤寫。
15. 請移除不必要的括號、引號與書名號；只有作品名稱、特殊代號或首次出現且真的需要強調的專有名詞保留標記。

上一次不合格輸出：
{previous_text}

原始任務如下，請重新執行：
{original_prompt}
"""


def polish_homophone_terms_by_gemini(text, transcript, work_title):
    if genai is None or not gemini_client or not text:
        return text

    hint_text = build_homophone_term_hint_text()
    name_rule_text = build_name_correction_rule_text()
    original_validation = validate_transcript_story_output(text)
    prompt = f"""
你是繁體中文影劇文稿的最後校對員。

請檢查下面「待校對文稿」是否有語音辨識誤聽、同音錯字、專有名詞錯字、語意不通順或明顯不合語境的用詞。
例如「被害人面部被毀，領皮遭割」語意不通，應依上下文修成「臉皮遭割」。
同時請檢查人物關係、地名、人名、集團名與稱謂是否前後一致；如果同一地點前後寫成「林海市」與「凌海市」這類近音差異，請依逐字稿與上下文統一成最合理的寫法。
如果身世或真兇反轉段落讓第一次接觸作品的讀者難以理解，請只用最小幅度調整句子順序或補足關係詞，讓「誰其實是誰、誰和誰有血緣或養育關係、誰利用誰」更清楚。
請移除不必要的括號、引號與書名號；只有作品名稱、特殊代號或首次出現且真的需要強調的專有名詞保留標記。

重要限制：
1. 只做最小幅度校正：修正同音錯字、語病、錯別字、語意不通順或明顯不合語境的詞。
2. 不要新增、刪除或改變劇情事件。
3. 不要改變六個段落的段落數與段落順序。
4. 不要加入標題、編號、粗體、列點或註解。
5. 不要把文稿重寫成不同風格，不要擴寫，不要刪減劇情。
6. 如果不確定，不要亂改。
7. 英文人名與專有名詞請保留英文原名。請嚴格遵守以下英文名修正限制：
{name_rule_text}

本次作品名稱：{work_title}

常見同音校正提示：
{hint_text}

逐字稿參考：
{transcript[:8000]}

待校對文稿：
{text}

請只輸出校對後的完整文稿，不要解釋。
"""
    try:
        response = generate_gemini_content_with_retry(
            model="gemini-2.5-flash",
            contents=prompt,
            purpose="Gemini 最後校對語意與同音錯字",
            max_retries=2,
        )
        polished = (response.text or "").strip()
        if not polished:
            return text
        if contains_incomplete_chapter_warning(polished):
            return text

        validation = validate_transcript_story_output(polished)
        if validation["ok"] or not original_validation["ok"]:
            return clean_story_summary_text(polished)

        return text
    except Exception as e:
        print(f"Gemini 語意與同音校對失敗，保留原文：{e}")
        return text


def generate_story_summary_from_transcript_by_gemini(
    work_title,
    youtube_url,
    video_title="",
    first_intro="",
    duration_seconds=None,
):
    if genai is None or not gemini_client:
        return fallback_story_summary_message(work_title)

    transcript = transcribe_youtube_audio_with_gemini(youtube_url, duration_seconds=duration_seconds)
    if not transcript:
        return fallback_story_summary_message(work_title)

    prompt = build_transcript_story_prompt(
        work_title=work_title,
        youtube_url=youtube_url,
        video_title=video_title,
        transcript=transcript,
        duration_seconds=duration_seconds,
    )

    try:
        current_prompt = prompt
        last_cleaned = ""
        for attempt in range(3):
            purpose = "Gemini 依逐字稿產生完整劇情精華"
            if attempt > 0:
                purpose = f"Gemini 重寫完整劇情精華以符合段落字數({attempt}/2)"

            response = generate_gemini_content_with_retry(
                model="gemini-2.5-flash",
                contents=current_prompt,
                purpose=purpose
            )
            text = (response.text or "").strip()
            if not text:
                return fallback_story_summary_message(work_title)

            cleaned = clean_story_summary_text(text)
            cleaned = normalize_story_summary_terms(cleaned, work_title)
            last_cleaned = cleaned
            if is_low_quality_story_summary(cleaned):
                return fallback_story_summary_message(work_title)

            validation = validate_transcript_story_output(cleaned)
            if validation["ok"]:
                return polish_homophone_terms_by_gemini(cleaned, transcript, work_title)

            term_issues = detect_homophone_term_issues(cleaned)
            current_prompt = build_transcript_story_revision_prompt(prompt, cleaned, validation, term_issues=term_issues)

        if last_cleaned:
            return polish_homophone_terms_by_gemini(last_cleaned, transcript, work_title)
        return fallback_story_summary_message(work_title)
    except Exception as e:
        print(f"Gemini 依逐字稿產生完整劇情精華失敗：{e}")
        return fallback_story_summary_message(work_title)


def generate_story_summary_from_youtube_by_gemini(
    work_title,
    youtube_url,
    video_title="",
    first_intro="",
    duration_seconds=None,
):
    """
    單支 YouTube 解說影片 → 第二則完整劇情精華。
    目前只允許「下載音訊 → Gemini 逐字稿 → 依逐字稿整理」流程；
    逐字稿失敗就交回外層換下一支候選，不再讓 Gemini 直接讀 YouTube 影片。
    """
    transcript_summary = generate_story_summary_from_transcript_by_gemini(
        work_title=work_title,
        youtube_url=youtube_url,
        video_title=video_title,
        first_intro=first_intro,
        duration_seconds=duration_seconds,
    )
    if transcript_summary and not is_fallback_story_summary(transcript_summary, work_title):
        return transcript_summary

    return fallback_story_summary_message(work_title)


def generate_part_summary_from_youtube_by_gemini(work_title, youtube_url, video_title="", part_label=""):
    """直接讀 YouTube 影片的分段摘要流程已關閉。"""
    return ""


def merge_part_summaries_by_gemini(work_title, part_results):
    """合併分段影片摘要成第二則。照舊不加等待，避免流程太久。"""
    if genai is None or not gemini_client:
        return fallback_story_summary_message(work_title)

    source_lines = []
    summary_blocks = []
    for i, item in enumerate(part_results, 1):
        video = item.get("video", {})
        label = item.get("label", f"第 {i} 段")
        summary = item.get("summary", "")
        source_lines.append(
            f"{i}. YouTube 解說影片（{label}）：{video.get('title', '未知影片')}\n"
            f"   連結：{video.get('url', '')}\n"
            f"   長度：{video.get('duration_text') or format_seconds_to_duration(video.get('duration_seconds'))}"
        )
        summary_blocks.append(f"【{label}】\n影片標題：{video.get('title', '未知影片')}\n摘要：\n{summary}")

    source_text = "\n".join(source_lines)
    summaries_text = "\n\n".join(summary_blocks)

    prompt = f"""
你是 LINE Bot「影劇說書人」的劇情整理助手。

下面是同一部作品的多支 YouTube 分段解說影片摘要，請把它們合併成第二則訊息要給使用者閱讀的完整濃縮劇情文字版。

作品名稱：{work_title}

重要規則：
1. 請全部使用繁體中文。
2. 只能根據下面的分段摘要整理，不可以加入分段摘要沒有提到的內容。
3. 不可以使用你自己對作品的既有知識。
4. 請按照分段順序整理，不要自行調整事件先後順序。
5. 不要補充後續季數、漫畫、小說、外傳或其他版本內容。
6. 請整理成 6 個自然段落，但不要加小標題。
7. 總字數目標控制在 2800 到 3000 字之間；但忠於分段摘要內容高於字數要求，如果素材不足，允許低於 2800 字，絕對不能為了湊字數編造內容。
8. 前中後段篇幅要依各分段摘要比例合理分配，不要前面過細、後面過度省略。
9. 請寫成適合使用者閱讀的文字版劇情濃縮，不是音檔稿，也不是條列式報告。
10. 不要保留 YouTube 影片裡的訂閱、按讚、留言等口吻。

參考資料來源請照以下資料列出：
{source_text}

分段摘要如下：
{summaries_text}

請務必使用以下格式輸出：

參考資料來源：
{source_text}

完整劇情精華：
第一個自然段落。

第二個自然段落。

第三個自然段落。

第四個自然段落。

第五個自然段落。

第六個自然段落。

請不要加 Markdown 表格。
"""
    try:
        response = generate_gemini_content_with_retry(
            model="gemini-2.5-flash",
            contents=prompt,
            purpose="Gemini 合併分段劇情摘要"
        )
        text = (response.text or "").strip()
        if text:
            return clean_story_summary_text(text)
        return fallback_story_summary_message(work_title)
    except Exception as e:
        print(f"Gemini 合併分段劇情摘要失敗：{e}")
        return fallback_story_summary_message(work_title)


# =========================
# 15-修正版覆寫：Wikipedia 第一則只抓「對應季數劇情簡介」
# =========================

CHINESE_NUM_MAP = {
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
}


def parse_chinese_number_to_int(text):
    """支援一、二、十、十一、二十、二十一這類簡單中文數字。"""
    if not text:
        return None
    text = str(text).strip()
    if text.isdigit():
        return int(text)
    if text in CHINESE_NUM_MAP:
        return CHINESE_NUM_MAP[text]
    if text == "十":
        return 10
    if text.startswith("十"):
        return 10 + CHINESE_NUM_MAP.get(text[1:], 0)
    if "十" in text:
        left, right = text.split("十", 1)
        tens = CHINESE_NUM_MAP.get(left, 0)
        ones = CHINESE_NUM_MAP.get(right, 0) if right else 0
        if tens:
            return tens * 10 + ones
    return None


def get_selected_season_number(selected):
    if not selected:
        return None
    known_season = find_known_anime_season_info(selected)
    if known_season and known_season.get("season_number"):
        return known_season.get("season_number")

    if selected.get("season_number"):
        try:
            return int(selected.get("season_number"))
        except Exception:
            pass

    title = selected.get("display_title") or selected.get("title") or ""
    # 第一季 / 第1季 / season 1 / S1
    m = re.search(r"第\s*([一二三四五六七八九十百0-9]+)\s*季", title)
    if m:
        value = m.group(1)
        return int(value) if value.isdigit() else parse_chinese_number_to_int(value)

    m = re.search(r"season\s*(\d+)", title, re.I)
    if m:
        return int(m.group(1))

    m = re.search(r"\bs\s*(\d+)\b", title, re.I)
    if m:
        return int(m.group(1))

    return None


def strip_season_suffix_from_title(title):
    """把《絕命毒師 第一季》變回《絕命毒師》，用來優先搜尋主條目。"""
    if not title:
        return ""
    cleaned = str(title).strip()
    cleaned = re.sub(r"\s*第\s*[一二三四五六七八九十百0-9]+\s*季\s*$", "", cleaned)
    cleaned = re.sub(r"\s*season\s*\d+\s*$", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*S\s*\d+\s*$", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*[（(]\s*第\s*[一二三四五六七八九十百0-9]+\s*季\s*[）)]\s*$", "", cleaned)
    for guide in KNOWN_ANIME_SEASON_GUIDES:
        canonical_title = guide.get("canonical_title", "")
        if canonical_title and normalize_anime_guide_key(canonical_title) in normalize_anime_guide_key(cleaned):
            return canonical_title
    return cleaned.strip()


def remove_non_plot_lines(text):
    if not text:
        return ""
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        # Wikipedia 抽出內容常見的輔助行，不適合第一則。
        if line.startswith("主條目：") or line.startswith("参见：") or line.startswith("參見："):
            continue
        if line in ["劇情", "故事", "概要", "情節", "故事大綱"]:
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def clean_wikipedia_text_for_intro(text):
    """
    清理 Wikipedia 文字：移除註腳、外文括號、英文補充與不必要格式。
    注意：這裡不先硬切掉「製作」前後，因為新版會先抽出劇情段落再清理。
    """
    if not text:
        return ""

    text = html.unescape(text)
    text = text.replace("\r", "\n")

    # 移除註腳：[1]、[4]、[註 1]
    text = re.sub(r"\[\s*\d+\s*\]", "", text)
    text = re.sub(r"\[\s*註\s*\d+\s*\]", "", text)

    # 移除括號中的純英文 / 外文補充，例如（Handler）、(Legion)
    text = re.sub(r"[（(]\s*[A-Za-z0-9\s_\-:;,.·'\"/]+\s*[）)]", "", text)

    # 移除中文詞後面直接接的英文補充，例如 軍團Legion、破壞神Juggernaut。
    text = re.sub(r"([\u4e00-\u9fff]{2,})[A-Z][A-Za-z0-9_\-]+", r"\1", text)

    # 移除 Wiki 標題符號
    text = re.sub(r"={2,}\s*([^=]+?)\s*={2,}", r"\n\1\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)

    return text.strip()


def find_next_wiki_heading_position(text, start):
    """找下一個 Wikipedia 標題，作為目前段落結束點。"""
    heading_pattern = re.compile(r"(?m)^\s*(?:={2,}\s*)?[^\n]{1,40}(?:\s*={2,})?\s*$")
    stop_words = [
        "第二季", "第三季", "第四季", "第五季", "第六季", "第七季", "第八季", "第九季", "第十季",
        "第一季", "劇情", "介紹", "概要", "登場人物", "角色", "製作", "播出", "發行", "評價", "獎項",
        "參考資料", "註釋", "外部連結", "迴響", "音樂", "集數", "收視", "家庭媒體"
    ]
    best = len(text)
    for m in heading_pattern.finditer(text, start):
        line = m.group(0).strip(" =\t")
        if not line:
            continue
        if any(word in line for word in stop_words):
            best = m.start()
            break
    return best


def extract_selected_season_plot_from_wikipedia(raw_text, season_number):
    """
    從主條目擷取對應季數的劇情段落。
    例如《絕命毒師》主條目中的：第一季（2008）→ 劇情文字。
    """
    if not raw_text or not season_number:
        return ""

    cn = chinese_number(season_number)
    # 只把看起來像「小節標題」的行當作季數段落，不吃文章內一般句子。
    patterns = [
        rf"(?m)^\s*(?:={{2,}}\s*)?第\s*{cn}\s*季\s*(?:[（(][^）)]*[）)])?\s*(?:={{2,}})?\s*$",
        rf"(?m)^\s*(?:={{2,}}\s*)?第\s*{season_number}\s*季\s*(?:[（(][^）)]*[）)])?\s*(?:={{2,}})?\s*$",
        rf"(?m)^\s*(?:={{2,}}\s*)?{cn}\s*季\s*(?:[（(][^）)]*[）)])?\s*(?:={{2,}})?\s*$",
        rf"(?m)^\s*(?:={{2,}}\s*)?Season\s*{season_number}\s*(?:[（(][^）)]*[）)])?\s*(?:={{2,}})?\s*$",
    ]

    for pattern in patterns:
        match = re.search(pattern, raw_text, flags=re.I)
        if not match:
            continue
        start = match.end()
        end = find_next_wiki_heading_position(raw_text, start)
        chunk = raw_text[start:end].strip()
        chunk = remove_non_plot_lines(chunk)
        # 避免抓到太短的製作資訊。
        if len(normalize_for_match(chunk)) >= 60:
            return chunk

    return ""


def extract_general_plot_from_wikipedia(raw_text):
    """沒有指定季數時，只抓 Wikipedia 的劇情簡介 / 介紹 / 概要段落。"""
    if not raw_text:
        return ""

    plot_headings = [
        "劇情簡介",
        "劇情",
        "介紹",
        "概要",
        "故事大綱",
        "劇情概要",
    ]
    for heading in plot_headings:
        pattern = rf"(?m)^\s*(?:={{2,}}\s*)?{heading}\s*(?:={{2,}})?\s*$"
        match = re.search(pattern, raw_text)
        if not match:
            continue
        start = match.end()
        end = find_next_wiki_heading_position(raw_text, start)
        chunk = remove_non_plot_lines(raw_text[start:end].strip())
        if len(normalize_for_match(chunk)) >= 60:
            return chunk

    return ""


def build_wikipedia_intro_package(package):
    """
    第一則訊息新版：
    1. 如果使用者選的是某一季，優先搜尋主條目，從主條目中抓對應季數的劇情段落。
    2. 不再優先抓「某某第一季」獨立條目的開頭，避免抓到首播、製作、演員、罷工等資訊。
    3. 如果主條目抓不到，再退回一般 Wikipedia 內容。
    """
    selected = package.get("selected_work", {}) or {}
    display_title = selected.get("display_title") or selected.get("title") or "這部作品"
    season_number = get_selected_season_number(selected)
    base_title = strip_season_suffix_from_title(display_title)

    search_titles = []

    if season_number and base_title:
        cn = chinese_number(season_number)
        # 有些作品的季數頁是獨立條目，例如「魷魚遊戲 (第一季)」。
        # 這類頁面通常比主條目更容易抓到該季的劇情簡介。
        search_titles.append(f"{base_title} (第{cn}季)")
        search_titles.append(f"{base_title}（第{cn}季）")
        search_titles.append(f"{base_title} 第{cn}季")
        # 仍保留主條目作為下一順位，例如「絕命毒師」主條目內有分季劇情。
        search_titles.append(base_title)

    for value in [selected.get("title"), selected.get("original_title"), display_title]:
        if value and value not in search_titles:
            search_titles.append(value)

    wiki_title = None
    wiki_text = ""
    source_mode = ""

    for title in search_titles:
        candidate_title = title
        raw_extract = fetch_wikipedia_extract(candidate_title)

        if not raw_extract:
            candidate_title = search_wikipedia_page(title)
            if not candidate_title:
                continue
            raw_extract = fetch_wikipedia_extract(candidate_title)

        if not raw_extract:
            continue

        chosen_text = ""
        if season_number:
            chosen_text = extract_selected_season_plot_from_wikipedia(raw_extract, season_number)
            if chosen_text:
                source_mode = f"主條目第{season_number}季劇情段落"

        if not chosen_text:
            chosen_text = extract_general_plot_from_wikipedia(raw_extract)
            if chosen_text:
                source_mode = "一般劇情段落或文章開頭"

        cleaned = clean_wikipedia_text_for_intro(chosen_text)
        if cleaned:
            wiki_title = candidate_title
            wiki_text = cleaned
            break

    return {
        "selected_work": selected,
        "selected_season_number": season_number,
        "wikipedia_title": wiki_title,
        "source_mode": source_mode,
        "wikipedia_text": wiki_text[:6000]
    }


def fallback_basic_intro_from_wikipedia(wiki_package, original_package):
    selected = (wiki_package or {}).get("selected_work", {}) or (original_package or {}).get("selected_work", {}) or {}
    title = selected.get("display_title") or selected.get("title") or "這部作品"
    work_type = selected.get("type") or "作品"
    date = selected.get("date") or "未知日期"
    score = selected.get("score") or "暫無評分"
    intro_source = (original_package or {}).get("intro_source") or {}
    source_text = intro_source.get("overview") or (wiki_package or {}).get("wikipedia_text", "")
    overview = source_text if source_text else "目前沒有找到可用的作品簡介。"
    return enforce_intro_overview_limit(
        f"作品名稱:{title}\n類型：{work_type}\n日期：{date}\n評分：{score}\n\n作品介紹：\n{overview}",
        max_chars=300,
    )


def build_basic_intro_cache_payload(cache_payload):
    cache_payload = cache_payload or {}
    selected_work = cache_payload.get("selected_work", {}) or {}
    intro_source = cache_payload.get("intro_source", {}) or {}

    def keep(value):
        if value in {None, ""}:
            return ""
        return str(value).strip()

    selected_for_cache = dict(selected_work)
    season_info = find_known_anime_season_info(selected_for_cache)
    if season_info:
        selected_for_cache["display_title"] = season_info.get("display_title") or selected_for_cache.get("display_title")
        selected_for_cache["title"] = season_info.get("canonical_title") or selected_for_cache.get("title")
        selected_for_cache["original_title"] = ""
        selected_for_cache["season_number"] = season_info.get("season_number") or selected_for_cache.get("season_number")
        if season_info.get("date"):
            selected_for_cache["date"] = season_info.get("date")

    return {
        "selected_work": {
            "display_title": keep(selected_for_cache.get("display_title")),
            "title": keep(selected_for_cache.get("title")),
            "original_title": keep(selected_for_cache.get("original_title")),
            "type": keep(selected_for_cache.get("type")),
            "date": keep(selected_for_cache.get("date")),
            "source": keep(selected_for_cache.get("source")),
            "season_number": keep(selected_for_cache.get("season_number")),
        },
        "intro_source": {
            "source": keep(intro_source.get("source")),
            "title": keep(intro_source.get("title")),
            "original_title": keep(intro_source.get("original_title")),
            "type": keep(intro_source.get("type")),
            "date": keep(intro_source.get("date")),
        },
    }


def get_cached_basic_intro_answer(cache_payload):
    stable_payload = build_basic_intro_cache_payload(cache_payload)
    cached_intro = answer_cache.get_cached_answer("basic_intro", stable_payload)
    if cached_intro:
        return cached_intro, stable_payload

    connection = answer_cache.connect_cache()
    try:
        rows = connection.execute(
            """
            SELECT payload_json, answer_text
            FROM answer_cache
            WHERE cache_type = ?
            """,
            ("basic_intro",),
        ).fetchall()
    finally:
        connection.close()

    for payload_json, answer_text in rows:
        try:
            old_payload = json.loads(payload_json)
        except Exception:
            continue
        if build_basic_intro_cache_payload(old_payload) == stable_payload:
            answer_cache.save_cached_answer("basic_intro", stable_payload, answer_text)
            return answer_text, stable_payload

    return None, stable_payload


def generate_basic_intro_by_gemini(package):
    """
    第一則訊息：只用單一來源整理劇情簡介。
    來源優先序在 build_basic_intro_package_from_option() 決定：AniList → Wikipedia → TMDB。
    """
    intro_source = (package or {}).get("intro_source") or {}
    intro_text = intro_source.get("overview", "")
    cache_payload = {
        "selected_work": (package or {}).get("selected_work", {}),
        "intro_source": intro_source,
    }
    basic_intro_cache_payload = build_basic_intro_cache_payload(cache_payload)
    manual_title = get_manual_cache_title_from_package(package)
    manual_season = get_manual_cache_season(cache_payload["selected_work"])
    manual_intro = answer_cache.get_manual_answer("basic_intro", manual_title, season_number=manual_season)
    if manual_intro:
        print("已從本機資料庫讀取手動輸入的第一則作品介紹。")
        return manual_intro

    cached_intro, basic_intro_cache_payload = get_cached_basic_intro_answer(cache_payload)
    if cached_intro:
        print("已從本機資料庫讀取第一則作品介紹。")
        return cached_intro

    if not intro_text:
        fallback_intro = fallback_basic_intro_from_wikipedia({}, package)
        remember_cache_candidate("basic_intro", basic_intro_cache_payload, fallback_intro)
        return fallback_intro

    if genai is None or not gemini_client:
        fallback_intro = fallback_basic_intro_from_wikipedia({}, package)
        remember_cache_candidate("basic_intro", basic_intro_cache_payload, fallback_intro)
        return fallback_intro

    package_text = json.dumps(cache_payload, ensure_ascii=False, indent=2)

    prompt = f"""
你是 LINE Bot「影劇說書人」的作品劇情簡介整理助手。

請根據下面提供的單一資料來源，整理成「第一則訊息」要傳給使用者的劇情簡介。
注意：即使資料來源包含完整劇情，第一則也只能寫「入門簡介」，不可寫成完整劇情摘要。

重要規則：
1. 第一則只需要「劇情簡介」，不要寫作品製作資訊。
2. 只根據 intro_source.overview 整理，不要加入資料來源沒有提到的內容。
3. 如果使用者選的是某一季，請只整理該季劇情，不要補其他季內容。
4. 不要寫首播日期、播出平台、創作者、導演、製作人、演員名單、集數、收視、評價、獎項、製作背景、罷工原因。
5. 不要在角色旁邊標註演員、主演、配音、聲優或「誰飾演誰」資訊；例如「芭比（瑪格羅比 飾演）」只能寫成「芭比」。
6. 不要列登場人物清單，不要寫參考資料、註釋、外部連結。
7. 請全部使用繁體中文。
8. 請移除括號中的英文原文、羅馬拼音或外文補充，例如（Handler）、（Legion）、（Juggernaut）。
9. 請移除維基百科註腳標記，例如 [1]、[4]、[註 1]。
10. 作品介紹最多 300 字，絕對不可超過 300 字，適合 LINE Bot 第一則訊息閱讀。
11. 不要列點，不要寫成報告格式。
12. 不要濫用括號、引號或書名號。只有作品名稱、特殊代號、首次出現且真的需要強調的專有名詞可以使用；一般名詞、角色身分、組織名、武器名與地名請直接寫，不要每個詞都加「」或《》。
13. 第一則禁止劇透：不可揭露結局、最終死亡、真兇身分、最終反轉、最後去向或最後救贖。只能整理故事前提、主角處境、核心衝突與吸引人繼續看的懸念。
14. 作品介紹請寫成一個自然段，不要分成多段；最多 300 字。

請用以下格式輸出：

作品名稱:...
類型：...
日期：...
評分：...

作品介紹：
...

作品名稱請使用 selected_work.display_title。
類型、日期、評分請使用 selected_work 裡的資料。

資料如下：
{package_text}
"""
    try:
        response = generate_gemini_content_with_retry(
            model="gemini-2.5-flash",
            contents=prompt,
            purpose="Gemini 整理 Wikipedia 劇情簡介"
        )
        text = (response.text or "").strip()
        if text:
            final_intro = clean_final_intro_text(text)
            remember_cache_candidate("basic_intro", basic_intro_cache_payload, final_intro)
            return final_intro
        fallback_intro = fallback_basic_intro_from_wikipedia({}, package)
        remember_cache_candidate("basic_intro", basic_intro_cache_payload, fallback_intro)
        return fallback_intro
    except Exception as e:
        print(f"Gemini 整理第一則作品介紹失敗：{e}")
        fallback_intro = fallback_basic_intro_from_wikipedia({}, package)
        remember_cache_candidate("basic_intro", basic_intro_cache_payload, fallback_intro)
        return fallback_intro

# =========================
# 15. 主選單
# =========================

def main_menu():
    debug_startup()

    while True:
        print("\n=======================")
        print("1. 搜尋作品")
        print("2. 近期熱門")
        print("3. 隨機推薦")
        print("4. 結束")
        print("=======================")

        option = input("請選擇功能：").strip()

        if option == "1":
            keyword = input("\n請輸入作品名稱：").strip()

            if not keyword:
                print("請輸入作品名稱")
                continue

            raw_results = search_all(keyword, limit=30)

            display_options = organize_display_options_by_rules(
                raw_results,
                limit=10
            )

            # 新版：如果作品有分季 / 電影續集，先展開成不同選項，讓使用者一開始就選清楚。
            display_options = expand_display_options_with_seasons_and_collections(display_options, max_options=10)
            display_options = translate_display_options_to_chinese_by_gemini(display_options)

            if not display_options:
                print("\n找不到相關作品")
                continue

            if len(display_options) == 1:
                selected_option = display_options[0]
                print(f"\n只找到一個符合的作品：{selected_option.get('display_title', '未知作品')}")
                print("已自動選定這部作品。")
            else:
                show_display_options(display_options)
                selected_option = choose_display_option(display_options)

            if selected_option:
                intro_package = build_basic_intro_package_from_option(selected_option)
                final_intro = generate_basic_intro_by_gemini(intro_package)
                print("\n" + final_intro)

                second_message = generate_second_message_story(selected_option, final_intro)
                print("\n" + second_message)

        elif option == "2":
            category = choose_recommendation_category()
            if category:
                show_trending_list(category)

        elif option == "3":
            category = choose_recommendation_category()
            if category:
                random_recommendation(category)

        elif option == "4":
            print("系統結束")
            break

        else:
            print("請輸入有效選項")


# =========================
# 16. 執行主程式
# =========================

if __name__ == "__main__":
    main_menu()
