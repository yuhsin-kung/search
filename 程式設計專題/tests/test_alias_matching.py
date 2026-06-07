import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import search
import episode_summary_finder


class AliasMatchingTests(unittest.TestCase):
    def test_popular_short_name_expands_to_search_keywords(self):
        keywords = search.generate_search_keywords_by_wikipedia("86", max_keywords=4)

        self.assertIn("86－不存在的戰區", keywords)
        self.assertIn("86 Eighty-Six", keywords)

    def test_suzume_aliases_include_mainland_titles(self):
        keywords = search.generate_search_keywords_by_wikipedia("鈴芽之旅", max_keywords=6)

        self.assertIn("鈴芽的門鎖", keywords)
        self.assertIn("鈴芽戶締", keywords)

    def test_wikipedia_alias_parser_reads_common_translation_labels(self):
        aliases = search.extract_aliases_from_wikipedia_first_paragraph(
            "鈴芽之旅",
            "《鈴芽之旅》（日語：すずめの戸締まり，正式譯名：鈴芽之旅，常用譯名：鈴芽的門鎖、鈴芽戶締）是一部電影。",
        )

        self.assertIn("鈴芽之旅", aliases)
        self.assertIn("鈴芽的門鎖", aliases)

    def test_youtube_aliases_include_suzume_mainland_titles(self):
        aliases = search.build_youtube_work_aliases(
            {
                "display_title": "鈴芽之旅",
                "representative": {"title": "Suzume", "original_title": "すずめの戸締まり"},
                "related_sources": [],
            },
            "鈴芽之旅",
        )

        self.assertIn("鈴芽的門鎖", aliases)
        self.assertIn("鈴芽戶締", aliases)

    def test_youtube_query_terms_for_selected_second_season_require_season_marker(self):
        selected_option = {"display_title": "排球少年！！ 第二季", "season_number": 2}

        self.assertTrue(search.youtube_query_term_matches_selected_season("排球少年 第二季", selected_option))
        self.assertTrue(search.youtube_query_term_matches_selected_season("排球少年 第2季", selected_option))
        self.assertFalse(search.youtube_query_term_matches_selected_season("排球少年", selected_option))
        self.assertFalse(search.youtube_query_term_matches_selected_season("排球少年！！", selected_option))

    def test_youtube_matching_rejects_other_quoted_titles_containing_short_alias(self):
        aliases = ["你的名字。", "你的名字", "君の名は。"]

        self.assertFalse(
            search.is_youtube_video_related_to_work(
                "一口氣看完《當惡魔呼喊你的名字》，你願意出賣靈魂換取願望嗎",
                aliases,
            )
        )
        self.assertFalse(
            search.is_youtube_video_related_to_work(
                "34分鐘帶你看完奇幻驚悚懸疑西班牙爽劇《告訴我你的名字》完整版！",
                aliases,
            )
        )
        self.assertFalse(
            search.is_youtube_video_related_to_work(
                "【請以你的名字呼喚我】全方位解讀少年甜茶的初戀小事",
                aliases,
            )
        )

    def test_youtube_matching_accepts_exact_short_quoted_title(self):
        aliases = ["你的名字。", "你的名字", "君の名は。"]

        self.assertTrue(
            search.is_youtube_video_related_to_work(
                "鄉下巫女和都市帥哥交換身體！一口氣看完《你的名字》合集！",
                aliases,
            )
        )

    def test_youtube_matching_requires_subtitle_for_sequel_work(self):
        aliases = ["阿凡達：水之道", "阿凡達2", "阿凡达2", "阿凡達"]

        self.assertFalse(
            search.is_youtube_video_related_to_work(
                "2部《阿凡达》一次看完！人類成反派、外星拆遷熱血開戰！",
                aliases,
            )
        )
        self.assertTrue(
            search.is_youtube_video_related_to_work(
                "科幻史詩巨製《阿凡達2：水之道》，視覺特效勁爆炸裂，看三遍都不過癮！",
                aliases,
            )
        )

    def test_candidate_aliases_are_used_for_matching(self):
        item = {
            "title": "Jujutsu Kaisen",
            "original_title": "呪術廻戦",
            "aliases": ["咒術迴戰", "咒術"],
        }

        score = search.score_texts_against_keyword(
            search.get_item_match_texts(item),
            "咒術",
        )

        self.assertGreaterEqual(score, 1)

    def test_filter_relevant_results_checks_aliases(self):
        results = [
            {
                "title": "Jujutsu Kaisen",
                "original_title": "呪術廻戦",
                "aliases": ["咒術迴戰", "咒術"],
            }
        ]

        filtered = search.filter_relevant_results(results, ["咒術"], min_score=0.35)

        self.assertEqual(len(filtered), 1)
        self.assertGreaterEqual(filtered[0]["match_score"], 1)

    def test_avatar_search_filters_unrelated_same_name_tv_results(self):
        results = [
            {
                "title": "Avatar",
                "original_title": "Avatar",
                "type": "電影",
                "source": "TMDB Movie",
                "origin_country": ["US"],
                "date": "2009-12-18",
            },
            {
                "title": "Avatars",
                "original_title": "Avatars",
                "type": "影集",
                "source": "TMDB TV",
                "origin_country": ["US"],
                "date": "2016-01-01",
            },
            {
                "title": "Avatar",
                "original_title": "Avatar",
                "type": "電影",
                "source": "TMDB Movie",
                "origin_country": ["IN"],
                "date": "2006-01-01",
            },
        ]

        filtered = search.filter_relevant_results(results, ["阿凡達", "Avatar"], min_score=0.35)

        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["date"], "2009-12-18")

    def test_short_numeric_keyword_does_not_overmatch_partial_titles(self):
        score = search.score_texts_against_keyword(["Puchi 86"], "86")

        self.assertLess(score, 0.35)

    def test_display_options_merge_anilist_and_tmdb_by_title_alias(self):
        results = [
            {
                "anilist_id": 1,
                "mal_id": 41457,
                "type": "動漫",
                "title": "86 Eighty-Six",
                "original_title": "86―エイティシックス―",
                "aliases": ["86－不存在的戰區"],
                "date": 2021,
                "source": "AniList",
                "match_score": 1.5,
                "rank_score": 100,
                "popularity": 1000,
            },
            {
                "tmdb_id": 999,
                "type": "動漫",
                "title": "86－不存在的戰區－",
                "original_title": "86―エイティシックス―",
                "aliases": ["86－不存在的戰區"],
                "date": 2021,
                "source": "TMDB TV",
                "match_score": 1.4,
                "rank_score": 90,
                "popularity": 900,
            },
        ]

        options = search.organize_display_options_by_rules(results, limit=10)

        self.assertEqual(len(options), 1)
        self.assertEqual(len(options[0]["related_sources"]), 2)
        self.assertEqual(options[0]["display_title"], "86－不存在的戰區")

    def test_anilist_search_filters_special_ova_ona_formats(self):
        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "data": {
                        "Page": {
                            "media": [
                                {
                                    "id": 1,
                                    "idMal": 1,
                                    "format": "SPECIAL",
                                    "title": {"romaji": "Big Mac to Suzume", "english": "", "native": "ビッグマック®と、すずめ！"},
                                    "synonyms": [],
                                    "description": "特別篇",
                                    "startDate": {"year": 2022},
                                    "episodes": 1,
                                    "season": None,
                                    "seasonYear": 2022,
                                    "averageScore": 66,
                                    "popularity": 100,
                                },
                                {
                                    "id": 2,
                                    "idMal": 2,
                                    "format": "OVA",
                                    "title": {"romaji": "Suzume OVA", "english": "", "native": "すずめ OVA"},
                                    "synonyms": [],
                                    "description": "OVA",
                                    "startDate": {"year": 2022},
                                    "episodes": 1,
                                    "season": None,
                                    "seasonYear": 2022,
                                    "averageScore": 66,
                                    "popularity": 100,
                                },
                                {
                                    "id": 3,
                                    "idMal": 3,
                                    "format": "ONA",
                                    "title": {"romaji": "Suzume ONA", "english": "", "native": "すずめ ONA"},
                                    "synonyms": [],
                                    "description": "ONA",
                                    "startDate": {"year": 2022},
                                    "episodes": 1,
                                    "season": None,
                                    "seasonYear": 2022,
                                    "averageScore": 66,
                                    "popularity": 100,
                                },
                                {
                                    "id": 4,
                                    "idMal": 4,
                                    "format": "MOVIE",
                                    "title": {"romaji": "Suzume no Tojimari", "english": "Suzume", "native": "すずめの戸締まり"},
                                    "synonyms": [],
                                    "description": "電影",
                                    "startDate": {"year": 2022},
                                    "episodes": 1,
                                    "season": None,
                                    "seasonYear": 2022,
                                    "averageScore": 80,
                                    "popularity": 1000,
                                },
                            ]
                        }
                    }
                }

        original_post = search.requests.post
        try:
            search.requests.post = lambda *args, **kwargs: FakeResponse()
            results = search.search_anime_anilist("すずめの戸締まり")
        finally:
            search.requests.post = original_post

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["title"], "Suzume")
        self.assertEqual(results[0]["anime_format"], "MOVIE")
        self.assertEqual(results[0]["type"], "電影")

    def test_tmdb_animation_movie_is_movie_not_anime(self):
        item = {"genre_ids": [16, 12]}

        self.assertEqual(search.get_work_type(item, "movie"), "電影")

    def test_tmdb_animation_tv_is_anime(self):
        item = {"genre_ids": [16, 18]}

        self.assertEqual(search.get_work_type(item, "tv"), "動漫")

    def test_anilist_movie_format_overrides_anime_type_in_menu(self):
        results = [
            {
                "anilist_id": 2,
                "mal_id": 2,
                "type": "動漫",
                "anime_format": "MOVIE",
                "title": "Suzume",
                "original_title": "すずめの戸締まり",
                "aliases": ["鈴芽之旅"],
                "date": 2022,
                "source": "AniList",
                "match_score": 1.5,
                "rank_score": 100,
                "popularity": 1000,
            }
        ]

        options = search.organize_display_options_by_rules(results, limit=10)

        self.assertEqual(options[0]["type"], "電影")

    def test_basic_intro_package_uses_effective_movie_type(self):
        option = {
            "display_title": "鈴芽之旅",
            "type": "電影",
            "representative": {
                "source": "AniList",
                "title": "Suzume",
                "type": "動漫",
                "anime_format": "MOVIE",
                "overview": "少女遇見神祕青年，踏上關閉災厄之門的旅程。",
            },
            "related_sources": [],
        }

        package = search.build_basic_intro_package_from_option(option)

        self.assertEqual(package["selected_work"]["type"], "電影")
        self.assertEqual(package["intro_source"]["type"], "電影")

    def test_display_title_normalizes_common_simplified_characters(self):
        title = search.preferred_chinese_title(
            [{"title": "86 -不存在的战区-", "original_title": "86－エイティシックス－"}]
        )

        self.assertEqual(title, "86－不存在的戰區")

    def test_suzume_simplified_title_normalizes_to_traditional(self):
        self.assertEqual(search.normalize_common_title_text("铃芽之旅"), "鈴芽之旅")
        self.assertEqual(search.normalize_common_title_text("铃芽的门锁"), "鈴芽的門鎖")

    def test_menu_titles_normalize_common_simplified_words(self):
        self.assertEqual(search.normalize_common_title_text("呼唤你的名字"), "呼喚你的名字")
        self.assertEqual(search.normalize_common_title_text("当我呼唤你的名字"), "當我呼喚你的名字")
        self.assertEqual(search.normalize_common_title_text("公公，你的名字好难叫"), "公公，你的名字好難叫")
        self.assertEqual(
            search.normalize_common_title_text("神探大战：最后真相"),
            "神探大戰：最後真相",
        )
        self.assertEqual(
            search.normalize_common_title_text("来自深渊 烈日的黄金乡"),
            "來自深淵 烈日的黃金鄉",
        )
        self.assertEqual(
            search.normalize_common_title_text("间谍过家家"),
            "間諜過家家",
        )
        self.assertEqual(
            search.normalize_common_title_text("庆余年 第二季"),
            "慶餘年 第二季",
        )
        self.assertEqual(
            search.normalize_common_title_text("皇后与幕后玩家"),
            "皇后與幕後玩家",
        )
        self.assertEqual(
            search.normalize_common_title_text("阿凡達：深入潘朵拉"),
            "阿凡達：深入潘多拉",
        )

    def test_rezero_title_is_not_treated_as_traditional_when_simplified(self):
        title = "Re：从零开始的异世界生活"

        self.assertFalse(search.is_traditional_chinese_alias(title))
        self.assertEqual(search.normalize_common_title_text(title), "Re：從零開始的異世界生活")

    def test_gemini_busy_message_is_user_friendly(self):
        self.assertEqual(search.get_gemini_busy_message("503 UNAVAILABLE"), "Gemini 現在比較忙")
        self.assertEqual(search.get_gemini_busy_message("429 RESOURCE_EXHAUSTED"), "Gemini 目前請求量比較高")

    def test_wait_for_gemini_file_active_polls_until_active(self):
        class FakeFiles:
            def __init__(self):
                self.calls = 0

            def get(self, name):
                self.calls += 1
                if self.calls == 1:
                    return SimpleNamespace(name=name, state=SimpleNamespace(name="PROCESSING"))
                return SimpleNamespace(name=name, state=SimpleNamespace(name="ACTIVE"))

        original_client = search.gemini_client
        original_sleep = search.time.sleep
        fake_files = FakeFiles()
        search.gemini_client = SimpleNamespace(files=fake_files)
        search.time.sleep = lambda _: None
        try:
            uploaded = SimpleNamespace(name="files/audio", state=SimpleNamespace(name="PROCESSING"))
            with patch("builtins.print"):
                ready_file = search.wait_for_gemini_file_active(uploaded, max_wait_seconds=10, poll_seconds=1)
        finally:
            search.gemini_client = original_client
            search.time.sleep = original_sleep

        self.assertEqual(search.get_gemini_file_state_name(ready_file), "ACTIVE")
        self.assertEqual(fake_files.calls, 2)

    def test_low_quality_story_summary_rejects_creator_intro_jokes(self):
        text = (
            "完整劇情精華：\n"
            "據傳，世上的人可分為兩種，喜歡《86》的和還沒看過《86》的。"
            "共和國表面和平，但暗藏戰爭真相。"
        )

        self.assertTrue(search.is_low_quality_story_summary(text))

    def test_low_quality_story_summary_accepts_concrete_plot(self):
        text = (
            "完整劇情精華：\n"
            "聖馬格諾利亞共和國對外宣稱戰爭由無人機進行，實際上卻把第86區居民送上前線。"
            "蕾娜接手先鋒戰隊後，逐漸理解前線士兵面對的制度壓迫，也開始和辛等隊員建立聯繫。"
            "隨著任務推進，她發現共和國並不打算讓他們活著回來，雙方只能在戰場與體制夾縫中尋找出路。"
            "先鋒戰隊一次又一次承受高風險任務，隊員在戰鬥中失去同伴，也把死者的名字與記憶留給仍活著的人。"
            "蕾娜原本只能透過通訊指揮他們，後來開始主動調查軍方隱瞞的真相，並試著用自己的權限支援前線。"
            "辛則背負著與哥哥有關的執念，在戰場上追尋亡靈般的聲音，直到他必須面對這場戰爭真正殘酷的代價。"
        )

        self.assertFalse(search.is_low_quality_story_summary(text))

    def test_time_distribution_instruction_uses_seven_ranges(self):
        instruction = search.build_summary_time_distribution_instruction(42 * 60 + 55)

        self.assertIn("第 1 段：約整理影片進度 0% 到 14%", instruction)
        self.assertIn("第 7 段：約整理影片進度 86% 到 100%", instruction)
        self.assertIn("42:55", instruction)

    def test_clean_story_summary_removes_duplicate_source_blocks(self):
        text = (
            "參考資料來源：\n"
            "1. A\n\n"
            "完整劇情精華：\n"
            "第一版內容。\n\n"
            "參考資料來源：\n"
            "1. A\n\n"
            "完整劇情精華：\n"
            "第二版內容。"
        )

        cleaned = search.clean_story_summary_text(text)

        self.assertIn("第一版內容", cleaned)
        self.assertNotIn("第二版內容", cleaned)

    def test_story_summary_style_instruction_keeps_video_terms_for_86(self):
        instruction = search.build_story_summary_style_instruction("86－不存在的戰區")

        self.assertIn("白系種", instruction)
        self.assertIn("不要改寫成「阿爾巴人」", instruction)
        self.assertIn("每段至少整理 2 到 4 個具體事件", instruction)

    def test_normalize_story_summary_terms_for_86(self):
        text = "阿爾巴人稱86區戰士為豬羅，先鋒部隊被派上前線。"

        normalized = search.normalize_story_summary_terms(text, "86－不存在的戰區")

        self.assertEqual(normalized, "白系種稱86區戰士為豬玀，先鋒戰隊被派上前線。")

    def test_normalize_story_summary_terms_for_haikyuu_first_season(self):
        text = "烏野在全國高中聯賽中挑戰包含大地、月島螢和山口忠的三年級生隊伍。"

        normalized = search.normalize_story_summary_terms(text, "排球少年！！")

        self.assertIn("IH 預賽", normalized)
        self.assertIn("對手隊伍", normalized)
        self.assertNotIn("全國高中聯賽", normalized)
        self.assertNotIn("三年級生隊伍", normalized)

    def test_normalize_story_summary_terms_for_haikyuu_second_season(self):
        text = (
            "在全國高中綜合體育大會預賽預賽（Interhigh）敗北後，烏野前往東京參加音駒訓練營。"
            "烏野回到關東進行新技能的強化練習，並在預賽中迎戰約戰已久的條善寺高中。"
            "青葉城西雖有身高出眾的新舉球員黃金川，但其缺乏經驗，最終青葉城西靠著王牌的強勁扣球獲勝。"
        )

        normalized = search.normalize_story_summary_terms(text, "排球少年！！ 第二季")

        self.assertIn("全國高中綜合體育大會預賽", normalized)
        self.assertIn("由音駒等隊伍共同參與的合宿", normalized)
        self.assertIn("回到宮城", normalized)
        self.assertIn("打法自由奔放的條善寺高中", normalized)
        self.assertIn("伊達工業雖有身高出眾的新舉球員黃金川", normalized)
        self.assertNotIn("預賽預賽", normalized)
        self.assertNotIn("回到關東", normalized)
        self.assertNotIn("青葉城西雖有身高出眾的新舉球員黃金川", normalized)

    def test_anime_part_two_is_not_labeled_as_second_season(self):
        option = {
            "display_title": "86－不存在的戰區－ 第二季",
            "representative": {
                "title": "86 Eighty-Six Part 2",
                "original_title": "86－エイティシックス－ 第2クール",
                "type": "動漫",
            },
            "related_sources": [],
        }

        title = search.fix_mistranslated_anime_cour_title(option["display_title"], option)

        self.assertEqual(title, "86－不存在的戰區－ 第二期")

    def test_english_part_two_title_becomes_second_cour(self):
        title = search.normalize_anime_cour_title("86 Eighty-Six Part 2")

        self.assertEqual(title, "86 Eighty-Six 第二期")

    def test_cour_option_collapses_into_main_option(self):
        options = [
            {
                "display_title": "86－不存在的戰區",
                "representative": {"title": "86 Eighty-Six", "type": "動漫", "date": 2021},
                "related_sources": [{"title": "86 Eighty-Six", "type": "動漫"}],
            },
            {
                "display_title": "86－不存在的戰區－ 第二季",
                "representative": {
                    "title": "86 Eighty-Six Part 2",
                    "original_title": "86－エイティシックス－ 第2クール",
                    "type": "動漫",
                    "date": 2021,
                },
                "related_sources": [
                    {
                        "title": "86 Eighty-Six Part 2",
                        "original_title": "86－エイティシックス－ 第2クール",
                        "type": "動漫",
                    }
                ],
            },
        ]

        collapsed = search.collapse_cour_options_into_main(options)

        self.assertEqual(len(collapsed), 1)
        self.assertEqual(collapsed[0]["display_title"], "86－不存在的戰區")
        self.assertEqual(len(collapsed[0]["related_sources"]), 3)

    def test_english_86_cour_option_collapses_into_chinese_main_option(self):
        options = [
            {
                "display_title": "86－不存在的戰區",
                "representative": {"title": "86－不存在的戰區", "type": "動漫", "date": 2021},
                "related_sources": [],
            },
            {
                "display_title": "86 Eighty-Six 第二期",
                "representative": {"title": "86 Eighty-Six Part 2", "type": "動漫", "date": 2021},
                "related_sources": [{"title": "86 Eighty-Six Part 2", "type": "動漫"}],
            },
        ]

        collapsed = search.collapse_cour_options_into_main(options)

        self.assertEqual(len(collapsed), 1)
        self.assertEqual(collapsed[0]["display_title"], "86－不存在的戰區")

    def test_jujutsu_second_cour_does_not_collapse_into_first_season(self):
        options = [
            {
                "display_title": "咒術迴戰",
                "type": "動漫",
                "season_number": 1,
                "representative": {"title": "咒術迴戰", "type": "動漫", "date": 2020},
                "related_sources": [],
            },
            {
                "display_title": "咒術迴戰 第2期",
                "type": "動漫",
                "representative": {"title": "咒術迴戰 第2期", "type": "動漫", "date": 2023},
                "related_sources": [],
            },
        ]

        collapsed = search.collapse_cour_options_into_main(options)

        self.assertEqual(len(collapsed), 2)
        self.assertEqual(collapsed[1]["display_title"], "咒術迴戰 第2期")

    def test_movie_collection_entry_is_replaced_by_parts(self):
        option = {
            "display_title": "咒術迴戰（系列）",
            "type": "電影",
            "representative": {"title": "咒術迴戰（系列）", "type": "電影"},
            "related_sources": [],
        }
        original = search.expand_movie_option_to_collection
        try:
            search.expand_movie_option_to_collection = lambda _: [
                {
                    "display_title": "劇場版 咒術迴戰 0",
                    "type": "電影",
                    "representative": {"title": "劇場版 咒術迴戰 0", "type": "電影"},
                    "related_sources": [],
                }
            ]

            expanded = search.expand_display_options_with_seasons_and_collections([option], max_options=10)
        finally:
            search.expand_movie_option_to_collection = original

        self.assertEqual(len(expanded), 1)
        self.assertEqual(expanded[0]["display_title"], "劇場版 咒術迴戰 0")

    def test_future_release_options_are_filtered_from_menu(self):
        options = [
            {
                "display_title": "阿凡達：水之道",
                "type": "電影",
                "representative": {"title": "阿凡達：水之道", "type": "電影", "date": "2022-12-16"},
                "related_sources": [],
            },
            {
                "display_title": "阿凡達4",
                "type": "電影",
                "representative": {"title": "阿凡達4", "type": "電影", "date": "2029-12-21"},
                "related_sources": [],
            },
            {
                "display_title": "阿凡達 五",
                "type": "電影",
                "representative": {"title": "阿凡達 五", "type": "電影", "date": "2031"},
                "related_sources": [],
            },
        ]

        expanded = search.expand_display_options_with_seasons_and_collections(options, max_options=10)

        self.assertEqual([option["display_title"] for option in expanded], ["阿凡達：水之道"])

    def test_known_unreleased_undated_movie_is_filtered_from_menu(self):
        options = [
            {
                "display_title": "劇場版 排球少年!! 垃圾場的決戰",
                "type": "電影",
                "representative": {"title": "劇場版 排球少年!! 垃圾場的決戰", "type": "電影", "date": "2024-02-16"},
                "related_sources": [],
            },
            {
                "display_title": "劇場版 排球少年!! VS 小巨人",
                "type": "電影",
                "representative": {"title": "劇場版 排球少年!! VS 小巨人", "type": "電影", "date": ""},
                "related_sources": [],
            },
            {
                "display_title": "劇場版 排球少年!! 對戰 小巨人",
                "type": "電影",
                "representative": {"title": "劇場版 排球少年!! 對戰 小巨人", "type": "電影", "date": ""},
                "related_sources": [],
            },
        ]

        expanded = search.expand_display_options_with_seasons_and_collections(options, max_options=10)

        self.assertEqual([option["display_title"] for option in expanded], ["劇場版 排球少年!! 垃圾場的決戰"])

    def test_future_release_date_detection(self):
        today = search.date(2026, 6, 2)

        self.assertTrue(search.is_future_release_date("2029-12-21", today=today))
        self.assertTrue(search.is_future_release_date("2031", today=today))
        self.assertFalse(search.is_future_release_date("2022-12-16", today=today))
        self.assertFalse(search.is_future_release_date("2026", today=today))

    def test_stage_or_live_movie_items_are_filtered(self):
        self.assertTrue(search.is_stage_or_live_movie_item({
            "title": "舞台「呪術廻戦」",
            "original_title": "舞台「呪術廻戦」",
        }))
        self.assertTrue(search.is_stage_or_live_movie_item({
            "title": "舞台「呪術廻戦 0」WITH LIVE BAND",
            "original_title": "Stage Jujutsu Kaisen 0 WITH LIVE BAND",
        }))
        self.assertTrue(search.is_stage_or_live_movie_item({
            "title": "咒術迴戰：The Real 4-D — 循環鐘樓",
            "original_title": "Jujutsu Kaisen: The Real 4-D",
        }))
        self.assertFalse(search.is_stage_or_live_movie_item({
            "title": "劇場版 咒術迴戰 0",
            "original_title": "劇場版 呪術廻戦 0",
        }))

    def test_known_work_search_filters_unrelated_japanese_results(self):
        results = [
            {
                "title": "猿蟹合戰",
                "original_title": "猿蟹合戦",
                "aliases": [],
            },
            {
                "title": "呪術廻戦",
                "original_title": "呪術廻戦",
                "aliases": ["Jujutsu Kaisen"],
            },
        ]

        filtered = search.filter_relevant_results(results, ["咒術迴戰", "Jujutsu Kaisen", "呪術廻戦"])

        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["title"], "呪術廻戦")

    def test_japanese_jujutsu_title_normalizes_to_chinese_display(self):
        self.assertEqual(search.normalize_common_title_text("呪術廻戦"), "咒術迴戰")
        self.assertEqual(search.normalize_common_title_text("呪術廻戦 0"), "咒術迴戰 0")

    def test_search_keywords_keep_japanese_original_title(self):
        keywords = []

        search.add_keyword_once(keywords, "咒術迴戰")
        search.add_keyword_once(keywords, "呪術廻戦")

        self.assertEqual(keywords, ["咒術迴戰", "呪術廻戦"])

    def test_wikipedia_alias_parser_accepts_japanese_label(self):
        aliases = search.extract_aliases_from_wikipedia_first_paragraph(
            "咒術迴戰",
            "《咒術迴戰》（日文：呪術廻戦，英文：Jujutsu Kaisen）是日本漫畫作品。",
        )

        self.assertIn("呪術廻戦", aliases)
        self.assertIn("Jujutsu Kaisen", aliases)

    def test_movie_collection_entry_without_parts_is_removed(self):
        option = {
            "display_title": "咒術迴戰（系列）",
            "type": "電影",
            "representative": {"title": "咒術迴戰（系列）", "type": "電影"},
            "related_sources": [],
        }
        original = search.expand_movie_option_to_collection
        try:
            search.expand_movie_option_to_collection = lambda _: []
            expanded = search.expand_display_options_with_seasons_and_collections([option], max_options=10)
        finally:
            search.expand_movie_option_to_collection = original

        self.assertEqual(expanded, [])

    def test_known_anime_season_metadata_marks_jujutsu_first_season(self):
        option = {
            "display_title": "咒術迴戰",
            "type": "動漫",
            "representative": {"title": "咒術迴戰", "type": "動漫"},
            "related_sources": [],
        }

        search.apply_known_anime_season_metadata(option)

        self.assertEqual(option["season_number"], 1)
        self.assertEqual(option["known_total_seasons"], 4)
        self.assertEqual(option["episode_count"], 24)
        self.assertEqual(option["display_title"], "咒術迴戰")
        self.assertEqual(option["season_display_title"], "咒術迴戰（第1季）")
        self.assertEqual(search.get_option_display_note(option), "動漫｜第1季")

    def test_known_anime_season_metadata_marks_jujutsu_culling_game(self):
        option = {
            "display_title": "咒術迴戰 死滅回游 前編",
            "type": "動漫",
            "representative": {"title": "咒術迴戰 死滅回游 前編", "type": "動漫"},
            "related_sources": [],
        }

        search.apply_known_anime_season_metadata(option)

        self.assertEqual(option["season_number"], 3)
        self.assertEqual(option["known_total_seasons"], 4)
        self.assertEqual(option["display_title"], "咒術迴戰 死滅回游 前編")
        self.assertEqual(option["season_display_title"], "咒術迴戰 死滅迴游 前篇")
        self.assertEqual(search.get_option_display_note(option), "動漫｜第3季")

    def test_known_anime_season_metadata_marks_haikyuu_shiratorizawa_as_third_season(self):
        option = {
            "display_title": "排球少年!! 烏野高校 VS 白鳥澤學園高校",
            "type": "動漫",
            "representative": {
                "title": "ハイキュー!! 烏野高校 VS 白鳥沢学園高校",
                "type": "動漫",
                "date": "2014-04-06",
            },
            "related_sources": [],
        }

        search.apply_known_anime_season_metadata(option)

        self.assertEqual(option["display_title"], "排球少年！！ 烏野高校 VS 白鳥澤學園高校")
        self.assertEqual(option["season_number"], 3)
        self.assertEqual(option["episode_count"], 10)
        self.assertEqual(option["representative"]["date"], "2016-10-07")
        self.assertEqual(search.get_option_display_note(option), "動漫｜2016｜第3季")

    def test_known_anime_season_metadata_keeps_haikyuu_first_season_source_title(self):
        option = {
            "display_title": "ハイキュー!!",
            "type": "動漫",
            "representative": {"title": "ハイキュー!!", "type": "動漫", "date": "2014"},
            "related_sources": [],
        }

        search.apply_known_anime_season_metadata(option)

        self.assertEqual(option["display_title"], "排球少年！！")
        self.assertEqual(option["season_display_title"], "排球少年！！ 第一季")
        self.assertEqual(option["season_number"], 1)
        self.assertEqual(search.get_option_display_note(option), "動漫｜2014｜第1季")

    def test_menu_sort_corrects_haikyuu_shiratorizawa_before_display(self):
        options = [
            {
                "display_title": "排球少年!! 烏野高校 VS 白鳥澤學園高校",
                "type": "動漫",
                "representative": {
                    "title": "ハイキュー!! 烏野高校 VS 白鳥沢学園高校",
                    "type": "動漫",
                    "date": "2014-04-06",
                },
                "related_sources": [],
            },
            {
                "display_title": "排球少年！！ 第二季",
                "type": "動漫",
                "season_number": 2,
                "representative": {"title": "排球少年！！ 第二季", "type": "動漫"},
                "related_sources": [],
            },
        ]

        sorted_options = search.sort_display_options_for_menu(options)
        shiratorizawa = next(
            option for option in sorted_options
            if "白鳥澤" in option.get("display_title", "")
        )

        self.assertEqual(shiratorizawa["season_number"], 3)
        self.assertEqual(shiratorizawa["representative"]["date"], "2016-10-07")
        self.assertEqual(search.get_option_display_note(shiratorizawa), "動漫｜2016｜第3季")

    def test_menu_sort_dedupes_haikyuu_first_season_and_keeps_later_seasons(self):
        options = [
            {
                "display_title": "ハイキュー!!",
                "type": "動漫",
                "representative": {"title": "ハイキュー!!", "type": "動漫", "date": "2014-04-06"},
                "related_sources": [{"title": "排球少年", "type": "動漫", "aliases": ["排球少年"]}],
            },
            {
                "display_title": "Haikyuu!!",
                "type": "動漫",
                "representative": {"title": "Haikyuu!!", "type": "動漫", "date": "2014-04-06"},
                "related_sources": [{"title": "排球少年！！", "type": "動漫", "aliases": ["排球少年"]}],
            },
            {
                "display_title": "排球少年！！ 第二季",
                "type": "動漫",
                "representative": {"title": "Haikyu!! Second Season", "type": "動漫", "date": "2015-10-04"},
                "related_sources": [{"title": "排球少年", "type": "動漫", "aliases": ["排球少年"]}],
            },
            {
                "display_title": "ハイキュー!! 烏野高校 VS 白鳥沢学園高校",
                "type": "動漫",
                "representative": {"title": "ハイキュー!! 烏野高校 VS 白鳥沢学園高校", "type": "動漫", "date": "2014-04-06"},
                "related_sources": [{"title": "排球少年", "type": "動漫", "aliases": ["排球少年"]}],
            },
            {
                "display_title": "排球少年！！ 第四季",
                "type": "動漫",
                "representative": {"title": "Haikyu!! To The Top", "type": "動漫", "date": "2020-01-10"},
                "related_sources": [{"title": "排球少年", "type": "動漫", "aliases": ["排球少年"]}],
            },
        ]

        sorted_options = search.sort_display_options_for_menu(options)
        anime_options = [option for option in sorted_options if option.get("type") == "動漫"]
        labels = [f"{option['display_title']}（{search.get_option_display_note(option)}）" for option in anime_options]

        self.assertEqual(
            labels,
            [
                "排球少年！！（動漫｜2014｜第1季）",
                "排球少年！！ 第二季（動漫｜2015｜第2季）",
                "排球少年！！ 烏野高校 VS 白鳥澤學園高校（動漫｜2016｜第3季）",
                "排球少年！！ 第四季（動漫｜2020｜第4季）",
            ],
        )

    def test_known_anime_season_overrides_tmdb_counts(self):
        option = {
            "display_title": "咒術迴戰（第1季）",
            "type": "動漫",
            "season_number": 1,
            "known_total_seasons": 4,
            "episode_count": 24,
            "representative": {"title": "咒術迴戰", "type": "動漫"},
            "related_sources": [],
        }

        original_anilist = search.fetch_anilist_season_metadata_for_option
        try:
            search.fetch_anilist_season_metadata_for_option = lambda _: {}
            self.assertEqual(search.get_total_season_count_from_option(option), 4)
            self.assertEqual(search.get_episode_count_from_option(option), 24)
        finally:
            search.fetch_anilist_season_metadata_for_option = original_anilist

    def test_menu_sort_dedupes_spy_family_translated_seasons(self):
        options = [
            {
                "display_title": "SPY×FAMILY 間諜家家酒 Season 3",
                "type": "動漫",
                "season_number": 3,
                "representative": {"title": "SPY×FAMILY Season 3", "type": "動漫", "date": "2025-10-04"},
                "related_sources": [],
            },
            {
                "display_title": "SPY×FAMILY 間諜家家酒 第三季",
                "type": "動漫",
                "season_number": 3,
                "representative": {"title": "SPY×FAMILY Season 3", "type": "動漫", "date": "2025-10-04"},
                "related_sources": [],
            },
            {
                "display_title": "SPY×FAMILY 間諜家家酒 第二期",
                "type": "動漫",
                "season_number": 2,
                "representative": {"title": "SPY×FAMILY Season 2", "type": "動漫", "date": "2023-10-07"},
                "related_sources": [],
            },
            {
                "display_title": "SPYxFAMILY 間諜家家酒 第二季",
                "type": "動漫",
                "season_number": 2,
                "representative": {"title": "SPYxFAMILY Season 2", "type": "動漫", "date": "2023-10-07"},
                "related_sources": [],
            },
            {
                "display_title": "SPY×FAMILY 間諜家家酒 CODE：White",
                "type": "電影",
                "representative": {"title": "SPY×FAMILY CODE: White", "type": "電影", "date": "2023-12-22"},
                "related_sources": [],
            },
        ]

        sorted_options = search.sort_display_options_for_menu(options)
        anime_options = [option for option in sorted_options if option.get("type") == "動漫"]
        season_titles = {
            option.get("season_number"): option.get("display_title")
            for option in anime_options
        }

        self.assertEqual(len(anime_options), 2)
        self.assertEqual(season_titles[2], "SPY×FAMILY 間諜家家酒 第二期")
        self.assertEqual(season_titles[3], "SPY×FAMILY 間諜家家酒 第三季")
        self.assertEqual(
            [option.get("display_title") for option in sorted_options if option.get("type") == "電影"],
            ["SPY×FAMILY 間諜家家酒 CODE：White"],
        )

    def test_menu_inferred_seasons_override_single_tmdb_merged_count(self):
        options = [
            {
                "display_title": "Re：從零開始的異世界生活",
                "type": "動漫",
                "representative": {"title": "Re：從零開始的異世界生活", "type": "動漫", "source": "TMDB TV", "tmdb_id": 1},
                "related_sources": [],
            },
            {
                "display_title": "Re：從零開始的異世界生活 第2季",
                "type": "動漫",
                "representative": {"title": "Re：從零開始的異世界生活 第2季", "type": "動漫"},
                "related_sources": [],
            },
            {
                "display_title": "Re：從零開始的異世界生活 第3季",
                "type": "動漫",
                "representative": {"title": "Re：從零開始的異世界生活 第3季", "type": "動漫"},
                "related_sources": [],
            },
        ]

        inferred = search.infer_menu_season_metadata(options)
        first_option = inferred[0]
        original = search.get_tmdb_tv_seasons
        original_wiki = search.fetch_wikipedia_season_metadata_for_option
        original_anilist = search.fetch_anilist_season_metadata_for_option
        try:
            search.fetch_anilist_season_metadata_for_option = lambda _: {}
            search.fetch_wikipedia_season_metadata_for_option = lambda _: {}
            search.get_tmdb_tv_seasons = lambda _: [{"season_number": 1, "episode_count": 85}]
            self.assertEqual(search.get_total_season_count_from_option(first_option), 3)
            self.assertEqual(first_option["season_number"], 1)
            self.assertIsNone(search.get_tmdb_episode_count_from_option(first_option))
        finally:
            search.get_tmdb_tv_seasons = original
            search.fetch_wikipedia_season_metadata_for_option = original_wiki
            search.fetch_anilist_season_metadata_for_option = original_anilist

    def test_wikipedia_anime_season_metadata_parses_broadcast_table(self):
        text = """
播放期間
第1季：
2016年4月3日—9月18日
第2季前半部：
2020年7月8日—9月30日
第2季後半部：
2021年1月6日—3月24日
第3季襲擊篇：
2024年10月2日—11月20日
第3季反擊篇：
2025年2月5日—3月26日
第4季喪失篇：
2026年4月8日—
第4季奪還篇：
2026年8月12日—
話數
第1季：全25話
第2季：全25話
第3季：全16話
第4季：全19話預定
"""

        metadata = search.parse_wikipedia_anime_season_metadata(text)

        self.assertEqual(metadata["total_seasons"], 4)
        self.assertEqual(metadata["episodes_by_season"][1], 25)
        self.assertEqual(metadata["episodes_by_season"][4], 19)

    def test_wikipedia_season_metadata_overrides_tmdb_merged_rezero_count(self):
        option = {
            "display_title": "Re：從零開始的異世界生活",
            "type": "動漫",
            "season_number": 1,
            "representative": {"title": "Re：從零開始的異世界生活", "type": "動漫", "source": "TMDB TV", "tmdb_id": 1},
            "related_sources": [],
        }

        original_wiki = search.fetch_wikipedia_season_metadata_for_option
        original_tmdb = search.get_tmdb_tv_seasons
        original_anilist = search.fetch_anilist_season_metadata_for_option
        try:
            search.fetch_anilist_season_metadata_for_option = lambda _: {}
            search.fetch_wikipedia_season_metadata_for_option = lambda _: {
                "total_seasons": 4,
                "episodes_by_season": {1: 25, 2: 25, 3: 16, 4: 19},
            }
            search.get_tmdb_tv_seasons = lambda _: [{"season_number": 1, "episode_count": 85}]
            self.assertEqual(search.get_total_season_count_from_option(option), 4)
            self.assertEqual(search.get_episode_count_from_option(option), 25)
        finally:
            search.fetch_wikipedia_season_metadata_for_option = original_wiki
            search.get_tmdb_tv_seasons = original_tmdb
            search.fetch_anilist_season_metadata_for_option = original_anilist

    def test_tmdb_official_season_list_overrides_declared_total_with_specials(self):
        option = {
            "display_title": "非常律師禹英禑",
            "type": "影集",
            "known_total_seasons": 2,
            "representative": {
                "title": "非常律師禹英禑",
                "type": "影集",
                "source": "TMDB TV",
                "tmdb_id": 999,
                "known_total_seasons": 2,
            },
            "related_sources": [],
        }

        original_wiki = search.fetch_wikipedia_season_metadata_for_option
        original_tmdb = search.get_tmdb_tv_seasons
        original_anilist = search.fetch_anilist_season_metadata_for_option
        try:
            search.fetch_anilist_season_metadata_for_option = lambda _: {}
            search.fetch_wikipedia_season_metadata_for_option = lambda _: {}
            search.get_tmdb_tv_seasons = lambda _: [{"season_number": 1, "episode_count": 16}]

            self.assertEqual(search.get_total_season_count_from_option(option), 1)
        finally:
            search.fetch_wikipedia_season_metadata_for_option = original_wiki
            search.get_tmdb_tv_seasons = original_tmdb
            search.fetch_anilist_season_metadata_for_option = original_anilist

    def test_live_action_series_does_not_use_anime_wikipedia_season_metadata(self):
        option = {
            "display_title": "測試真人劇",
            "type": "影集",
            "representative": {
                "title": "測試真人劇",
                "type": "影集",
                "source": "TMDB TV",
                "tmdb_id": 321,
            },
            "related_sources": [],
        }

        original_tmdb = search.get_tmdb_tv_seasons
        try:
            search.get_tmdb_tv_seasons = lambda _: [{"season_number": 1, "episode_count": 16}]

            self.assertEqual(search.fetch_wikipedia_season_metadata_for_option(option), {})
            self.assertEqual(search.fetch_anilist_season_metadata_for_option(option), {})
            self.assertEqual(search.get_total_season_count_from_option(option), 1)
        finally:
            search.get_tmdb_tv_seasons = original_tmdb

    def test_anilist_episode_count_takes_priority_over_wikipedia_and_tmdb(self):
        option = {
            "display_title": "Re：從零開始的異世界生活",
            "type": "動漫",
            "season_number": 1,
            "representative": {"title": "Re：從零開始的異世界生活", "type": "動漫", "source": "AniList", "episode_count": 25},
            "related_sources": [
                {"title": "Re：從零開始的異世界生活", "type": "動漫", "source": "TMDB TV", "tmdb_id": 1},
            ],
        }

        original_wiki = search.fetch_wikipedia_season_metadata_for_option
        original_tmdb = search.get_tmdb_tv_seasons
        original_anilist = search.fetch_anilist_season_metadata_for_option
        try:
            search.fetch_anilist_season_metadata_for_option = lambda _: {}
            search.fetch_wikipedia_season_metadata_for_option = lambda _: {
                "total_seasons": 4,
                "episodes_by_season": {1: 99},
            }
            search.get_tmdb_tv_seasons = lambda _: [{"season_number": 1, "episode_count": 85}]
            self.assertEqual(search.get_episode_count_from_option(option), 25)
        finally:
            search.fetch_wikipedia_season_metadata_for_option = original_wiki
            search.get_tmdb_tv_seasons = original_tmdb
            search.fetch_anilist_season_metadata_for_option = original_anilist

    def test_anime_does_not_use_tmdb_episode_count_before_anilist_lookup(self):
        option = {
            "display_title": "測試動畫",
            "type": "動漫",
            "season_number": 1,
            "episode_count": 85,
            "representative": {"title": "測試動畫", "type": "動漫", "source": "TMDB TV", "tmdb_id": 1},
            "related_sources": [],
        }

        original_anilist = search.fetch_anilist_season_metadata_for_option
        original_wiki = search.fetch_wikipedia_season_metadata_for_option
        original_tmdb = search.get_tmdb_tv_seasons
        try:
            search.fetch_anilist_season_metadata_for_option = lambda _: {"episodes_by_season": {1: 12}}
            search.fetch_wikipedia_season_metadata_for_option = lambda _: {"episodes_by_season": {1: 24}}
            search.get_tmdb_tv_seasons = lambda _: [{"season_number": 1, "episode_count": 85}]
            self.assertEqual(search.get_episode_count_from_option(option), 12)
        finally:
            search.fetch_anilist_season_metadata_for_option = original_anilist
            search.fetch_wikipedia_season_metadata_for_option = original_wiki
            search.get_tmdb_tv_seasons = original_tmdb

    def test_basic_intro_package_prefers_anilist(self):
        option = {
            "display_title": "測試動畫",
            "type": "動漫",
            "representative": {"source": "TMDB TV", "title": "測試動畫", "type": "動漫", "overview": "TMDB 簡介"},
            "related_sources": [
                {"source": "AniList", "title": "測試動畫", "type": "動漫", "overview": "AniList 簡介", "rank_score": 10},
                {"source": "TMDB TV", "title": "測試動畫", "type": "動漫", "overview": "TMDB 簡介", "rank_score": 20},
            ],
        }

        package = search.build_basic_intro_package_from_option(option)

        self.assertEqual(package["intro_source"]["source_priority"], "AniList")
        self.assertEqual(package["intro_source"]["overview"], "AniList 簡介")

    def test_basic_intro_package_requeries_anilist_for_selected_anime_season(self):
        option = {
            "display_title": "排球少年！！ 第二季",
            "type": "動漫",
            "season_number": 2,
            "representative": {
                "source": "AniList",
                "title": "HAIKYU!!",
                "original_title": "ハイキュー!!",
                "type": "動漫",
                "overview": "日向看到小巨人後開始嚮往排球，升上烏野後與影山重逢。",
                "rank_score": 100,
            },
            "related_sources": [],
        }

        def fake_search_anime_anilist(query):
            if "Second Season" in query or "セカンドシーズン" in query or "第二季" in query:
                return [{
                    "source": "AniList",
                    "title": "Haikyu!! Second Season",
                    "original_title": "ハイキュー!! セカンドシーズン",
                    "type": "動漫",
                    "overview": "Following their participation at the Inter-High, Karasuno joins training camps and prepares for the Spring High.",
                    "aliases": ["Haikyu!! Second Season", "ハイキュー!! セカンドシーズン"],
                    "rank_score": 1,
                }]
            return [{
                "source": "AniList",
                "title": "HAIKYU!!",
                "original_title": "ハイキュー!!",
                "type": "動漫",
                "overview": "日向看到小巨人後開始嚮往排球。",
                "aliases": ["Haikyu!!"],
                "rank_score": 100,
            }]

        with patch.object(search, "search_anime_anilist", side_effect=fake_search_anime_anilist):
            package = search.build_basic_intro_package_from_option(option)

        self.assertEqual(package["intro_source"]["source_priority"], "AniList")
        self.assertEqual(package["intro_source"]["title"], "Haikyu!! Second Season")
        self.assertIn("Spring High", package["intro_source"]["overview"])
        self.assertNotIn("小巨人", package["intro_source"]["overview"])

    def test_basic_intro_package_skips_generic_anilist_season_placeholder(self):
        option = {
            "display_title": "葬送的芙莉蓮 第二季",
            "type": "動漫",
            "season_number": 2,
            "representative": {
                "source": "AniList",
                "title": "Frieren: Beyond Journey’s End Season 2",
                "original_title": "葬送のフリーレン 第2期",
                "type": "動漫",
                "overview": "The second season of Sousou no Frieren.",
                "rank_score": 100,
            },
            "related_sources": [],
        }

        with patch.object(search, "search_anime_anilist", return_value=[option["representative"]]), \
             patch.object(search, "build_wikipedia_intro_package", return_value={
                 "wikipedia_title": "葬送的芙莉蓮",
                 "wikipedia_text": "芙莉蓮在勇者一行結束旅程後，重新踏上理解人類與魔法意義的旅途。",
                 "source_mode": "主條目第2季劇情段落",
                 "selected_season_number": 2,
             }):
            package = search.build_basic_intro_package_from_option(option)

        self.assertEqual(package["intro_source"]["source_priority"], "Wikipedia")
        self.assertIn("重新踏上", package["intro_source"]["overview"])
        self.assertNotIn("The second season", package["intro_source"]["overview"])

    def test_database_fallback_warns_instead_of_using_anilist_when_youtube_unavailable(self):
        option = {
            "display_title": "測試動畫",
            "type": "動漫",
            "representative": {"source": "TMDB TV", "title": "測試動畫", "type": "動漫", "overview": "TMDB 簡介"},
            "related_sources": [
                {"source": "AniList", "title": "測試動畫", "type": "動漫", "overview": "AniList 劇情資料", "rank_score": 10},
                {"source": "TMDB TV", "title": "測試動畫", "type": "動漫", "overview": "TMDB 簡介", "rank_score": 20},
            ],
        }
        original_genai = search.genai
        original_client = search.gemini_client
        try:
            search.genai = None
            search.gemini_client = None
            with patch.object(search, "build_official_episode_story_package", return_value=None), \
                 patch.object(search, "build_wikipedia_episode_story_package", return_value=None), \
                 patch.object(search, "build_fandom_episode_story_package", return_value=None):
                message = search.generate_story_summary_from_database_sources(option, [])
        finally:
            search.genai = original_genai
            search.gemini_client = original_client

        self.assertEqual(message, search.no_complete_story_info_message())
        self.assertNotIn("AniList 劇情資料", message)

    def test_no_complete_story_info_message_is_short(self):
        self.assertEqual(
            search.no_complete_story_info_message(),
            "目前沒有找到這部作品足夠完整的劇情資料，因此暫時無法生成完整劇情精華。",
        )

    def test_wikipedia_episode_package_takes_priority_over_fandom(self):
        wikipedia_package = {
            "source_name": "Wikipedia Episode List",
            "source_url": "https://en.wikipedia.org/wiki/List_of_Test_episodes",
            "work_title": "測試動畫",
            "expected_episode_count": 25,
            "episodes": [
                {"episode_number": index, "title": f"Wiki {index}", "story_text": f"Wikipedia 第 {index} 集劇情資料"}
                for index in range(1, 25)
            ],
        }
        fandom_package = {
            "source_name": "Fandom Episode Guide",
            "source_url": "https://test.fandom.com/wiki/Episode_Guide",
            "work_title": "測試動畫",
            "expected_episode_count": 25,
            "episodes": [
                {"episode_number": index, "title": f"Fandom {index}", "story_text": f"Fandom 第 {index} 集劇情資料"}
                for index in range(1, 26)
            ],
        }
        original_genai = search.genai
        original_client = search.gemini_client
        try:
            search.genai = None
            search.gemini_client = None
            with patch.object(search, "build_official_episode_story_package", return_value=None), \
                 patch.object(search, "build_wikipedia_episode_story_package", return_value=wikipedia_package), \
                 patch.object(search, "build_fandom_episode_story_package", return_value=fandom_package):
                text = search.generate_story_summary_from_database_sources({"display_title": "測試動畫"}, [])
        finally:
            search.genai = original_genai
            search.gemini_client = original_client

        self.assertIn("Wikipedia Episode List", text)
        self.assertIn("Wikipedia 第 1 集劇情資料", text)
        self.assertNotIn("Fandom Episode Guide", text)

    def test_fandom_episode_list_links_and_plot_sections_are_parsed(self):
        anime_html = """
        <div class="mw-parser-output">
          <h2>Episode List[]</h2>
          <table>
            <tr><td>1</td><td><a href="/wiki/Episode_1">Undertaker</a></td></tr>
            <tr><td>2</td><td><a href="/wiki/Episode_2">Spearhead</a></td></tr>
          </table>
          <h2>Main Staff[]</h2>
        </div>
        """
        episode_html = """
        <div class="mw-parser-output">
          <h2>Synopsis[]</h2>
          <p>這是簡介。</p>
          <h2>Plot[]</h2>
          <p>共和國與帝國交戰，無人機戰爭背後藏著人類駕駛的真相。</p>
          <p>蕾娜被任命為先鋒戰隊的管制指揮官。</p>
          <h2>Appearances[]</h2>
        </div>
        """

        anime_soup = search.BeautifulSoup(anime_html, "html.parser")
        episode_soup = search.BeautifulSoup(episode_html, "html.parser")
        links = search.extract_fandom_episode_links("https://86-eighty-six.fandom.com/wiki/Anime", anime_soup)
        plot = search.extract_fandom_section_text(episode_soup, ["Plot"])

        self.assertEqual(len(links), 2)
        self.assertEqual(links[0]["url"], "https://86-eighty-six.fandom.com/wiki/Episode_1")
        self.assertIn("蕾娜被任命", plot)

    def test_wikipedia_episode_rows_parse_tables_under_episode_plot_heading(self):
        html = """
        <div class="mw-parser-output">
          <h2>分集劇情[]</h2>
          <table>
            <tr><th>Case</th><th>標題</th><th>導演</th><th>編劇</th><th>首播日期</th></tr>
            <tr><td>1</td><td>非常律師禹英禑</td><td>劉仁植</td><td>文智媛</td><td>2022年6月29日</td></tr>
            <tr><td colspan="5">禹英禑自首爾大學法學院畢業，成為韓國首位自閉症律師，來到汪洋律師事務所任職，並接下第一樁案件。</td></tr>
            <tr><td>2</td><td>滑落的婚紗</td><td>劉仁植</td><td>文智媛</td><td>2022年6月30日</td></tr>
            <tr><td colspan="5">企業家千金在婚禮上遭遇婚紗意外，英禑與同事調查飯店責任，也逐漸理解案件背後的感情與利益衝突。</td></tr>
          </table>
        </div>
        """

        soup = search.BeautifulSoup(html, "html.parser")
        rows = episode_summary_finder.extract_wikipedia_episode_rows(
            "https://zh.wikipedia.org/wiki/test",
            soup,
            max_episodes=10,
        )

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["episode_number"], 1)
        self.assertEqual(rows[0]["title"], "非常律師禹英禑")
        self.assertIn("第一樁案件", rows[0]["summary"])

    def test_basic_intro_package_falls_back_to_tmdb(self):
        option = {
            "display_title": "測試影集",
            "type": "影集",
            "representative": {"source": "TMDB TV", "title": "測試影集", "type": "影集", "overview": "TMDB 簡介"},
            "related_sources": [
                {"source": "AniList", "title": "測試影集", "type": "動漫", "overview": ""},
                {"source": "TMDB TV", "title": "測試影集", "type": "影集", "overview": "TMDB 簡介", "rank_score": 20},
            ],
        }
        original = search.build_wikipedia_intro_package
        try:
            search.build_wikipedia_intro_package = lambda package: {"wikipedia_text": ""}
            package = search.build_basic_intro_package_from_option(option)
        finally:
            search.build_wikipedia_intro_package = original

        self.assertEqual(package["intro_source"]["source_priority"], "TMDB")
        self.assertEqual(package["intro_source"]["overview"], "TMDB 簡介")

    def test_manual_basic_intro_takes_priority(self):
        original_get_manual = search.answer_cache.get_manual_answer
        try:
            search.answer_cache.get_manual_answer = lambda answer_type, work_title, season_number=None: (
                "手動第一則" if answer_type == "basic_intro" and work_title == "也平凡" else None
            )

            result = search.generate_basic_intro_by_gemini({
                "selected_work": {"display_title": "也平凡", "title": "也平凡"},
                "intro_source": {"overview": "自動資料"},
            })
        finally:
            search.answer_cache.get_manual_answer = original_get_manual

        self.assertEqual(result, "手動第一則")

    def test_manual_story_summary_takes_priority(self):
        original_get_manual = search.answer_cache.get_manual_answer
        try:
            search.answer_cache.get_manual_answer = lambda answer_type, work_title, season_number=None: (
                "手動第二則" if answer_type == "story_summary" and work_title == "也平凡" else None
            )

            result = search.generate_second_message_story(
                {"display_title": "也平凡", "type": "影集", "representative": {"type": "影集"}},
                "第一則介紹",
            )
        finally:
            search.answer_cache.get_manual_answer = original_get_manual

        self.assertEqual(result, "手動第二則")

    def test_basic_intro_prompt_limits_quote_overuse(self):
        original_get_manual = search.answer_cache.get_manual_answer
        original_genai = search.genai
        original_client = search.gemini_client
        original_generate = search.generate_gemini_content_with_retry
        captured = {}
        try:
            search.answer_cache.get_manual_answer = lambda *args, **kwargs: None
            search.genai = object()
            search.gemini_client = object()

            def fake_generate(**kwargs):
                captured["contents"] = kwargs.get("contents", "")
                return SimpleNamespace(text="作品名稱:測試\n類型：動漫\n日期：2024\n評分：8\n\n作品介紹：\n測試內容")

            search.generate_gemini_content_with_retry = fake_generate
            search.generate_basic_intro_by_gemini({
                "selected_work": {"display_title": "測試", "title": "測試"},
                "intro_source": {"overview": "測試資料"},
            })
        finally:
            search.answer_cache.get_manual_answer = original_get_manual
            search.genai = original_genai
            search.gemini_client = original_client
            search.generate_gemini_content_with_retry = original_generate

        self.assertIn("不要濫用括號", captured["contents"])
        self.assertIn("一般名詞", captured["contents"])
        self.assertIn("第一則禁止劇透", captured["contents"])
        self.assertIn("一個自然段", captured["contents"])

    def test_basic_intro_cache_ignores_score_and_overview_drift(self):
        old_payload = {
            "selected_work": {
                "display_title": "Haikyu!! Season 1",
                "title": "Haikyu!!",
                "original_title": "ハイキュー!!",
                "type": "動漫",
                "date": "2014-04-06",
                "source": "TMDB TV",
                "season_number": 1,
                "score": 8.6,
                "episode_count": 25,
            },
            "intro_source": {
                "source": "AniList",
                "title": "HAIKYU!!",
                "original_title": "ハイキュー!!",
                "type": "動漫",
                "date": 2014,
                "score": 8.4,
                "overview": "Old overview.",
                "match_score": 1.7,
            },
        }
        new_payload = {
            "selected_work": {
                "display_title": "Haikyu!! Season 1",
                "title": "Haikyu!!",
                "original_title": "ハイキュー!!",
                "type": "動漫",
                "date": "2014-04-06",
                "source": "TMDB TV",
                "season_number": 1,
                "score": 8.615,
                "episode_count": 25,
            },
            "intro_source": {
                "source": "AniList",
                "title": "HAIKYU!!",
                "original_title": "ハイキュー!!",
                "type": "動漫",
                "date": 2014,
                "score": 8.41,
                "overview": "New overview.",
                "match_score": 1.9,
            },
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "cache.sqlite3"
            with patch.dict("os.environ", {"ANSWER_CACHE_DB": str(db_path)}):
                search.answer_cache.save_cached_answer("basic_intro", old_payload, "已存過的第一則")
                cached_intro, stable_payload = search.get_cached_basic_intro_answer(new_payload)

                self.assertEqual(cached_intro, "已存過的第一則")
                self.assertEqual(
                    search.answer_cache.get_cached_answer("basic_intro", stable_payload),
                    "已存過的第一則",
                )

    def test_basic_intro_cache_canonicalizes_haikyuu_first_season_titles(self):
        old_payload = {
            "selected_work": {
                "display_title": "Haikyu!! Season 1",
                "title": "Haikyu!!",
                "original_title": "ハイキュー!!",
                "type": "動漫",
                "date": "2014",
                "source": "AniList",
                "season_number": 1,
            },
            "intro_source": {
                "source": "AniList",
                "title": "HAIKYU!!",
                "original_title": "ハイキュー!!",
                "type": "動漫",
                "date": 2014,
            },
        }
        new_payload = {
            "selected_work": {
                "display_title": "排球少年！！",
                "title": "排球少年！！",
                "original_title": "ハイキュー!!",
                "type": "動漫",
                "date": "2014-04-06",
                "source": "AniList",
                "season_number": 1,
            },
            "intro_source": {
                "source": "AniList",
                "title": "HAIKYU!!",
                "original_title": "ハイキュー!!",
                "type": "動漫",
                "date": 2014,
            },
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "cache.sqlite3"
            with patch.dict("os.environ", {"ANSWER_CACHE_DB": str(db_path)}):
                search.answer_cache.save_cached_answer("basic_intro", old_payload, "排球少年已存第一則")
                cached_intro, stable_payload = search.get_cached_basic_intro_answer(new_payload)

                self.assertEqual(cached_intro, "排球少年已存第一則")
                self.assertEqual(
                    search.answer_cache.get_cached_answer("basic_intro", stable_payload),
                    "排球少年已存第一則",
                )

    def test_wikipedia_general_plot_accepts_summary_headings(self):
        raw_text = (
            "作品介紹\n"
            "這裡是作者、連載與動畫製作資訊，不應該被抓。\n\n"
            "概要\n"
            "主角在事件中遭遇危機，逐步理解世界真相，並與同伴一起對抗敵人。"
            "故事聚焦於角色選擇、衝突與結局，而不是作品製作資訊。\n\n"
            "他們在旅途中失去重要夥伴，發現敵人的真正目的，最後以自己的方式完成選擇。"
            "這段文字提供足夠的劇情事件，適合拿來整理第一則簡介。\n\n"
            "登場人物\n"
            "角色列表。"
        )

        plot = search.extract_general_plot_from_wikipedia(raw_text)

        self.assertIn("主角在事件中遭遇危機", plot)
        self.assertNotIn("作者、連載", plot)

    def test_wikipedia_general_plot_rejects_page_intro_without_plot_heading(self):
        raw_text = (
            "《測試作品》是某作者創作的日本漫畫作品，曾改編為動畫。"
            "本段只有作品出版、作者與改編資訊，沒有劇情簡介標題。"
        )

        self.assertEqual(search.extract_general_plot_from_wikipedia(raw_text), "")

    def test_intro_overview_limit_clips_only_overview(self):
        overview = "劇情" * 180
        text = f"作品名稱:測試作品\n類型：動漫\n日期：2024\n評分：8\n\n作品介紹：\n{overview}"

        clipped = search.enforce_intro_overview_limit(text, max_chars=300)
        clipped_overview = clipped.split("作品介紹：", 1)[1].strip()

        self.assertIn("類型：動漫", clipped)
        self.assertLessEqual(len(clipped_overview), 303)
        self.assertTrue(clipped_overview.endswith("..."))

    def test_clean_final_intro_removes_audience_block_and_limits_overview(self):
        overview = "內容" * 180
        text = f"作品名稱:測試作品\n類型：動漫\n日期：2024\n評分：8\n\n作品介紹：\n{overview}\n\n適合觀眾：所有人"

        cleaned = search.clean_final_intro_text(text)
        cleaned_overview = cleaned.split("作品介紹：", 1)[1].strip()

        self.assertNotIn("適合觀眾", cleaned)
        self.assertLessEqual(len(cleaned_overview), 303)

    def test_clean_final_intro_reduces_unnecessary_quotes(self):
        text = (
            "作品名稱:86－不存在的戰區\n類型：動漫\n日期：2021\n評分：8\n\n"
            "作品介紹：\n由「86區人民」組成的「先鋒戰隊」隊長「辛」，持續對抗「軍團」。"
        )

        cleaned = search.clean_final_intro_text(text)

        self.assertIn("86區人民", cleaned)
        self.assertIn("先鋒戰隊", cleaned)
        self.assertIn("辛", cleaned)
        self.assertNotIn("「86區人民」", cleaned)
        self.assertNotIn("「軍團」", cleaned)

    def test_clean_final_intro_merges_overview_into_one_paragraph(self):
        text = (
            "作品名稱:寄生上流\n類型：電影\n日期：2019\n評分：8\n\n"
            "作品介紹：\n貧困的金氏一家試圖進入富裕朴家的生活。\n\n"
            "他們的計畫逐漸失控，也揭開豪宅背後不為人知的秘密。"
        )

        cleaned = search.clean_final_intro_text(text)
        overview = cleaned.split("作品介紹：", 1)[1].strip()

        self.assertEqual(len([line for line in overview.splitlines() if line.strip()]), 1)
        self.assertIn("金氏一家", overview)
        self.assertIn("豪宅背後", overview)

    def test_clean_final_intro_removes_casting_info(self):
        text = (
            "作品名稱:芭比\n類型：電影\n日期：2023\n評分：7\n\n"
            "作品介紹：\n芭比（瑪格羅比 飾演）在一個完美的地方過著完美的人生，"
            "之後她決定與肯尼（萊恩葛斯林 飾演）進入真實世界。"
        )

        cleaned = search.clean_final_intro_text(text)

        self.assertIn("芭比在一個完美的地方", cleaned)
        self.assertIn("肯尼進入真實世界", cleaned)
        self.assertNotIn("瑪格羅比", cleaned)
        self.assertNotIn("萊恩葛斯林", cleaned)
        self.assertNotIn("飾演", cleaned)

    def test_work_intro_card_uses_unified_output_format(self):
        item = {
            "title": "Re：从零开始的异世界生活",
            "type": "動漫",
            "date": "2016-04-04",
            "score": 7.855,
            "overview": "少年被召喚到異世界，並在反覆死亡中尋找拯救同伴的方法。",
        }

        card = search.format_work_intro_card(item)

        self.assertEqual(
            card,
            "作品名稱:Re：從零開始的異世界生活\n"
            "類型：動漫\n"
            "日期：2016-04-04\n"
            "評分：7.855\n\n"
            "作品介紹：\n"
            "少年被召喚到異世界，並在反覆死亡中尋找拯救同伴的方法。",
        )

    def test_known_anime_season_options_fill_missing_jujutsu_second_season(self):
        options = [
            {
                "display_title": "咒術迴戰",
                "type": "動漫",
                "season_number": 1,
                "known_total_seasons": 4,
                "representative": {"title": "咒術迴戰", "type": "動漫"},
                "related_sources": [],
            },
            {
                "display_title": "咒術迴戰 死滅回游 前編",
                "type": "動漫",
                "season_number": 3,
                "known_total_seasons": 4,
                "representative": {"title": "咒術迴戰 死滅回游 前編", "type": "動漫"},
                "related_sources": [],
            },
        ]

        expanded = search.expand_known_anime_season_options(options, max_options=10)
        by_title = {option["display_title"]: option for option in expanded}
        titles = list(by_title.keys())
        seasons = {option.get("season_number") for option in expanded}

        self.assertIn("咒術迴戰 第2期", titles)
        self.assertIn(2, seasons)
        self.assertEqual(by_title["咒術迴戰 第2期"]["representative"]["date"], "2023")
        self.assertIn(4, seasons)

    def test_menu_sort_orders_anime_by_season_then_tv_then_movie(self):
        options = [
            {"display_title": "劇場版 咒術迴戰 0", "type": "電影", "representative": {"title": "劇場版 咒術迴戰 0", "type": "電影", "date": 2021}},
            {"display_title": "咒術迴戰 第2期", "type": "動漫", "season_number": 2, "representative": {"title": "咒術迴戰 第2期", "type": "動漫", "date": 2023}},
            {"display_title": "測試劇", "type": "影集", "representative": {"title": "測試劇", "type": "影集", "date": 2022}},
            {"display_title": "咒術迴戰", "type": "動漫", "season_number": 1, "representative": {"title": "咒術迴戰", "type": "動漫", "date": 2020}},
        ]

        sorted_options = search.sort_display_options_for_menu(options)

        self.assertEqual(
            [option["display_title"] for option in sorted_options],
            ["咒術迴戰", "咒術迴戰 第2期", "測試劇", "劇場版 咒術迴戰 0"],
        )

    def test_tba_items_are_filtered_from_menu(self):
        options = [
            {"display_title": "咒術迴戰 死滅迴游 後篇", "type": "動漫", "representative": {"title": "咒術迴戰 死滅迴游 後篇", "type": "動漫", "date": "TBA"}},
            {"display_title": "咒術迴戰 第2期", "type": "動漫", "representative": {"title": "咒術迴戰 第2期", "type": "動漫", "date": "2023"}},
        ]

        sorted_options = search.sort_display_options_for_menu(options)

        self.assertEqual(len(sorted_options), 1)
        self.assertEqual(sorted_options[0]["display_title"], "咒術迴戰 第2期")

    def test_large_season_short_video_with_incomplete_episode_range_is_partial(self):
        status, reason = search.classify_youtube_completeness(
            "一口氣看完咒術迴戰第二季 1-12集",
            total_episodes=23,
            selected_season=2,
            total_seasons=4,
            duration_seconds=35 * 60,
        )

        self.assertEqual(status, "partial")
        self.assertIn("僅解說至第 12 集", reason)

    def test_large_season_short_video_with_arc_marker_is_partial(self):
        status, reason = search.classify_youtube_completeness(
            "咒術迴戰第二季 懷玉篇 深度解說",
            total_episodes=23,
            selected_season=2,
            total_seasons=4,
            duration_seconds=25 * 60,
        )

        self.assertEqual(status, "partial")
        self.assertIn("局部割裂字眼", reason)

    def test_incomplete_episode_range_is_partial_even_with_watch_all_keyword(self):
        status, reason = search.classify_youtube_completeness(
            "一口氣看完【暴君的廚師】1~6集，韓國奇幻愛情古裝電視劇解說",
            total_episodes=12,
            selected_season=None,
            total_seasons=1,
            duration_seconds=60 * 60,
        )

        self.assertEqual(status, "partial")
        self.assertIn("1-6", reason)
        self.assertIn("12 集", reason)

    def test_single_episode_marker_is_partial_even_with_full_series_keyword(self):
        status, reason = search.classify_youtube_completeness(
            "#郑恺 #林峰 #张国立 也平凡 电视剧全集 EP3 The Ordinary Road",
            total_episodes=31,
            selected_season=None,
            total_seasons=1,
            duration_seconds=41 * 60,
        )

        self.assertEqual(status, "partial")
        self.assertIn("第 3 集", reason)
        self.assertIn("31 集", reason)

    def test_selected_season_rejects_movie_and_ova_videos(self):
        status, reason = search.classify_youtube_completeness(
            "一口氣看完《排球少年》所有劇場版！運動番裡的最強神作！",
            total_episodes=25,
            selected_season=1,
            total_seasons=4,
            duration_seconds=70 * 60,
        )

        self.assertEqual(status, "mismatch")
        self.assertIn("劇場版", reason)

        status, reason = search.classify_youtube_completeness(
            "排球少年!! OVA 4 & 5 - 陸VS空 & 球之道",
            total_episodes=25,
            selected_season=1,
            total_seasons=4,
            duration_seconds=45 * 60,
        )

        self.assertEqual(status, "mismatch")
        self.assertIn("OVA", reason)

    def test_full_episode_candidate_beats_incomplete_range_candidate(self):
        videos = [
            {
                "title": "一口氣看完【暴君的廚師】1~6集，韓國奇幻愛情古裝電視劇解說",
                "url": "https://www.youtube.com/watch?v=partial",
                "duration_seconds": 60 * 60,
            },
            {
                "title": "一口氣看完穿越美食韓劇《暴君的廚師》全集 韓國滿級女廚師意外穿越古朝鮮",
                "url": "https://www.youtube.com/watch?v=full",
                "duration_seconds": 59 * 60 + 55,
            },
        ]

        analyzed = search.analyze_youtube_candidates(
            videos,
            total_episodes=12,
            selected_season=None,
            total_seasons=1,
        )
        candidates = search.get_ranked_usable_youtube_candidates(analyzed)

        self.assertEqual(analyzed[0]["completeness_status"], "partial")
        self.assertEqual(candidates[0]["url"], "https://www.youtube.com/watch?v=full")

    def test_youtube_candidates_require_score_90_or_higher(self):
        analyzed = [
            {
                "title": "一口氣看完測試作品",
                "url": "https://www.youtube.com/watch?v=low",
                "duration_seconds": 20 * 60,
                "duration_status": "ok",
                "completeness_status": "complete",
            },
            {
                "title": "一口氣看完測試作品全集 解說",
                "url": "https://www.youtube.com/watch?v=high",
                "duration_seconds": 60 * 60,
                "duration_status": "ok",
                "completeness_status": "complete",
            },
        ]

        candidates = search.get_ranked_usable_youtube_candidates(analyzed)

        self.assertEqual(candidates[0]["url"], "https://www.youtube.com/watch?v=high")
        self.assertGreaterEqual(candidates[0]["candidate_score"], 90)
        self.assertTrue(all(video["candidate_score"] >= 90 for video in candidates))

    def test_avatar_water_way_candidate_beats_two_movie_collection(self):
        aliases = ["阿凡達：水之道", "阿凡達2", "阿凡达2", "阿凡達"]
        analyzed = [
            {
                "title": "2部《阿凡达》一次看完！人類成反派、外星拆遷熱血開戰！",
                "url": "https://www.youtube.com/watch?v=collection",
                "duration_seconds": 31 * 60,
                "duration_status": "ok",
                "completeness_status": "complete",
            },
            {
                "title": "科幻史詩巨製《阿凡達2：水之道》，視覺特效勁爆炸裂，看三遍都不過癮！",
                "url": "https://www.youtube.com/watch?v=water",
                "duration_seconds": 23 * 60 + 54,
                "duration_status": "ok",
                "completeness_status": "uncertain",
            },
            {
                "title": "【阿凡達：水之道看前須知】沒有暴雷，看完再去看阿凡達2",
                "url": "https://www.youtube.com/watch?v=preview",
                "duration_seconds": 3 * 60 + 50,
                "duration_status": "ok",
                "completeness_status": "complete",
            },
        ]

        candidates = search.get_ranked_usable_youtube_candidates(analyzed, work_aliases=aliases)

        self.assertEqual(candidates[0]["url"], "https://www.youtube.com/watch?v=water")
        self.assertNotIn("https://www.youtube.com/watch?v=collection", [video["url"] for video in candidates])
        self.assertNotIn("https://www.youtube.com/watch?v=preview", [video["url"] for video in candidates])

    def test_download_youtube_audio_rejects_files_over_24mb(self):
        original_is_command_available = search.is_command_available
        original_run_quiet_command = search.run_quiet_command
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                def fake_run_quiet_command(command, timeout=600):
                    audio_path = Path(tmpdir) / "youtube_audio.webm"
                    audio_path.write_bytes(b"0" * (search.MAX_GEMINI_AUDIO_FILE_BYTES + 1))
                    return SimpleNamespace(returncode=0, stdout="", stderr="")

                search.is_command_available = lambda _: True
                search.run_quiet_command = fake_run_quiet_command

                with patch("builtins.print"):
                    audio_file = search.download_youtube_audio_file("https://www.youtube.com/watch?v=test", tmpdir)

            self.assertIsNone(audio_file)
            self.assertEqual(search.LAST_TRANSCRIPT_FAILURE_REASON, "audio_too_large")
        finally:
            search.is_command_available = original_is_command_available
            search.run_quiet_command = original_run_quiet_command

    def test_split_text_evenly_keeps_requested_chunk_count(self):
        text = "第一段劇情開始。" * 80 + "第二段劇情推進。" * 80 + "第三段劇情收束。" * 80

        chunks = search.split_text_evenly(text, 3)

        self.assertEqual(len(chunks), 3)
        self.assertTrue(all(chunk for chunk in chunks))
        self.assertEqual("".join(chunks), text)

    def test_transcript_story_prompt_uses_six_paragraph_story_structure(self):
        transcript = "主角遇到危機。故事持續推進。最後揭露真相。" * 40

        prompt = search.build_transcript_story_prompt(
            work_title="測試作品",
            youtube_url="https://www.youtube.com/watch?v=test",
            video_title="測試影片",
            transcript=transcript,
            duration_seconds=3600,
        )

        self.assertIn("逐字稿分流 1/3", prompt)
        self.assertIn("逐字稿分流 2/3", prompt)
        self.assertIn("逐字稿分流 3/3", prompt)
        self.assertIn("六個大段落", prompt)
        self.assertIn("2360 字到 2630 字", prompt)
        self.assertIn("空格、換行、標點不計入", prompt)
        self.assertIn("17%", prompt)
        self.assertIn("400 至 450 字", prompt)
        self.assertIn("445 至 500 字", prompt)
        self.assertIn("三大黃金核心", prompt)
        self.assertIn("大魔王的揭曉", prompt)
        self.assertIn("絕對不要把其他作品的人名改成 JAY", prompt)
        self.assertIn("不要自行判定逐字稿是否完整", prompt)
        self.assertNotIn("系統警示：影片內容章節不完整", prompt)
        self.assertNotIn("隨後立即停止", prompt)
        self.assertIn("第一次生成就必須遵守", prompt)
        self.assertIn("第六段不准變成劇情垃圾桶", prompt)
        self.assertIn("不准寫成資料整理報告", prompt)
        self.assertIn("因果推進", prompt)
        self.assertIn("不要把大量後日談", prompt)
        self.assertIn("第一次了解這部作品", prompt)
        self.assertIn("誰其實是誰", prompt)
        self.assertIn("地名、人名、集團名", prompt)
        self.assertIn("不要濫用括號", prompt)
        self.assertIn("一般名詞", prompt)

    def test_genre_focus_instruction_for_86_uses_war_tragedy_template(self):
        instruction = search.build_genre_focus_instruction("86－不存在的戰區")

        self.assertIn("不是詐局或鬥智片", instruction)
        self.assertIn("戰爭制度", instruction)
        self.assertIn("亡靈真相", instruction)

    def test_validate_transcript_story_output_accepts_target_paragraph_lengths(self):
        paragraphs = [
            "一" * 420,
            "二" * 390,
            "三" * 390,
            "四" * 390,
            "五" * 390,
            "六" * 470,
        ]
        text = "參考資料來源：\n1. 測試\n\n完整劇情精華：\n" + "\n\n".join(paragraphs)

        validation = search.validate_transcript_story_output(text)

        self.assertTrue(validation["ok"], validation["issues"])
        self.assertEqual(validation["total_count"], 2450)
        self.assertEqual(validation["counts"], [420, 390, 390, 390, 390, 470])

    def test_count_story_chars_ignores_spaces_and_punctuation(self):
        self.assertEqual(search.count_story_chars("小鹿，Alex 123！\n"), 9)

    def test_transcript_name_hint_is_empty_by_default(self):
        instruction = search.build_transcript_name_hint_instruction()

        self.assertEqual(instruction, "")

    def test_transcript_name_hint_mentions_configured_jay(self):
        original = search.TRANSCRIPT_NAME_HINTS
        try:
            search.TRANSCRIPT_NAME_HINTS = ["JAY"]
            instruction = search.build_transcript_name_hint_instruction()
            self.assertIn("JAY", instruction)
            self.assertIn("不要改寫成中文近音字", instruction)
        finally:
            search.TRANSCRIPT_NAME_HINTS = original

    def test_homophone_term_hints_include_common_corrections(self):
        hints = search.build_homophone_term_hint_text()

        self.assertIn("王靈=>亡靈", hints)
        self.assertIn("豬羅=>豬玀", hints)
        self.assertIn("領皮=>臉皮", hints)

    def test_detect_homophone_term_issues_finds_suspicious_terms(self):
        issues = search.detect_homophone_term_issues("辛耶聽見王靈呼喚，被害人領皮遭割。")

        self.assertTrue(any("王靈" in issue and "亡靈" in issue for issue in issues))
        self.assertTrue(any("領皮" in issue and "臉皮" in issue for issue in issues))
        self.assertFalse(any("JAY" in issue for issue in issues))

    def test_detect_homophone_term_issues_finds_jay_only_when_configured(self):
        original = search.TRANSCRIPT_NAME_HINTS
        try:
            search.TRANSCRIPT_NAME_HINTS = ["JAY"]
            issues = search.detect_homophone_term_issues("這突然現身。")
            self.assertTrue(any("JAY" in issue for issue in issues))
        finally:
            search.TRANSCRIPT_NAME_HINTS = original

    def test_final_polish_checks_semantic_homophone_errors(self):
        original_genai = search.genai
        original_client = search.gemini_client
        original_generate = search.generate_gemini_content_with_retry
        captured = {}
        try:
            search.genai = object()
            search.gemini_client = object()

            def fake_generate(**kwargs):
                captured["contents"] = kwargs.get("contents", "")
                return SimpleNamespace(text="完整劇情精華：\n林海市發生命案，被害人面部被毀，臉皮遭割。")

            search.generate_gemini_content_with_retry = fake_generate

            result = search.polish_homophone_terms_by_gemini(
                "完整劇情精華：\n林海市發生命案，被害人面部被毀，領皮遭割。",
                "被害人面部被毀，臉皮遭割",
                "也平凡",
            )
        finally:
            search.genai = original_genai
            search.gemini_client = original_client
            search.generate_gemini_content_with_retry = original_generate

        self.assertIn("語意不通順", captured["contents"])
        self.assertIn("領皮", captured["contents"])
        self.assertIn("林海市", captured["contents"])
        self.assertIn("凌海市", captured["contents"])
        self.assertIn("誰其實是誰", captured["contents"])
        self.assertIn("臉皮遭割", result)
        self.assertNotIn("領皮", result)

    def test_revision_prompt_includes_term_issues(self):
        validation = {
            "issues": ["正文段落數為 5 段，必須剛好 6 段"],
            "counts": [400, 360],
            "total_count": 760,
        }
        prompt = search.build_transcript_story_revision_prompt(
            "原始任務",
            "上一版文稿",
            validation,
            term_issues=["疑似同音錯詞「王靈」，若語境合理請改為「亡靈」"],
        )

        self.assertIn("王靈", prompt)
        self.assertIn("亡靈", prompt)
        self.assertIn("一併修正", prompt)
        self.assertIn("不要流水帳", prompt)
        self.assertIn("戰爭悲劇", prompt)
        self.assertIn("第一次接觸這部作品", prompt)
        self.assertIn("地名、人名、集團名", prompt)

    def test_validate_transcript_story_output_rejects_short_last_paragraph(self):
        paragraphs = [
            "一" * 400,
            "二" * 360,
            "三" * 360,
            "四" * 360,
            "五" * 360,
            "六" * 300,
        ]
        text = "完整劇情精華：\n" + "\n\n".join(paragraphs)

        validation = search.validate_transcript_story_output(text)

        self.assertFalse(validation["ok"])
        self.assertTrue(any("第 6 段" in issue for issue in validation["issues"]))

    def test_validate_episode_story_output_rejects_seven_paragraphs(self):
        text = "完整劇情精華：\n" + "\n\n".join([f"第 {index} 段內容" for index in range(1, 8)])

        validation = search.validate_episode_story_output(text)

        self.assertFalse(validation["ok"])
        self.assertIn("正文段落數為 7 段，必須剛好 6 段", validation["issues"])

    def test_invalid_transcript_story_returns_last_draft_after_rewrites(self):
        invalid_paragraph = (
            "凌海市連環命案持續擴大，季凡在調查中發現線索逐漸指向自己的家人，"
            "隊長與法醫也被迫面對二十七年前舊案留下的陰影。"
        )
        invalid_text = "完整劇情精華：\n" + "\n\n".join([invalid_paragraph] * 7)
        original_transcribe = search.transcribe_youtube_audio_with_gemini
        original_generate = search.generate_gemini_content_with_retry
        original_polish = search.polish_homophone_terms_by_gemini
        try:
            search.transcribe_youtube_audio_with_gemini = lambda *args, **kwargs: "完整逐字稿"
            search.generate_gemini_content_with_retry = lambda *args, **kwargs: SimpleNamespace(text=invalid_text)
            search.polish_homophone_terms_by_gemini = lambda text, transcript, work_title: text

            result = search.generate_story_summary_from_transcript_by_gemini(
                "測試作品",
                "https://www.youtube.com/watch?v=test",
                video_title="測試影片",
                duration_seconds=45 * 60,
            )
        finally:
            search.transcribe_youtube_audio_with_gemini = original_transcribe
            search.generate_gemini_content_with_retry = original_generate
            search.polish_homophone_terms_by_gemini = original_polish

        self.assertIn("凌海市連環命案", result)
        self.assertNotEqual(result, search.fallback_story_summary_message("測試作品"))

    def test_episode_finder_treats_86_cours_as_one_season(self):
        self.assertEqual(
            episode_summary_finder.known_episode_range_for_query("86不存在的戰區", 1),
            (1, 23),
        )
        self.assertIsNone(episode_summary_finder.known_episode_range_for_query("86不存在的戰區", 2))

    def test_episode_finder_reads_haikyuu_fandom_season_one_rows(self):
        html = """
        <div class="mw-parser-output">
          <h2>Season One[]</h2>
          <table>
            <tr><th>No.</th><th>Title</th><th>Air Date</th><th>Summary</th></tr>
            <tr>
              <td>1</td><td>The End &amp; The Beginning</td><td>April 6, 2014</td>
              <td>Hinata joins Karasuno High School and unexpectedly meets Kageyama again as a teammate, forcing both rivals to learn how to work together.</td>
            </tr>
            <tr>
              <td>2</td><td>Karasuno High School Volleyball Club</td><td>April 13, 2014</td>
              <td>Hinata and Kageyama struggle through their first challenges at Karasuno as the team begins to test whether their unusual partnership can function.</td>
            </tr>
          </table>
          <h2>Season Two[]</h2>
          <table>
            <tr><td>26</td><td>Let's Go To Tokyo!!</td><td>Second season summary should not be included.</td></tr>
          </table>
        </div>
        """
        soup = search.BeautifulSoup(html, "html.parser")

        rows = episode_summary_finder.extract_fandom_episode_guide_rows(
            "https://haikyuu.fandom.com/wiki/Episode_Guide",
            soup,
            season=1,
            max_episodes=25,
        )

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["episode_number"], 1)
        self.assertEqual(rows[0]["title"], "The End & The Beginning")
        self.assertIn("Karasuno High School", rows[0]["summary"])

    def test_episode_finder_reads_requested_haikyuu_fandom_season(self):
        html = """
        <div class="mw-parser-output">
          <h2>Season One[]</h2>
          <table>
            <tr><td>1</td><td>First Season Episode</td><td>First season summary should not be included.</td></tr>
          </table>
          <h2>Season Two[]</h2>
          <table>
            <tr>
              <td>1</td><td>Let's Go To Tokyo!!</td><td>Hinata and Kageyama head into a new training arc as Karasuno prepares to face stronger opponents in Tokyo.</td>
            </tr>
          </table>
        </div>
        """
        soup = search.BeautifulSoup(html, "html.parser")

        rows = episode_summary_finder.extract_fandom_episode_guide_rows(
            "https://haikyuu.fandom.com/wiki/Episode_Guide",
            soup,
            season=2,
            max_episodes=25,
        )

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Let's Go To Tokyo!!")
        self.assertIn("training arc", rows[0]["summary"])
        self.assertNotIn("First season", rows[0]["summary"])

    def test_episode_finder_reads_haikyuu_fandom_text_fallback(self):
        html = """
        <div class="mw-parser-output">
          <h2>Season One</h2>
          <p>1</p>
          <p>The End &amp; The Beginning</p>
          <p>April 6, 2014</p>
          <p>Hinata joins Karasuno High School and unexpectedly meets Kageyama again as a teammate, forcing both rivals to learn how to work together.</p>
          <p>2</p>
          <p>Karasuno High School Volleyball Club</p>
          <p>April 13, 2014</p>
          <p>Hinata and Kageyama struggle through their first challenges at Karasuno as the team begins to test whether their unusual partnership can function.</p>
          <h2>Season Two</h2>
          <p>1</p>
          <p>Let's Go To Tokyo!!</p>
          <p>Second season summary should not be included.</p>
        </div>
        """
        soup = search.BeautifulSoup(html, "html.parser")

        rows = episode_summary_finder.extract_fandom_episode_guide_rows_from_text(
            "https://haikyuu.fandom.com/wiki/Episode_Guide",
            soup,
            season=1,
            max_episodes=25,
        )

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["title"], "The End & The Beginning")
        self.assertIn("Karasuno High School", rows[0]["summary"])
        self.assertNotIn("Second season", " ".join(row["summary"] for row in rows))

    def test_episode_finder_reads_haikyuu_mixed_fandom_text_rows(self):
        html = """
        <div class="mw-parser-output">
          <h2>Season One</h2>
          <p>Episode Number</p>
          <p>Episode Title</p>
          <p>Original Air Date (JP)</p>
          <p>1</p>
          <p>"The End &amp; The Beginning"</p>
          <p>April 6, 2014</p>
          <p>Hinata joins Karasuno High School and unexpectedly meets Kageyama again as a teammate, forcing both rivals to learn how to work together.</p>
          <p>2 "Karasuno High School Volleyball Club" April 13, 2014</p>
          <p>Hinata and Kageyama struggle through their first challenges at Karasuno as the team begins to test whether their unusual partnership can function.</p>
          <p>3 "The Formidable Ally" April 20, 2014</p>
          <p>The first-year students face another test as Karasuno begins shaping the strange quick attack that will define Hinata and Kageyama's partnership.</p>
          <h2>Season Two</h2>
          <p>1 "Let's Go To Tokyo!!" October 4, 2015</p>
          <p>Second season summary should not be included.</p>
        </div>
        """
        soup = search.BeautifulSoup(html, "html.parser")

        rows = episode_summary_finder.extract_fandom_episode_guide_rows_from_text(
            "https://haikyuu.fandom.com/wiki/Episode_Guide",
            soup,
            season=1,
            max_episodes=25,
        )

        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["title"], "The End & The Beginning")
        self.assertEqual(rows[1]["title"], "Karasuno High School Volleyball Club")
        self.assertEqual(rows[2]["title"], "The Formidable Ally")
        self.assertNotIn("Second season", " ".join(row["summary"] for row in rows))

    def test_episode_finder_reads_fandom_text_heading_with_fragment_and_brackets(self):
        html = """
        <div class="mw-parser-output">
          <p>Season One[]</p>
          <p>Episode Number</p>
          <p>Episode Title</p>
          <p>Original Air Date (JP)</p>
          <p>1</p>
          <p>"Endings and Beginnings"</p>
          <p>April 6, 2014</p>
          <p>Hinata is inspired by the Small Giant playing volleyball on TV and later meets Kageyama again at Karasuno High School.</p>
          <p>2</p>
          <p>"Karasuno High School's Volleyball Club"</p>
          <p>April 13, 2014</p>
          <p>Hinata arrives at Karasuno High School, determined to join the volleyball club, only to discover that Kageyama is also joining.</p>
          <p>Season Two[]</p>
          <p>1</p>
          <p>"Let's Go To Tokyo!!"</p>
          <p>Second season summary should not be included.</p>
        </div>
        """
        soup = search.BeautifulSoup(html, "html.parser")

        rows = episode_summary_finder.extract_fandom_episode_guide_rows_from_text(
            "https://haikyuu.fandom.com/wiki/Episode_Guide#Season_One",
            soup,
            season=None,
            max_episodes=25,
        )

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["title"], "Endings and Beginnings")
        self.assertNotIn("Second season", " ".join(row["summary"] for row in rows))

    def test_episode_finder_reads_haikyuu_tabbed_fandom_text_rows(self):
        html = """
        <div class="mw-parser-output">
        Season One
        Episode Number
        Episode Title
        Original Air Date (JP)
        1
        "Endings and Beginnings"
        April 6, 2014
        Hinata VS Kageyama\tHinata is inspired by the Small Giant playing volleyball on TV. Three years later, Hinata goes to his first ever volleyball tournament and meets Kageyama again at Karasuno.
        2\t"Karasuno High School's Volleyball Club"\tApril 13, 2014
        Example of the combination of Hinata and Kageyama\tHinata arrives at Karasuno High School, determined to join the volleyball club and defeat Kageyama, but he finds Kageyama is also trying to join the same team.
        3\t"The Formidable Ally"\tApril 20, 2014
        TsukishimaKageyama1\tSugawara helps Hinata and Kageyama practice as the first years begin clashing with Tsukishima and Yamaguchi before their match on Saturday.
        4\t"The View From the Summit"\tApril 27, 2014
        The View From the Summit\tThe practice match that will determine Kageyama and Hinata's future with the Karasuno High Volleyball Club begins as both sides test each other.
        </div>
        """
        soup = search.BeautifulSoup(html, "html.parser")

        rows = episode_summary_finder.extract_fandom_episode_guide_rows_from_text(
            "https://haikyuu.fandom.com/wiki/Episode_Guide",
            soup,
            season=1,
            max_episodes=25,
        )

        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["title"], "Endings and Beginnings")
        self.assertEqual(rows[1]["title"], "Karasuno High School's Volleyball Club")
        self.assertIn("volleyball club", rows[1]["summary"])

    def test_episode_finder_knows_haikyuu_fandom_page(self):
        pages = episode_summary_finder.known_episode_pages_for_query("排球少年！！ 第一季")

        self.assertIn("https://haikyuu.fandom.com/wiki/Episode_Guide", pages)

    def test_episode_finder_prioritizes_known_haikyuu_fandom_page_before_search_results(self):
        with patch.object(episode_summary_finder, "search_fandom_api_episode_pages", return_value=[]), \
             patch.object(episode_summary_finder, "search_fandom_pages", return_value=[]), \
             patch.object(episode_summary_finder, "search_web_pages", return_value=[]), \
             patch.object(
                 episode_summary_finder,
                 "search_wikipedia_pages",
                 return_value=["https://zh.wikipedia.org/wiki/排球少年！！"],
             ):
            pages = episode_summary_finder.build_candidate_pages("排球少年！！ 第一季")

        self.assertEqual(pages[0], "https://haikyuu.fandom.com/wiki/Episode_Guide")
        self.assertEqual(pages[1], "https://en.wikipedia.org/wiki/List_of_Haikyu!!_episodes")
        self.assertIn("https://zh.wikipedia.org/wiki/排球少年！！", pages)

    def test_episode_finder_builds_fandom_api_queries_for_requested_season(self):
        queries = episode_summary_finder.build_fandom_api_search_queries("Haikyu!!", season=2)

        self.assertIn("Season 2 episodes", queries)
        self.assertIn("Second Season episodes", queries)
        self.assertIn("Haikyu!! Season 2", queries)
        self.assertIn("Haikyu!! Second Season", queries)
        self.assertIn("Episode Guide", queries)

    def test_episode_finder_adds_mediawiki_api_search_pages_to_candidates(self):
        class FakeResponse:
            def __init__(self, data):
                self.data = data

            def raise_for_status(self):
                return None

            def json(self):
                return self.data

        def fake_get(url, **kwargs):
            if url == "https://haikyuu.fandom.com/api.php":
                return FakeResponse({
                    "query": {
                        "search": [
                            {"title": "Episode Guide"},
                            {"title": "Haikyū!! Second Season"},
                            {"title": "Shoyo Hinata"},
                        ]
                    }
                })
            return FakeResponse({"query": {"search": []}})

        with patch.object(episode_summary_finder, "search_fandom_pages", return_value=[]), \
             patch.object(episode_summary_finder, "search_web_pages", return_value=[]), \
             patch.object(episode_summary_finder, "search_wikipedia_pages", return_value=[]), \
             patch.object(episode_summary_finder.requests, "get", side_effect=fake_get):
            pages = episode_summary_finder.build_candidate_pages("Haikyu!!", season=2)

        self.assertIn("https://haikyuu.fandom.com/wiki/Episode_Guide", pages)
        self.assertIn("https://haikyuu.fandom.com/wiki/Haiky%C5%AB!!_Second_Season", pages)
        self.assertNotIn("https://haikyuu.fandom.com/wiki/Shoyo_Hinata", pages)

    def test_episode_finder_extracts_episode_links_from_candidate_table_without_heading(self):
        html = """
        <div class="mw-parser-output">
          <table>
            <tr><th>Episode</th><th>Title</th><th>Air Date</th></tr>
            <tr><td>1</td><td><a href="/wiki/Let%27s_Go_To_Tokyo!!">Let's Go To Tokyo!!</a></td><td>October 4, 2015</td></tr>
            <tr><td>2</td><td><a href="/wiki/Direct_Sunlight">Direct Sunlight</a></td><td>October 11, 2015</td></tr>
            <tr><td>Character</td><td><a href="/wiki/Shoyo_Hinata">Shoyo Hinata</a></td><td></td></tr>
          </table>
        </div>
        """
        soup = search.BeautifulSoup(html, "html.parser")

        links = episode_summary_finder.extract_episode_links_from_candidate_page(
            "https://haikyuu.fandom.com/wiki/Haiky%C5%AB!!_Second_Season",
            soup,
            max_episodes=25,
        )

        self.assertEqual(len(links), 2)
        self.assertEqual(links[0]["url"], "https://haikyuu.fandom.com/wiki/Let%27s_Go_To_Tokyo!!")
        self.assertEqual(links[1]["title"], "Direct Sunlight")

    def test_episode_finder_uses_text_fallback_when_fandom_table_only_parses_one_row(self):
        html = """
        <div class="mw-parser-output">
          <h2>Season One</h2>
          <table>
            <tr>
              <td>1</td><td>The End &amp; The Beginning</td>
              <td>Hinata joins Karasuno High School and unexpectedly meets Kageyama again as a teammate.</td>
            </tr>
          </table>
          <p>Episode Number</p>
          <p>Episode Title</p>
          <p>Original Air Date (JP)</p>
          <p>1</p>
          <p>"The End &amp; The Beginning"</p>
          <p>April 6, 2014</p>
          <p>Hinata joins Karasuno High School and unexpectedly meets Kageyama again as a teammate, forcing both rivals to learn how to work together.</p>
          <p>2 "Karasuno High School Volleyball Club" April 13, 2014</p>
          <p>Hinata and Kageyama struggle through their first challenges at Karasuno as the team begins to test whether their unusual partnership can function.</p>
          <p>3 "The Formidable Ally" April 20, 2014</p>
          <p>The first-year students face another test as Karasuno begins shaping the strange quick attack that will define Hinata and Kageyama's partnership.</p>
        </div>
        """
        soup = search.BeautifulSoup(html, "html.parser")

        with patch.object(episode_summary_finder, "build_candidate_pages", return_value=["https://haikyuu.fandom.com/wiki/Episode_Guide"]), \
             patch.object(episode_summary_finder, "fetch_soup", return_value=soup):
            result = episode_summary_finder.find_episode_summaries("排球少年！！ 第一季", season=1)

        self.assertEqual(result["episode_count"], 3)
        self.assertEqual(result["episodes"][1]["title"], "Karasuno High School Volleyball Club")

    def test_fandom_text_fallback_ignores_contents_season_heading(self):
        html = """
        <div class="mw-parser-output">
          <p>Contents</p>
          <p>1 Season One</p>
          <p>2 Season Two</p>
          <h2>Season One</h2>
          <p>Episode Number</p>
          <p>Episode Title</p>
          <p>Original Air Date (JP)</p>
          <p>1</p>
          <p>"The End &amp; The Beginning"</p>
          <p>April 6, 2014</p>
          <p>Hinata joins Karasuno High School and unexpectedly meets Kageyama again as a teammate, forcing both rivals to learn how to work together.</p>
          <p>2</p>
          <p>"Karasuno High School Volleyball Club"</p>
          <p>April 13, 2014</p>
          <p>Hinata and Kageyama struggle through their first challenges at Karasuno as the team begins to test whether their unusual partnership can function.</p>
        </div>
        """
        soup = search.BeautifulSoup(html, "html.parser")

        rows = episode_summary_finder.extract_fandom_episode_guide_rows_from_text(
            "https://haikyuu.fandom.com/wiki/Episode_Guide",
            soup,
            season=1,
            max_episodes=25,
        )

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["title"], "The End & The Beginning")

    def test_episode_finder_empty_query_does_not_match_known_fandom_pages(self):
        self.assertEqual(episode_summary_finder.known_episode_pages_for_query(""), [])
        self.assertIsNone(episode_summary_finder.known_episode_range_for_query("", 1))

    def test_episode_finder_fandom_api_failure_falls_back_to_page_html(self):
        class FakeResponse:
            def __init__(self, text="", json_data=None, fail=False):
                self.text = text
                self.json_data = json_data or {}
                self.fail = fail

            def raise_for_status(self):
                if self.fail:
                    raise RuntimeError("api unavailable")

            def json(self):
                return self.json_data

        direct_html = """
        <html>
          <body>
            <div class="mw-parser-output">
              <h2>Season One</h2>
              <table>
                <tr><td>1</td><td>The End &amp; The Beginning</td><td>Hinata arrives at Karasuno and meets Kageyama again.</td></tr>
              </table>
            </div>
          </body>
        </html>
        """

        def fake_get(url, **kwargs):
            if url.endswith("/api.php"):
                return FakeResponse(fail=True)
            return FakeResponse(text=direct_html)

        with patch.object(episode_summary_finder.requests, "get", side_effect=fake_get):
            soup = episode_summary_finder.fetch_soup("https://haikyuu.fandom.com/wiki/Episode_Guide")

        rows = episode_summary_finder.extract_fandom_episode_guide_rows(
            "https://haikyuu.fandom.com/wiki/Episode_Guide",
            soup,
            season=1,
            max_episodes=25,
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "The End & The Beginning")

    def test_search_fandom_pages_keeps_episode_like_results(self):
        class FakeResponse:
            text = """
            <html><body>
              <a class="result__a" href="https://haikyuu.fandom.com/wiki/Episode_Guide">Episode Guide</a>
              <a class="result__a" href="https://haikyuu.fandom.com/wiki/Shoyo_Hinata">Character</a>
              <a class="result__a" href="/l/?uddg=https%3A%2F%2Fhaikyuu.fandom.com%2Fwiki%2FAnime">Anime</a>
            </body></html>
            """

            def raise_for_status(self):
                return None

        with patch.object(episode_summary_finder.requests, "get", return_value=FakeResponse()):
            urls = episode_summary_finder.search_fandom_pages("Haikyu!!", limit=8)

        self.assertIn("https://haikyuu.fandom.com/wiki/Episode_Guide", urls)
        self.assertIn("https://haikyuu.fandom.com/wiki/Anime", urls)
        self.assertNotIn("https://haikyuu.fandom.com/wiki/Shoyo_Hinata", urls)

    def test_episode_finder_polishes_leftover_english_transitions(self):
        text = episode_summary_finder.polish_chinese_summary_text(
            "elsewhere，辛夢見被兄長帶走。 Meanwhile, 蕾娜繼續前進。"
        )

        self.assertIn("另一方面，辛夢見", text)
        self.assertIn("同時，蕾娜", text)
        self.assertNotIn("elsewhere", text.lower())
        self.assertNotIn("meanwhile", text.lower())

    def test_episode_search_titles_collects_representative_and_related_aliases(self):
        selected_option = {
            "display_title": "Display Title",
            "representative": {
                "title": "Representative Title",
                "original_title": "Original Title",
                "aliases": ["Alias One"],
            },
            "related_sources": [
                {
                    "title": "Related Title",
                    "original_title": "Related Original",
                    "aliases": ["Alias Two"],
                }
            ],
        }

        titles = search.build_episode_search_titles(selected_option)

        self.assertEqual(
            titles,
            [
                "Display Title",
                "Representative Title",
                "Original Title",
                "Alias One",
                "Related Title",
                "Related Original",
                "Alias Two",
            ],
        )

    def test_main_story_package_tries_related_aliases_for_episode_finder(self):
        finder_result = {
            "source_page": "https://haikyuu.fandom.com/wiki/Episode_Guide",
            "episode_count": 3,
            "total_episode_links": 25,
            "episodes": [
                {"episode_number": 1, "title": "Ep 1", "url": "https://example.com/1", "section": "Plot", "summary": "Episode one summary."},
                {"episode_number": 2, "title": "Ep 2", "url": "https://example.com/2", "section": "Plot", "summary": "Episode two summary."},
                {"episode_number": 3, "title": "Ep 3", "url": "https://example.com/3", "section": "Plot", "summary": "Episode three summary."},
            ],
        }
        selected_option = {
            "display_title": "Chinese Title",
            "season_number": 1,
            "representative": {"title": "English Title", "aliases": ["Haikyu!!"]},
        }

        def fake_find(title, max_episodes=None, season=None, source_filter=None):
            if title == "Haikyu!!":
                return finder_result
            return None

        with patch.object(episode_summary_finder, "find_episode_summaries", side_effect=fake_find) as mocked:
            package = search.build_fandom_episode_story_package(selected_option)

        self.assertEqual(
            [call.args[0] for call in mocked.call_args_list],
            ["Chinese Title", "English Title", "Haikyu!!"],
        )
        self.assertEqual(package["source_url"], "https://haikyuu.fandom.com/wiki/Episode_Guide")

    def test_main_story_package_rejects_incomplete_episode_finder_result_when_episode_count_known(self):
        finder_result = {
            "source_page": "https://haikyuu.fandom.com/wiki/Episode_Guide",
            "episode_count": 3,
            "total_episode_links": 25,
            "episodes": [
                {"episode_number": 1, "title": "Ep 1", "url": "https://example.com/1", "section": "Plot", "summary": "Episode one summary."},
                {"episode_number": 2, "title": "Ep 2", "url": "https://example.com/2", "section": "Plot", "summary": "Episode two summary."},
                {"episode_number": 3, "title": "Ep 3", "url": "https://example.com/3", "section": "Plot", "summary": "Episode three summary."},
            ],
        }
        selected_option = {
            "display_title": "排球少年！！ 第一季",
            "season_number": 1,
            "episode_count": 25,
            "representative": {"title": "Haikyu!!"},
        }

        with patch.object(episode_summary_finder, "find_episode_summaries", return_value=finder_result), \
             patch.object(search, "find_known_fandom_anime_page", return_value=""):
            package = search.build_fandom_episode_story_package(selected_option)

        self.assertIsNone(package)

    def test_fandom_story_fallback_formats_episode_data(self):
        package = {
            "source_name": "Fandom Episode Guide",
            "work_title": "Haikyu!!",
            "source_url": "https://haikyuu.fandom.com/wiki/Episode_Guide",
            "episodes": [
                {"episode_number": 1, "title": "Ep 1", "story_text": "Hinata joins Karasuno."},
                {"episode_number": 2, "title": "Ep 2", "story_text": "Kageyama begins working with Hinata."},
                {"episode_number": 3, "title": "Ep 3", "story_text": "The team starts to take shape."},
            ],
        }

        text = search.format_fandom_episode_story_fallback(package)

        self.assertIn("Fandom Episode Guide", text)
        self.assertIn("第 1 集：Ep 1", text)
        self.assertIn("Hinata joins Karasuno", text)

    def test_fandom_story_generation_fallback_includes_all_episode_rows(self):
        package = {
            "source_name": "Fandom Episode Guide",
            "work_title": "Haikyu!!",
            "source_url": "https://haikyuu.fandom.com/wiki/Episode_Guide",
            "episodes": [
                {"episode_number": index, "title": f"Ep {index}", "story_text": f"第 {index} 集劇情資料"}
                for index in range(1, 9)
            ],
        }
        original_genai = search.genai
        original_client = search.gemini_client
        try:
            search.genai = None
            search.gemini_client = None
            text = search.generate_story_summary_from_fandom_episodes(package)
        finally:
            search.genai = original_genai
            search.gemini_client = original_client

        self.assertIn("第 1 集：第 1 集劇情資料", text)
        self.assertIn("第 8 集：第 8 集劇情資料", text)

    def test_database_sources_keeps_fandom_when_generation_returns_fallback(self):
        package = {
            "source_name": "Fandom Episode Guide",
            "work_title": "Haikyu!!",
            "source_url": "https://haikyuu.fandom.com/wiki/Episode_Guide",
            "episodes": [
                {"episode_number": 1, "title": "Ep 1", "story_text": "Hinata joins Karasuno."},
                {"episode_number": 2, "title": "Ep 2", "story_text": "Kageyama begins working with Hinata."},
                {"episode_number": 3, "title": "Ep 3", "story_text": "The team starts to take shape."},
            ],
        }

        with patch.object(search, "build_official_episode_story_package", return_value=None), \
             patch.object(search, "build_wikipedia_episode_story_package", return_value=None), \
             patch.object(search, "build_fandom_episode_story_package", return_value=package), \
             patch.object(search, "generate_story_summary_from_episode_package", return_value=search.fallback_story_summary_message("Haikyu!!")):
            text = search.generate_story_summary_from_database_sources({"display_title": "Haikyu!!"}, [])

        self.assertIn("Fandom Episode Guide", text)
        self.assertIn("第 1 集：Ep 1", text)
        self.assertNotIn("AniList", text)

    def test_main_story_package_uses_episode_summary_finder(self):
        finder_result = {
            "source_page": "https://example.com/anime",
            "episode_count": 3,
            "total_episode_links": 23,
            "episodes": [
                {"episode_number": 1, "title": "Ep 1", "url": "https://example.com/1", "section": "Plot", "summary": "第一集劇情"},
                {"episode_number": 2, "title": "Ep 2", "url": "https://example.com/2", "section": "Synopsis", "summary": "第二集劇情"},
                {"episode_number": 3, "title": "Ep 3", "url": "https://example.com/3", "section": "Plot", "summary": "第三集劇情"},
            ],
        }
        selected_option = {
            "display_title": "86不存在的戰區",
            "season_number": 1,
            "representative": {"title": "86 Eighty-Six"},
        }

        with patch.object(episode_summary_finder, "find_episode_summaries", return_value=finder_result) as mocked:
            package = search.build_fandom_episode_story_package(selected_option)

        mocked.assert_called_once_with("86不存在的戰區", max_episodes=None, season=1, source_filter="fandom")
        self.assertEqual(package["source_url"], "https://example.com/anime")
        self.assertEqual(package["total_episode_links"], 23)
        self.assertEqual(len(package["episodes"]), 3)
        self.assertEqual(package["episodes"][1]["synopsis"], "第二集劇情")


    def test_recommendation_cards_translate_title_and_overview_by_gemini(self):
        items = [
            {
                "title": "Daemons of the Shadow Realm",
                "original_title": "Yomi no Tsugai",
                "type": "動漫",
                "date": "2026",
                "overview": "In a remote mountain village, a boy discovers a hidden secret.",
            }
        ]

        original_genai = search.genai
        original_client = search.gemini_client
        original_generate = search.generate_gemini_content_with_retry
        try:
            search.RECOMMENDATION_TRANSLATION_CACHE.clear()
            search.genai = object()
            search.gemini_client = object()
            search.generate_gemini_content_with_retry = lambda *args, **kwargs: SimpleNamespace(
                text='[{"index": 0, "title": "黃泉使者", "overview": "在偏遠山村中，少年發現被隱藏的祕密。"}]'
            )

            translated = search.translate_recommendation_cards_to_chinese_by_gemini(items)
        finally:
            search.genai = original_genai
            search.gemini_client = original_client
            search.generate_gemini_content_with_retry = original_generate

        self.assertEqual(translated[0]["title"], "黃泉使者")
        self.assertEqual(translated[0]["display_title"], "黃泉使者")
        self.assertEqual(translated[0]["overview"], "在偏遠山村中，少年發現被隱藏的祕密。")

    def test_show_trending_list_translates_before_printing_cards(self):
        items = [
            {
                "title": "ONE PIECE",
                "type": "動漫",
                "date": "1999",
                "score": 8.7,
                "overview": "Gold Roger was known as the Pirate King.",
            }
        ]

        def fake_translate(values):
            values[0]["title"] = "航海王"
            values[0]["overview"] = "哥爾羅傑曾被稱為海賊王。"
            return values

        with patch.object(search, "get_trending_list", return_value=items), \
             patch.object(search, "translate_recommendation_cards_to_chinese_by_gemini", side_effect=fake_translate), \
             patch("builtins.print") as mocked_print:
            search.show_trending_list("anime")

        printed = "\n".join(str(call.args[0]) for call in mocked_print.call_args_list if call.args)
        self.assertIn("航海王", printed)
        self.assertIn("哥爾羅傑曾被稱為海賊王。", printed)
        self.assertNotIn("Gold Roger was known as the Pirate King.", printed)


if __name__ == "__main__":
    unittest.main()
