import time
from contextlib import contextmanager

import search


class FlowTimer:
    def __init__(self):
        self.records = []
        self.started_at = time.perf_counter()

    @contextmanager
    def step(self, name, count_label=None):
        start = time.perf_counter()
        print(f"\n[開始] {name}")
        result = {"count": None}
        try:
            yield result
        finally:
            elapsed = time.perf_counter() - start
            count_text = ""
            if result["count"] is not None:
                label = count_label or "筆"
                count_text = f"，找到 {result['count']} {label}"
            self.records.append((name, elapsed, result["count"], count_label))
            print(f"[完成] {name}，耗時 {elapsed:.2f} 秒{count_text}")

    def print_report(self):
        total = time.perf_counter() - self.started_at
        print("\n========== 流程耗時統計 ==========")
        for index, (name, elapsed, count, count_label) in enumerate(self.records, 1):
            count_text = ""
            if count is not None:
                label = count_label or "筆"
                count_text = f"，找到 {count} {label}"
            print(f"{index}. {name}：{elapsed:.2f} 秒{count_text}")
        print("--------------------------------")
        print(f"總耗時：{total:.2f} 秒")
        print("================================")


def search_all_with_timing(keyword, timer, limit=15):
    all_results = []

    with timer.step("從 Wikipedia 產生搜尋關鍵字", count_label="個關鍵字") as step:
        search_keywords = search.generate_search_keywords_by_wikipedia(keyword)
        step["count"] = len(search_keywords)

    print("\n本次搜尋關鍵字：")
    for item in search_keywords:
        print(f"- {item}")

    for search_keyword in search_keywords:
        with timer.step(f"搜尋 TMDB 電影：{search_keyword}") as step:
            results = search.search_movies(search_keyword)
            step["count"] = len(results)
            all_results += results

        with timer.step(f"搜尋 TMDB 影集：{search_keyword}") as step:
            results = search.search_tv(search_keyword)
            step["count"] = len(results)
            all_results += results

        with timer.step(f"搜尋 AniList 動漫：{search_keyword}") as step:
            results = search.search_anime_anilist(search_keyword)
            step["count"] = len(results)
            all_results += results

    with timer.step("移除同資料來源重複結果") as step:
        all_results = search.remove_duplicate_results(all_results)
        step["count"] = len(all_results)

    with timer.step("過濾不相關搜尋結果") as step:
        all_results = search.filter_relevant_results(
            all_results,
            search_keywords,
            min_score=0.35,
            user_keyword=keyword,
        )
        step["count"] = len(all_results)

    with timer.step("依相似度與熱門度排序") as step:
        all_results = sorted(
            all_results,
            key=lambda x: (
                x.get("user_match_score", 0),
                x.get("match_score", 0),
                x.get("rank_score", 0),
            ),
            reverse=True,
        )
        step["count"] = len(all_results[:limit])

    return all_results[:limit]


def run_search_flow(keyword):
    timer = FlowTimer()

    try:
        with timer.step("搜尋全部候選作品") as step:
            raw_results = search_all_with_timing(keyword, timer, limit=30)
            step["count"] = len(raw_results)

        if not raw_results:
            print("\n找不到相關作品")
            return

        with timer.step("用程式規則整理顯示選項") as step:
            display_options = search.organize_display_options_by_rules(
                raw_results,
                limit=10,
            )
            step["count"] = len(display_options)

        with timer.step("展開影集季數與電影系列") as step:
            display_options = search.expand_display_options_with_seasons_and_collections(
                display_options,
                max_options=10,
            )
            step["count"] = len(display_options)

        with timer.step("用 Gemini 翻譯選單作品名") as step:
            display_options = search.translate_display_options_to_chinese_by_gemini(display_options)
            step["count"] = len(display_options)

        if not display_options:
            print("\n找不到相關作品")
            return

        if len(display_options) == 1:
            selected_option = display_options[0]
        else:
            search.show_display_options(display_options)

            with timer.step("等待使用者選擇作品"):
                selected_option = search.choose_display_option(display_options)

        if not selected_option:
            return

        with timer.step("建立第一則介紹資料包"):
            intro_package = search.build_basic_intro_package_from_option(selected_option)

        with timer.step("產生第一則作品介紹"):
            final_intro = search.generate_basic_intro_by_gemini(intro_package)

        print("\n========== 第一則作品介紹 ==========")
        print(final_intro)

        with timer.step("搜尋 YouTube 並產生第二則完整劇情精華，電影不套用季數"):
            second_message = search.generate_second_message_story(selected_option, final_intro)

        print("\n========== 第二則完整劇情精華 ==========")
        print(second_message)

    finally:
        timer.print_report()


def show_timed_trending(category):
    timer = FlowTimer()
    try:
        with timer.step("取得 TMDB 近期熱門清單"):
            search.show_trending_list(category)
    finally:
        timer.print_report()


def show_timed_random_recommendation(category):
    timer = FlowTimer()
    try:
        with timer.step("取得隨機推薦資料池並挑選作品"):
            search.random_recommendation(category)
    finally:
        timer.print_report()


def main_menu():
    search.debug_startup()

    while True:
        print("\n========== 影劇說書人：完整流程計時版 ==========")
        print("1. 搜尋作品")
        print("2. 近期熱門")
        print("3. 隨機推薦")
        print("4. 結束")
        print("============================================")

        option = input("請選擇功能：").strip()

        if option == "1":
            keyword = input("\n請輸入作品名稱：").strip()
            if not keyword:
                print("請輸入作品名稱")
                continue
            run_search_flow(keyword)
        elif option == "2":
            category = search.choose_recommendation_category()
            if category:
                show_timed_trending(category)
        elif option == "3":
            category = search.choose_recommendation_category()
            if category:
                show_timed_random_recommendation(category)
        elif option == "4":
            print("系統結束")
            break
        else:
            print("請輸入有效選項")


if __name__ == "__main__":
    main_menu()
